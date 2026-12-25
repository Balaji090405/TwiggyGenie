# Twiggy Dataset Directory

Place the original supplied dataset files here without renaming or modifying them:

- Restaurants dataset (target: **120** records) — filename containing `restaurant`, `.json` or `.csv`
- Dishes/menu dataset (target: **3,000** records) — filename containing `dish` or `menu`, `.json` or `.csv`
- Evaluation intents dataset (target: **40** records) — filename containing `intent` or `eval`, `.json` or `.csv`

No synthetic or fabricated dataset files are included in this repository.

---

## Expected Schemas (Reference Only)

### Restaurants (`restaurants.json` or `restaurants.csv`)

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `external_id` / `id` | string | recommended | Used for idempotent upserts |
| `name` | string | yes | Display name |
| `description` | string | no | Untrusted display text only |
| `cuisine` | string | yes | Cuisine label |
| `city` | string | yes | City name |
| `latitude` | float | yes | `-90` to `90` |
| `longitude` | float | yes | `-180` to `180` |
| `rating` | float | no | `0.0` to `5.0` |
| `is_open` | bool | no | Default `true` |
| `opening_hours` | string | no | Human-readable hours |
| `average_prep_time` | int | no | Minutes, default `20` |

JSON may be a top-level array `[...]` or wrapped object `{"restaurants": [...]}`. Restaurants may also embed a `"dishes": [...]` array.

### Dishes (`dishes.json` or `dishes.csv`)

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `external_id` / `id` | string | recommended | Used for idempotent upserts |
| `restaurant_id` / `restaurant_external_id` | string / int | yes | Links to restaurant |
| `name` | string | yes | Display name |
| `description` | string | no | Untrusted display text only |
| `price` | decimal | yes | Non-negative unit price |
| `is_veg` | bool | no | Default `true` |
| `contains_egg` | bool | no | Used for `eggetarian` diet checks |
| `is_jain_friendly` | bool | no | `jain` requires both `is_veg` and `is_jain_friendly` |
| `spice_level` | string | no | Default `medium` |
| `allergens` | list[str] / CSV | no | e.g. `["peanuts", "dairy"]` or `"peanuts,dairy"` |
| `prep_time` | int | no | Minutes, default `15` |
| `rating` | float | no | `0.0` to `5.0` |
| `availability` | bool | no | Default `true` |

JSON may be a top-level array `[...]` or wrapped object `{"dishes": [...]}` / `{"menu": [...]}`.

### Evaluation Intents (`intents.json` or `intents.csv`)

Expected to be a list of objects containing `intent` (or `query`, `prompt`, `user_message`) alongside expected outcomes for future evaluation runs.

---

## Validation & Import Commands

From `backend/`:

```powershell
# Validate dataset files without writing to the database
.\.venv\Scripts\python.exe scripts\validate_dataset.py

# Dry-run import
.\.venv\Scripts\python.exe scripts\import_dataset.py --dry-run

# Import into the configured DATABASE_URL (SQLite default or PostgreSQL)
.\.venv\Scripts\python.exe scripts\import_dataset.py
```
