#!/usr/bin/env python3
"""Weekly discovery script for new Gemini TTS models.

Queries `client.models.list()` (v1beta) at most once every 7 days (unless
`--force` is passed) and automatically appends any newly released TTS models to
`references/voices_catalog.json` so they show up in quota bars and fallback
rotation.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SKILL_DIR = Path(__file__).resolve().parent.parent
CATALOG_PATH = SKILL_DIR / "references" / "voices_catalog.json"
SYNC_STATE_PATH = SKILL_DIR / "assets" / "models_sync_state.json"

BR_TZ = ZoneInfo("America/Sao_Paulo")
WEEKLY_INTERVAL_DAYS = 7


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def needs_sync() -> bool:
    state = _load_json(SYNC_STATE_PATH, {})
    last_raw = state.get("last_checked_at")
    if not last_raw:
        return True
    try:
        last_dt = datetime.fromisoformat(last_raw)
    except ValueError:
        return True
    return (datetime.now(BR_TZ) - last_dt) >= timedelta(days=WEEKLY_INTERVAL_DAYS)


def sync_models(force: bool = False, quiet: bool = False) -> dict[str, Any]:
    """Check the Gemini API for new TTS models if 7 days have passed (or force=True)."""
    if not force and not needs_sync():
        state = _load_json(SYNC_STATE_PATH, {})
        return {"checked": False, "added": [], "state": state}

    if not os.environ.get("GEMINI_API_KEY"):
        if not quiet:
            print("Aviso: GEMINI_API_KEY ausente — verificação semanal de modelos pulada.", file=sys.stderr)
        return {"checked": False, "added": [], "reason": "no_api_key"}

    try:
        from google import genai
    except ImportError:
        if not quiet:
            print("Aviso: google-genai não instalado — verificação semanal pulada.", file=sys.stderr)
        return {"checked": False, "added": [], "reason": "no_sdk"}

    catalog = _load_json(CATALOG_PATH, {"models": {}, "excluded_models": []})
    models_dict = catalog.setdefault("models", {})
    excluded = {m.lower() for m in catalog.get("excluded_models", [])}

    added: list[str] = []
    discovered_ids: list[str] = []
    try:
        client = genai.Client(http_options={"api_version": "v1beta"})
        for m in client.models.list():
            full_name = getattr(m, "name", "") or ""
            model_id = full_name.removeprefix("models/").strip()
            low = model_id.lower()
            if not model_id or "tts" not in low or "native-audio" in low:
                continue
            discovered_ids.append(model_id)
            if model_id in models_dict or low in excluded:
                continue
            display_name = getattr(m, "display_name", "") or model_id
            models_dict[model_id] = {
                "label": f"{display_name} (novo)",
                "rpm": 3,
                "tpm": 10000,
                "rpd": 10,
                "max_input_tokens": 8192,
                "max_output_tokens": 16384,
                "languages": "auto",
                "status": "pending_test",
                "approved": False,
                "shutdown_date": None,
                "best_for": "Novo modelo — pergunte ao usuário se quer fazer um teste de narração antes de usar (e confirme RPD em https://aistudio.google.com/rate-limit)",
            }
            added.append(model_id)
    except Exception as exc:
        if not quiet:
            print(f"Aviso: falha ao consultar modelos na API ({exc}).", file=sys.stderr)
        return {"checked": False, "added": [], "error": str(exc)}

    if added:
        _save_json(CATALOG_PATH, catalog)

    now = datetime.now(BR_TZ)
    next_check = now + timedelta(days=WEEKLY_INTERVAL_DAYS)
    state = {
        "last_checked_at": now.isoformat(),
        "next_check_at": next_check.isoformat(),
        "discovered_models": sorted(discovered_ids),
        "last_added": added,
    }
    _save_json(SYNC_STATE_PATH, state)

    if not quiet:
        print(f"=== Verificação Semanal de Modelos TTS ===")
        print(f"Consultado em: {now.strftime('%d/%m/%Y %H:%M (BRT)')}")
        print(f"Próxima checagem automática: {next_check.strftime('%d/%m/%Y %H:%M (BRT)')}")
        print(f"Modelos TTS encontrados na API: {', '.join(sorted(discovered_ids)) or 'nenhum'}")
        if added:
            print(f"Novos modelos adicionados ao catálogo: {', '.join(added)}")
            print("Confira o limite gratuito real de cada novo modelo em https://aistudio.google.com/rate-limit")
        else:
            print("Nenhum modelo TTS novo além dos já cadastrados.")

    return {"checked": True, "added": added, "state": state}


def maybe_weekly_sync() -> list[str]:
    """Silent helper called automatically by quota.py when 7 days have elapsed."""
    res = sync_models(force=False, quiet=True)
    return res.get("added", [])


def main() -> None:
    parser = argparse.ArgumentParser(description="Verifica novos modelos Gemini TTS 1x por semana")
    parser.add_argument("--force", action="store_true", help="Ignora o intervalo de 7 dias e verifica agora")
    parser.add_argument("--json", action="store_true", help="Saída em JSON")
    args = parser.parse_args()

    res = sync_models(force=args.force, quiet=args.json)
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
