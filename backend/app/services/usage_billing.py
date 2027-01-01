"""Списание лимита аккаунта за каждый запрос к поиску или LLM."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass

from app.core.limiter import RateLimiter
from app.models.user import Plan, User


@dataclass
class AccountLimitExceeded(Exception):
    used: int
    limit: int
    guest: bool
    free: bool

    @property
    def code(self) -> str:
        if self.guest:
            return "guest_rate_limit"
        if self.free:
            return "free_rate_limit"
        return "rate_limit"

    @property
    def message(self) -> str:
        if self.guest:
            return (
                "Гостевой поиск включает всего 5 запросов. "
                "Зарегистрируйтесь для полного доступа к функциям сервиса."
            )
        if self.free:
            return "На сегодня лимиты бесплатного поиска исчерпаны. Оформите Pro для продолжения."
        return f"Лимит поисков: {self.limit}/день"


@dataclass
class _BillingState:
    user: User
    limiter: RateLimiter
    client_ip: str | None
    charged: int = 0


_billing: ContextVar[_BillingState | None] = ContextVar("account_billing", default=None)


def bind_account_billing(
    user: User,
    limiter: RateLimiter,
    client_ip: str | None = None,
):
    return _billing.set(_BillingState(user=user, limiter=limiter, client_ip=client_ip))


def reset_account_billing(token) -> None:
    _billing.reset(token)


async def charge_account_request() -> None:
    """Списать один запрос, если вызов идёт от имени аккаунта."""
    state = _billing.get()
    if state is None:
        return
    user = state.user
    allowed, used, limit = await state.limiter.check_search_limit(
        str(user.id),
        user.plan,
        user,
        client_ip=state.client_ip,
    )
    if not allowed:
        guest = bool(user.guest_key) and not user.email
        free = user.plan == Plan.FREE and not guest
        raise AccountLimitExceeded(used=used, limit=limit, guest=guest, free=free)
    state.charged += 1


async def refund_account_requests() -> None:
    state = _billing.get()
    if state is None or state.charged <= 0:
        return
    await state.limiter.release_search(str(state.user.id), state.user, cost=state.charged)
    state.charged = 0


async def current_account_usage() -> tuple[int, int] | None:
    state = _billing.get()
    if state is None:
        return None
    return await state.limiter.usage_and_limit(state.user)
