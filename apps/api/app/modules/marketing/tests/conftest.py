"""Fixtures dos testes de marketing: pasta de mídia temporária e a Meta de mentira."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.marketing import audiences, avatars, campaigns, capi, posts, service
from app.modules.marketing.tests.fake_meta import FakeMeta, standard_meta
from app.modules.marketing.tests.test_marketing import SECRET, TOKEN


@pytest.fixture(autouse=True)
def media_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path / "media"))


@pytest.fixture
async def meta(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> FakeMeta:
    fake = standard_meta()
    await service.connect(db, TOKEN, SECRET, transport=fake.transport)
    await service.select_assets(
        db, ad_account_id="act_111", page_id="222", transport=fake.transport
    )
    await db.commit()
    original = service.client_for

    def patched(conn: Any, transport: Any = None) -> Any:
        return original(conn, fake.transport)

    # Os módulos importaram client_for: trocamos em todos para usar a Meta de mentira.
    for module in (service, campaigns, posts, capi, audiences, avatars):
        monkeypatch.setattr(module, "client_for", patched)
    monkeypatch.setattr(posts.asyncio, "sleep", _no_sleep)
    return fake


async def _no_sleep(_: float) -> None:
    return None
