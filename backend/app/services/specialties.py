"""Specialty + formulary configuration.

Specialties live in the `specialties` MongoDB collection (editable from the doctor dashboard).
If the collection is empty, backend/specialties.yaml is used directly, so a fresh install,
the tests and a brand-new specialist added to the YAML all work without code changes.
"""
from __future__ import annotations

import logging
from functools import lru_cache

import yaml

from ..config import get_settings
from ..db import get_db

log = logging.getLogger("hst.specialties")

FALLBACK = "general"


@lru_cache
def yaml_specialties() -> tuple[dict, ...]:
    path = get_settings().specialties_file
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except FileNotFoundError:
        log.error("specialties.yaml not found")
        data = []
    out = []
    for s in data:
        s = dict(s)
        s.setdefault("enabled", True)
        s.setdefault("knowledge_folder", s["key"])
        s.setdefault("trigger_keywords", [])
        s.setdefault("follow_up_questions", [])
        s.setdefault("conditions", [])
        s.setdefault("default_tests", [])
        out.append(s)
    return tuple(out)


@lru_cache
def formulary() -> dict[str, dict]:
    path = get_settings().formulary_file
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        log.error("formulary.yaml not found")
        return {}


def _clean(doc: dict) -> dict:
    d = {k: v for k, v in doc.items() if k != "_id"}
    return d


async def all_specialties(include_disabled: bool = True) -> list[dict]:
    docs = await get_db().specialties.find({}).sort("key", 1).to_list(200)
    specs = [_clean(d) for d in docs] if docs else [dict(s) for s in yaml_specialties()]
    if not include_disabled:
        specs = [s for s in specs if s.get("enabled", True)]
    return specs


async def get_specialty(key: str | None) -> dict:
    """Return the specialty config, falling back to General Physician."""
    specs = await all_specialties()
    by_key = {s["key"]: s for s in specs}
    spec = by_key.get(key or "")
    if spec and spec.get("enabled", True):
        return spec
    return by_key.get(FALLBACK) or {"key": FALLBACK, "name": "General Physician", "knowledge_folder": FALLBACK,
                                    "trigger_keywords": [], "follow_up_questions": [], "conditions": [], "default_tests": []}


async def specialty_names() -> dict[str, str]:
    return {s["key"]: s["name"] for s in await all_specialties()}


async def ensure_seeded(add_missing: bool = False) -> int:
    """Copy specialties.yaml into MongoDB. By default only when the collection is empty (so a
    specialty deleted from the dashboard stays deleted); seed.py passes add_missing=True so a new
    specialist added to the YAML appears without code changes. Returns the number added."""
    db = get_db()
    if not add_missing and await db.specialties.count_documents({}) > 0:
        return 0
    added = 0
    for s in yaml_specialties():
        if not await db.specialties.find_one({"key": s["key"]}):
            await db.specialties.insert_one(dict(s))
            added += 1
    return added
