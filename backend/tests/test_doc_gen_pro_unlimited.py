from types import SimpleNamespace

import pytest

from app.core.limiter import RateLimiter
from app.models.user import Plan


class _Redis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {"setting:pro_doc_gens_per_day": "1"}

    async def get(self, key: str):
        return self.data.get(key)


@pytest.mark.asyncio
async def test_pro_document_download_ignores_daily_doc_limit():
    limiter = RateLimiter(_Redis())  # type: ignore[arg-type]
    user = SimpleNamespace(plan=Plan.PRO, guest_key=None, email="pro@example.com")
    allowed, used, limit = await limiter.check_doc_gen_allowed("user-1", user)  # type: ignore[arg-type]
    assert allowed is True
    assert limit == 1
    assert used == 0
