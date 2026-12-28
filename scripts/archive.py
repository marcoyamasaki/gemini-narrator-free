#!/usr/bin/env python3
"""Persistent voice sample archive helper.

Saves every generated voice sample inside the skill's `assets/samples/` folder
with a unique filename and records full descriptive parameters in
`references/voice_samples_registry.json` so the exact style can be replicated
later and exported cleanly to another computer.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SKILL_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = SKILL_DIR / "assets" / "samples"
REGISTRY_PATH = SKILL_DIR / "references" / "voice_samples_registry.json"
BR_TZ = ZoneInfo("America/Sao_Paulo")


def slugify(value: str, max_len: int = 40) -> str:
    norm = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", norm).strip("_").lower()
    return (slug[:max_len].strip("_") or "voz")


def load_registry() -> dict[str, Any]:
    if not REGISTRY_PATH.exists():
        return {"samples": []}
    try:
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"samples": []}


def save_registry(data: dict[str, Any]) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def save_sample(
    audio_bytes: bytes,
    *,
    label: str,
    voice_id: str,
    voice_type: str,
    model: str,
    language_code: str = "pt-BR",
    gender: str = "",
    style: str = "",
    design_prompt: str = "",
    sample_text: str = "",
    profile_key: str = "",
    notes: str = "",
) -> dict[str, Any]:
    """Save a unique WAV sample inside assets/samples/ and record replication metadata."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(BR_TZ)
    ts = now.strftime("%Y%m%d-%H%M%S")
    digest = hashlib.sha1(f"{label}|{voice_id}|{ts}|{len(audio_bytes)}".encode("utf-8")).hexdigest()[:6]

    registry = load_registry()
    existing_samples = registry.get("samples", [])
    max_seq = max(
        (int(s.get("seq_id", 0)) for s in existing_samples if str(s.get("seq_id", "")).isdigit()),
        default=len(existing_samples),
    )
    seq_id = max_seq + 1
    seq_prefix = f"{seq_id:03d}"

    base_slug = slugify(label)
    gender_slug = slugify(gender, max_len=10) if gender else ""
    voice_slug = slugify(voice_id, max_len=24)
    parts = [seq_prefix, base_slug]
    if gender_slug and gender_slug not in base_slug.split("_"):
        parts.append(gender_slug)
    if voice_slug and voice_slug not in base_slug.split("_"):
        parts.append(voice_slug)
    parts.extend([ts, digest])
    unique_name = "_".join(parts)
    filename = f"{unique_name}.wav"
    out_path = SAMPLES_DIR / filename
    out_path.write_bytes(audio_bytes)

    rel_path = f"assets/samples/{filename}"
    entry: dict[str, Any] = {
        "seq_id": seq_id,
        "unique_name": unique_name,
        "label": label,
        "voice_id": voice_id,
        "voice_type": voice_type,
        "profile_key": profile_key,
        "model": model,
        "language_code": language_code,
        "gender": gender,
        "style": style,
        "design_prompt": design_prompt,
        "sample_text": sample_text,
        "notes": notes,
        "sample_file": rel_path,
        "size_bytes": len(audio_bytes),
        "created_at": now.isoformat(),
    }

    registry.setdefault("samples", []).append(entry)
    save_registry(registry)
    return entry


def find_existing_sample(*, profile_key: str = "", voice_id: str = "", style: str = "") -> dict[str, Any] | None:
    """Return a cached sample if one already matches the profile or voice+style."""
    registry = load_registry()
    for entry in reversed(registry.get("samples", [])):
        rel = entry.get("sample_file", "")
        if not rel or not (SKILL_DIR / rel).exists():
            continue
        if profile_key and entry.get("profile_key") == profile_key:
            return entry
        if voice_id and entry.get("voice_id") == voice_id and (entry.get("style") or "") == (style or ""):
            return entry
    return None
