#!/usr/bin/env python3
"""First-run setup and preflight check for gemini-narrator.

Checks required files, Python SDK, API key, and folder permissions, printing
ONLY instructions for the active host (Antigravity OR Claude Code).
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
SETUP_STATE_PATH = SKILL_DIR / "assets" / "setup_state.json"

REQUIRED_FILES = [
    "SKILL.md",
    "references/voices_catalog.json",
    "references/voice_profiles.json",
    "references/voice_samples_registry.json",
    "references/custom_voices.json",
    "scripts/quota.py",
    "scripts/sync_models.py",
    "scripts/archive.py",
    "scripts/voices.py",
    "scripts/preview_gallery.py",
    "scripts/narrate.py",
    "scripts/batch_narrate.py",
    "scripts/setup_check.py",
]

REQUIRED_DIRS = [
    "assets",
    "assets/samples",
    "assets/previews",
    "references",
    "scripts",
]


def detect_host(explicit: str | None) -> str:
    if explicit in ("antigravity", "claude"):
        return explicit
    # Check env hints first, then install path.
    env_keys = " ".join(os.environ.keys()).lower()
    path_str = str(SKILL_DIR).lower()
    if "claude" in path_str or "claude_code" in env_keys or "anthropic" in env_keys:
        return "claude"
    if ".agents" in path_str or ".gemini" in path_str or "antigravity" in env_keys:
        return "antigravity"
    return "unknown"


def check_sdk() -> tuple[bool, str]:
    try:
        ver = importlib.metadata.version("google-genai")
    except importlib.metadata.PackageNotFoundError:
        return False, "não instalado"
    parts = []
    for p in ver.split(".")[:2]:
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    ok = tuple(parts) >= (2, 25)
    return ok, ver


def run_checks(host: str, mark_done: bool = False) -> dict[str, Any]:
    missing_files = [f for f in REQUIRED_FILES if not (SKILL_DIR / f).exists()]
    missing_dirs = [d for d in REQUIRED_DIRS if not (SKILL_DIR / d).exists()]
    py_ok = sys.version_info >= (3, 10)
    sdk_ok, sdk_ver = check_sdk()
    key_ok = bool(os.environ.get("GEMINI_API_KEY"))

    non_exec = []
    for py_file in (SKILL_DIR / "scripts").glob("*.py"):
        if not os.access(py_file, os.X_OK):
            non_exec.append(py_file.name)

    writable_ok = os.access(SKILL_DIR / "assets", os.W_OK) if (SKILL_DIR / "assets").exists() else False

    first_run = not SETUP_STATE_PATH.exists()
    all_ok = (
        not missing_files
        and not missing_dirs
        and py_ok
        and sdk_ok
        and key_ok
        and not non_exec
        and writable_ok
    )

    if mark_done and all_ok:
        SETUP_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETUP_STATE_PATH.write_text(
            json.dumps({"initialized": True, "host": host}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return {
        "host": host,
        "first_run": first_run,
        "all_ok": all_ok,
        "python_ok": py_ok,
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "sdk_ok": sdk_ok,
        "sdk_version": sdk_ver,
        "api_key_ok": key_ok,
        "missing_files": missing_files,
        "missing_dirs": missing_dirs,
        "non_exec_scripts": non_exec,
        "writable_ok": writable_ok,
    }


def print_report(result: dict[str, Any]) -> None:
    host = result["host"]
    print(f"=== Verificação Inicial — gemini-narrator ({host}) ===")
    print(f"Primeira execução: {'sim' if result['first_run'] else 'não'}")
    print(f"Python >= 3.10:    {'OK' if result['python_ok'] else 'FALTA'} ({result['python_version']})")
    print(f"google-genai>=2.25:{'OK' if result['sdk_ok'] else 'FALTA'} ({result['sdk_version']})")
    print(f"GEMINI_API_KEY:    {'OK' if result['api_key_ok'] else 'FALTA'}")
    print(f"Arquivos/pastas:   {'OK' if not (result['missing_files'] or result['missing_dirs']) else 'FALTA'}")
    print(f"Permissão scripts: {'OK' if not result['non_exec_scripts'] else 'FALTA'}")
    print(f"Escrita em assets: {'OK' if result['writable_ok'] else 'FALTA'}")

    if result["missing_dirs"]:
        print("\nPastas faltando:", ", ".join(result["missing_dirs"]))
    if result["missing_files"]:
        print("Arquivos faltando:", ", ".join(result["missing_files"]))
    if result["non_exec_scripts"]:
        print("Scripts sem permissão de execução:", ", ".join(result["non_exec_scripts"]))

    if result["all_ok"]:
        print("\nTudo pronto para gerar narrações!")
        return

    print("\n--- Pendências para configurar ---")
    if not result["sdk_ok"]:
        print("1. Instalar SDK:")
        print('   pip install "google-genai>=2.25.0"')
    if result["missing_dirs"] or result["non_exec_scripts"]:
        print("2. Criar pastas e dar permissão aos scripts:")
        print(f"   mkdir -p {SKILL_DIR}/assets/samples {SKILL_DIR}/assets/previews")
        print(f"   chmod +x {SKILL_DIR}/scripts/*.py")

    if host == "antigravity":
        print("\n--- Configuração específica (Antigravity) ---")
        print("- Pasta da skill (projeto): .agents/skills/gemini-narrator/")
        print("- Pasta da skill (global):  ~/.gemini/config/skills/gemini-narrator/")
        if not result["api_key_ok"]:
            print("- Chave da API: configure GEMINI_API_KEY no painel seguro de credenciais do Antigravity (ou export GEMINI_API_KEY no ambiente).")
        print("- Permissões necessárias: execução de comandos Python locais e escrita em assets/samples/, assets/previews/, assets/quota_state.json e references/.")
    elif host == "claude":
        print("\n--- Configuração específica (Claude Code) ---")
        print("- Pasta da skill (projeto): .claude/skills/gemini-narrator/")
        print("- Pasta da skill (global):  ~/.claude/skills/gemini-narrator/")
        if not result["api_key_ok"]:
            print("- Chave da API: defina GEMINI_API_KEY no ambiente ou no arquivo de configurações do Claude Code (~/.claude/settings.json em env).")
        print("- Permissões recomendadas (.claude/settings.json):")
        print('  "permissions": { "allow": ["Bash(python3 *gemini-narrator/scripts/*)"] }')
    else:
        print("\n--- Ambiente não identificado ---")
        print("Execute novamente com --host antigravity ou --host claude para ver apenas as instruções do seu ambiente.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verificação inicial da skill gemini-narrator")
    parser.add_argument("--host", choices=["antigravity", "claude"], help="Ambiente atual")
    parser.add_argument("--mark-done", action="store_true", help="Salva setup_state.json se tudo estiver OK")
    parser.add_argument("--json", action="store_true", help="Saída em JSON")
    args = parser.parse_args()

    host = detect_host(args.host)
    result = run_checks(host, mark_done=args.mark_done)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print_report(result)
    sys.exit(0 if result["all_ok"] else 1)


if __name__ == "__main__":
    main()
