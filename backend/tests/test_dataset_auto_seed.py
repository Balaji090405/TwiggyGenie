"""Tests for safe, idempotent empty-DB dataset seeding on startup."""

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT
from app.models import Dish, Restaurant
from app.services.dataset_importer import ensure_dataset_seeded_if_empty


def test_ensure_dataset_seeded_if_empty_seeds_once_then_skips(db: Session) -> None:
    dataset_dir: Path = PROJECT_ROOT / "dataset"
    assert dataset_dir.exists()

    first = ensure_dataset_seeded_if_empty(db, dataset_dir)
    assert first["seeded"] is True
    assert first["restaurants_created"] == 120
    assert first["dishes_created"] == 3000
    assert first["error_count"] == 0

    second = ensure_dataset_seeded_if_empty(db, dataset_dir)
    assert second["seeded"] is False
    assert second["reason"] == "already_populated"
    assert second["restaurants"] == 120
    assert second["dishes"] == 3000

    assert db.scalar(select(func.count(Restaurant.id))) == 120
    assert db.scalar(select(func.count(Dish.id))) == 3000
