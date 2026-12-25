"""CLI script to import supplied restaurant and dish JSON/CSV datasets."""

import argparse
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, init_db  # noqa: E402
from app.services.dataset_importer import (  # noqa: E402
    ImportSummary,
    discover_dataset_files,
    import_dishes_records,
    import_restaurants_records,
    load_records,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Idempotently import Twiggy JSON/CSV dataset files into the database."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=PROJECT_ROOT / "dataset",
        help="Directory to auto-discover restaurants and dishes files.",
    )
    parser.add_argument("--restaurants", type=Path, help="Explicit restaurants JSON/CSV path.")
    parser.add_argument("--dishes", type=Path, help="Explicit dishes JSON/CSV path.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and parse without committing changes to the database.",
    )
    args = parser.parse_args()

    discovered = discover_dataset_files(args.dir)
    restaurants_path = args.restaurants or discovered["restaurants"]
    dishes_path = args.dishes or discovered["dishes"]

    if restaurants_path is None and dishes_path is None:
        print(
            json.dumps(
                {
                    "status": "no_dataset_files_found",
                    "dataset_dir": str(args.dir),
                    "message": (
                        "Place restaurants and dishes JSON/CSV files in dataset/ or pass "
                        "--restaurants / --dishes explicitly."
                    ),
                },
                indent=2,
            )
        )
        return 0

    init_db()
    summary = ImportSummary()
    rest_map = {}

    with SessionLocal() as db:
        if restaurants_path is not None:
            rest_records = load_records(restaurants_path)
            rest_map, summary = import_restaurants_records(
                db,
                rest_records,
                summary=summary,
                dry_run=args.dry_run,
            )
        if dishes_path is not None:
            dish_records = load_records(dishes_path)
            summary = import_dishes_records(
                db,
                dish_records,
                restaurant_map=rest_map or None,
                summary=summary,
                dry_run=args.dry_run,
            )

    print(
        json.dumps(
            {
                "status": "ok" if not summary.errors else "completed_with_errors",
                "dry_run": args.dry_run,
                "restaurants_created": summary.restaurants_created,
                "restaurants_updated": summary.restaurants_updated,
                "dishes_created": summary.dishes_created,
                "dishes_updated": summary.dishes_updated,
                "error_count": len(summary.errors),
                "errors": summary.errors[:25],
            },
            indent=2,
        )
    )
    return 1 if summary.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
