#!/usr/bin/env python3
"""Local daily quota tracker for Gemini TTS Free Tier.

Resets automatically at 00:00 America/Los_Angeles (Pacific Time) and displays
the reset time converted to America/Sao_Paulo (BRT).
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SKILL_DIR = Path(__file__).resolve().parent.parent
CATALOG_PATH = SKILL_DIR / "references" / "voices_catalog.json"
STATE_PATH = SKILL_DIR / "assets" / "quota_state.json"

PT_TZ = ZoneInfo("America/Los_Angeles")
BR_TZ = ZoneInfo("America/Sao_Paulo")

# Safe chunk target: ~1,050 words (~7 min of narration) stays well under
# 8,192 input tokens and 16,384 output tokens (~10.9 min at 25 audio tokens/s).
DEFAULT_MAX_CHARS_PER_CHUNK = 5500


def load_catalog() -> dict[str, Any]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def get_pt_now() -> datetime:
    return datetime.now(PT_TZ)


def get_reset_info() -> dict[str, Any]:
    now_pt = get_pt_now()
    next_reset_pt = datetime(
        now_pt.year, now_pt.month, now_pt.day, 0, 0, 0, tzinfo=PT_TZ
    ) + timedelta(days=1)
    remaining = next_reset_pt - now_pt
    total_seconds = max(0, int(remaining.total_seconds()))
    hours, rem = divmod(total_seconds, 3600)
    minutes, _ = divmod(rem, 60)
    reset_br = next_reset_pt.astimezone(BR_TZ)
    return {
        "pt_date": now_pt.strftime("%Y-%m-%d"),
        "now_br": now_pt.astimezone(BR_TZ).strftime("%d/%m/%Y %H:%M"),
        "reset_br": reset_br.strftime("%d/%m/%Y às %H:%M (BRT)"),
        "reset_pt": next_reset_pt.strftime("%d/%m/%Y %H:%M %Z"),
        "hours_left": hours,
        "minutes_left": minutes,
        "countdown": f"{hours:02d}h {minutes:02d}m",
    }


def _fresh_state(pt_date: str) -> dict[str, Any]:
    return {
        "pt_date": pt_date,
        "models": {},
        "updated_at": datetime.now(BR_TZ).isoformat(),
    }


def load_state() -> dict[str, Any]:
    pt_date = get_pt_now().strftime("%Y-%m-%d")
    if not STATE_PATH.exists():
        return _fresh_state(pt_date)
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _fresh_state(pt_date)
    if state.get("pt_date") != pt_date:
        # Automatic daily reset when Pacific Time rolls over midnight.
        state = _fresh_state(pt_date)
        save_state(state)
    return state


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.now(BR_TZ).isoformat()
    STATE_PATH.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def get_model_usage(state: dict[str, Any], model_id: str) -> dict[str, Any]:
    catalog = load_catalog()
    meta = catalog["models"][model_id]
    entry = state.get("models", {}).get(model_id, {})
    used = int(entry.get("used", 0))
    limit = int(meta["rpd"])
    exhausted = bool(entry.get("exhausted", False)) or used >= limit
    remaining = 0 if exhausted else max(0, limit - used)
    return {
        "model_id": model_id,
        "label": meta["label"],
        "used": used,
        "limit": limit,
        "remaining": remaining,
        "rpm": meta["rpm"],
        "tpm": meta["tpm"],
        "status": meta["status"],
        "exhausted": exhausted,
    }


def record_usage(model_id: str, count: int = 1) -> dict[str, Any]:
    state = load_state()
    models = state.setdefault("models", {})
    entry = models.setdefault(model_id, {"used": 0, "exhausted": False})
    entry["used"] = int(entry.get("used", 0)) + count
    catalog = load_catalog()
    limit = int(catalog["models"][model_id]["rpd"])
    if entry["used"] >= limit:
        entry["exhausted"] = True
    save_state(state)
    return get_model_usage(state, model_id)


def mark_exhausted(model_id: str) -> dict[str, Any]:
    state = load_state()
    models = state.setdefault("models", {})
    catalog = load_catalog()
    limit = int(catalog["models"][model_id]["rpd"])
    entry = models.setdefault(model_id, {"used": 0, "exhausted": False})
    entry["used"] = max(int(entry.get("used", 0)), limit)
    entry["exhausted"] = True
    save_state(state)
    return get_model_usage(state, model_id)


def is_model_active(meta: dict[str, Any]) -> bool:
    """Return True if the model has not passed its shutdown_date (in PT)."""
    cutoff = meta.get("shutdown_date")
    if not cutoff:
        return True
    try:
        today_pt = get_pt_now().strftime("%Y-%m-%d")
        return today_pt <= str(cutoff)
    except Exception:
        return True


def pick_best_model(preferred: str | None = None, include_legacy: bool = False) -> str | None:
    state = load_state()
    catalog = load_catalog()
    order: list[str] = []
    if preferred and preferred in catalog["models"] and is_model_active(catalog["models"][preferred]):
        order.append(preferred)
    for mid, meta in catalog["models"].items():
        if mid in order or not is_model_active(meta):
            continue
        if meta["status"] in ("recommended", "discovered"):
            order.append(mid)
    if include_legacy:
        for mid, meta in catalog["models"].items():
            if mid not in order and is_model_active(meta):
                order.append(mid)
    for mid in order:
        if get_model_usage(state, mid)["remaining"] > 0:
            return mid
    return None


def estimate_chunks(text: str, max_chars: int = DEFAULT_MAX_CHARS_PER_CHUNK) -> int:
    clean = text.strip()
    if not clean:
        return 0
    return max(1, math.ceil(len(clean) / max_chars))


def _bar(used: int, limit: int, width: int = 20) -> str:
    if limit <= 0:
        return "[" + ("·" * width) + "]   0%"
    ratio = min(1.0, max(0.0, used / limit))
    filled = int(round(ratio * width))
    pct = int(round(ratio * 100))
    return f"[{'█' * filled}{'░' * (width - filled)}] {pct:>3}%"


def format_status(include_legacy: bool = True, run_weekly_sync: bool = True) -> str:
    newly_added: list[str] = []
    if run_weekly_sync:
        try:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import sync_models
            newly_added = sync_models.maybe_weekly_sync()
        except Exception:
            newly_added = []

    state = load_state()
    catalog = load_catalog()
    reset = get_reset_info()

    total_rec_used = 0
    total_rec_limit = 0
    total_all_used = 0
    total_all_limit = 0
    has_active_legacy = False

    lines = [
        "=== Cota Diária Gemini TTS (Free Tier) ===",
        f"Data de referência (PT): {reset['pt_date']}",
        f"Agora (BRT): {reset['now_br']}",
        f"Próximo reset: {reset['reset_br']} — faltam {reset['countdown']}",
        "",
        f"{'Modelo':<30} {'Uso':<28} {'Usado/Lim':<11} {'Restam':<7} {'Status'}",
        "-" * 98,
    ]

    for model_id, meta in catalog["models"].items():
        if not is_model_active(meta):
            continue
        status = meta.get("status", "recommended")
        is_legacy = status not in ("recommended", "discovered")
        if is_legacy and not include_legacy:
            continue
        if is_legacy:
            has_active_legacy = True
        usage = get_model_usage(state, model_id)
        total_all_used += usage["used"]
        total_all_limit += usage["limit"]
        if not is_legacy:
            total_rec_used += usage["used"]
            total_rec_limit += usage["limit"]
        if status == "recommended":
            tag = "recomendado"
        elif status == "discovered":
            tag = "NOVO (confirme RPD)"
        else:
            cutoff = meta.get("shutdown_date") or "30/01/2027"
            tag = f"legado (até {cutoff})"
        if usage["exhausted"]:
            tag += " [ESGOTADO]"
        bar = _bar(usage["used"], usage["limit"])
        lines.append(
            f"{model_id:<30} {bar:<28} {usage['used']}/{usage['limit']:<9} "
            f"{usage['remaining']:<7} {tag}"
        )

    lines.append("-" * 98)
    rec_bar = _bar(total_rec_used, total_rec_limit)
    lines.append(
        f"{'Total atuais (3.8/novos)':<30} {rec_bar:<28} {total_rec_used}/{total_rec_limit:<9} "
        f"{total_rec_limit - total_rec_used:<7} (3 RPM/modelo)"
    )
    if include_legacy and has_active_legacy:
        all_bar = _bar(total_all_used, total_all_limit)
        lines.append(
            f"{'Total c/ legados ativos':<30} {all_bar:<28} {total_all_used}/{total_all_limit:<9} "
            f"{total_all_limit - total_all_used:<7}"
        )
    if newly_added:
        lines.append(f"Novos modelos TTS adicionados automaticamente: {', '.join(newly_added)}")
    lines.append(
        "Dica: os contadores locais acompanham o uso feito por esta skill; "
        "para o valor exato no servidor, consulte https://aistudio.google.com/rate-limit"
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Rastreador local de cota Gemini TTS")
    sub = parser.add_subparsers(dest="command", required=False)

    p_status = sub.add_parser("status", help="Mostra cota usada, restante e reset")
    p_status.add_argument("--json", action="store_true", help="Saída em JSON")
    p_status.add_argument("--no-legacy", action="store_true", help="Oculta modelos legados")

    p_est = sub.add_parser("estimate", help="Estima quantas requisições um roteiro usa")
    p_est.add_argument("--file", type=Path, help="Arquivo de texto com o roteiro")
    p_est.add_argument("--text", type=str, help="Texto direto do roteiro")
    p_est.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS_PER_CHUNK)

    p_rec = sub.add_parser("record", help="Registra requisições manualmente")
    p_rec.add_argument("model", help="ID do modelo")
    p_rec.add_argument("--count", type=int, default=1)

    p_ex = sub.add_parser("exhaust", help="Marca um modelo como esgotado (erro 429)")
    p_ex.add_argument("model", help="ID do modelo")

    sub.add_parser("reset", help="Zera o contador local de hoje")

    args = parser.parse_args()
    cmd = args.command or "status"

    if cmd == "status":
        if getattr(args, "json", False):
            state = load_state()
            catalog = load_catalog()
            data = {
                "reset": get_reset_info(),
                "models": {
                    mid: get_model_usage(state, mid)
                    for mid in catalog["models"]
                },
            }
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            print(format_status(include_legacy=not getattr(args, "no_legacy", False)))
    elif cmd == "estimate":
        text = args.file.read_text(encoding="utf-8") if args.file else (args.text or "")
        chunks = estimate_chunks(text, max_chars=args.max_chars)
        state = load_state()
        rec_rem = (
            get_model_usage(state, "gemini-3.8-flash-tts")["remaining"]
            + get_model_usage(state, "gemini-3.8-flash-lite-tts")["remaining"]
        )
        print(f"Tamanho do roteiro: {len(text.strip())} caracteres")
        print(f"Requisições estimadas: {chunks} (blocos de até {args.max_chars} chars)")
        print(f"Restantes nos modelos atuais (3.8): {rec_rem}")
        print(
            "Status: OK"
            if chunks <= rec_rem
            else f"ATENÇÃO: faltam {chunks - rec_rem} requisição(ões) — aguarde o reset em {get_reset_info()['countdown']}"
        )
    elif cmd == "record":
        usage = record_usage(args.model, args.count)
        print(f"{usage['model_id']}: {usage['used']}/{usage['limit']} ({usage['remaining']} restantes)")
    elif cmd == "exhaust":
        usage = mark_exhausted(args.model)
        print(f"{usage['model_id']} marcado como esgotado até o reset ({get_reset_info()['reset_br']}).")
    elif cmd == "reset":
        state = _fresh_state(get_pt_now().strftime("%Y-%m-%d"))
        save_state(state)
        print("Contador local zerado.")


if __name__ == "__main__":
    main()
