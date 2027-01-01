from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.models.user import Plan
from app.services.usage_billing import (
    AccountLimitExceeded,
    bind_account_billing,
    charge_account_request,
    reset_account_billing,
)


@pytest.mark.asyncio
async def test_bound_llm_request_charges_account_limit():
    limiter = SimpleNamespace(check_search_limit=AsyncMock(return_value=(True, 3, 10)))
    user = SimpleNamespace(id="user-1", plan=Plan.PRO, guest_key=None, email="pro@example.com")
    token = bind_account_billing(user, limiter)  # type: ignore[arg-type]
    try:
        await charge_account_request()
    finally:
        reset_account_billing(token)
    limiter.check_search_limit.assert_awaited_once()


@pytest.mark.asyncio
async def test_unbound_request_does_not_charge():
    await charge_account_request()


@pytest.mark.asyncio
async def test_exhausted_limit_raises():
    limiter = SimpleNamespace(check_search_limit=AsyncMock(return_value=(False, 10, 10)))
    user = SimpleNamespace(id="user-1", plan=Plan.PRO, guest_key=None, email="pro@example.com")
    token = bind_account_billing(user, limiter)  # type: ignore[arg-type]
    try:
        with pytest.raises(AccountLimitExceeded) as caught:
            await charge_account_request()
    finally:
        reset_account_billing(token)
    assert caught.value.code == "rate_limit"
