# app/api/store.py
"""Small file-backed store so admin changes persist across restarts."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.api.schemas import GuardrailsConfig, ModelConfig

DATA_DIR = Path("data")
CONFIG_PATH = DATA_DIR / "config.json"
LOG_PATH = DATA_DIR / "query_logs.jsonl"
EXAMPLES_PATH = Path("app/prompts/few_shot.json")   # adjust if yours is elsewhere
SCHEMA_OVERRIDES_PATH = DATA_DIR / "schema_overrides.json"

_lock = threading.Lock()


def _ensure_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


# ---------- config (guardrails + model) ----------
def _read_config() -> dict:
    _ensure_dir()
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def _write_config(cfg: dict) -> None:
    _ensure_dir()
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def get_guardrails() -> GuardrailsConfig:
    with _lock:
        return GuardrailsConfig(**_read_config().get("guardrails", {}))


def set_guardrails(g: GuardrailsConfig) -> GuardrailsConfig:
    with _lock:
        cfg = _read_config()
        cfg["guardrails"] = g.model_dump()
        _write_config(cfg)
    return g


def get_model_config() -> ModelConfig:
    with _lock:
        return ModelConfig(**_read_config().get("model", {}))


def set_model_config(m: ModelConfig) -> ModelConfig:
    with _lock:
        cfg = _read_config()
        cfg["model"] = m.model_dump()
        _write_config(cfg)
    return m


# ---------- schema overrides (descriptions, sensitive flags) ----------
def get_schema_overrides() -> dict:
    with _lock:
        _ensure_dir()
        if SCHEMA_OVERRIDES_PATH.exists():
            return json.loads(SCHEMA_OVERRIDES_PATH.read_text(encoding="utf-8"))
        return {}


def set_column_override(table: str, column: str, patch: dict) -> dict:
    with _lock:
        _ensure_dir()
        data = {}
        if SCHEMA_OVERRIDES_PATH.exists():
            data = json.loads(SCHEMA_OVERRIDES_PATH.read_text(encoding="utf-8"))
        entry = data.setdefault(table, {}).setdefault(column, {})
        entry.update({k: v for k, v in patch.items() if v is not None})
        SCHEMA_OVERRIDES_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return entry


# ---------- few-shot examples ----------
# Every example carries a permanent integer "id" stored in the file.
# All lookups use that id, never the list position.
# NOTE: these helpers must be called while holding _lock (the lock is not re-entrant).

def _is_valid_id(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _normalize_ids(data: dict) -> bool:
    """Make sure every example has a unique integer id. Returns True if anything changed."""
    examples = data.setdefault("examples", [])
    seen: set[int] = set()
    changed = False

    # First pass: keep the first occurrence of each valid id.
    needs_id: list[dict] = []
    for e in examples:
        eid = e.get("id")
        if _is_valid_id(eid) and eid not in seen:
            seen.add(eid)
        else:
            needs_id.append(e)

    # Second pass: give missing or duplicate ids a new unique value.
    next_id = max(seen, default=0) + 1
    for e in needs_id:
        e["id"] = next_id
        seen.add(next_id)
        next_id += 1
        changed = True

    return changed


def _load_examples() -> dict:
    data = json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))
    if _normalize_ids(data):
        _save_examples(data)   # persist repaired ids so they stay stable
    return data


def _save_examples(data: dict) -> None:
    # Write to a temp file first, then replace, so a crash can't corrupt the file.
    tmp = EXAMPLES_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(EXAMPLES_PATH)


def _clean(ex: dict) -> dict:
    """Drop any client-supplied id so the stored id can't be overwritten."""
    return {k: v for k, v in ex.items() if k != "id"}


def list_examples() -> list[dict]:
    with _lock:
        return list(_load_examples()["examples"])


def add_example(ex: dict) -> dict:
    with _lock:
        data = _load_examples()
        ids = [e["id"] for e in data["examples"]]
        new = {"id": max(ids, default=0) + 1, **_clean(ex)}
        data["examples"].append(new)
        _save_examples(data)
        return new


def update_example(example_id: int, ex: dict) -> dict | None:
    with _lock:
        data = _load_examples()
        for i, e in enumerate(data["examples"]):
            if e["id"] == example_id:
                updated = {"id": example_id, **_clean(ex)}
                data["examples"][i] = updated
                _save_examples(data)
                return updated
        return None


def delete_example(example_id: int) -> bool:
    with _lock:
        data = _load_examples()
        remaining = [e for e in data["examples"] if e["id"] != example_id]
        if len(remaining) == len(data["examples"]):
            return False
        data["examples"] = remaining
        _save_examples(data)
        return True


# ---------- query logs ----------
def append_log(entry: dict) -> None:
    with _lock:
        _ensure_dir()
        entry = {"timestamp": datetime.now(timezone.utc).isoformat(), **entry}
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, default=str) + "\n")


def read_logs(status: str | None = None, limit: int = 200) -> list[dict]:
    with _lock:
        if not LOG_PATH.exists():
            return []
        lines = LOG_PATH.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(l) for l in lines if l.strip()]
    if status:
        rows = [r for r in rows if r.get("status") == status]
    return list(reversed(rows))[:limit]
