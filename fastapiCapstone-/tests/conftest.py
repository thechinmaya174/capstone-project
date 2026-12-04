from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

import pytest
from app import main
from app.auth import get_current_user
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine

from app.db.database import Base
from app.db.models import AlertRow, DeviceRow, UserRow


@pytest.fixture
def sqlite_engine(tmp_path: Path) -> Iterator[Engine]:
	engine = create_engine(
		URL.create("sqlite", database=str(tmp_path / "test.sqlite")),
		connect_args={"check_same_thread": False},
	)
	try:
		Base.metadata.create_all(
			bind=engine,
			tables=[DeviceRow.__table__, AlertRow.__table__, UserRow.__table__],
		)
		yield engine
	finally:
		engine.dispose()


@pytest.fixture
def authenticated_user(monkeypatch: pytest.MonkeyPatch) -> UserRow:
	user = UserRow(
		id=1,
		username="test-admin",
		hashed_password="unused-by-this-test",
		role="admin",
		is_active=True,
		created_at=datetime.now(timezone.utc),
	)
	monkeypatch.setitem(main.app.dependency_overrides, get_current_user, lambda: user)
	return user
