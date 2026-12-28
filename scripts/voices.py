#!/usr/bin/env python3
"""List prebuilt/custom Gemini TTS voices, manage channel profiles, and save unique samples."""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import archive  # noqa: E402
import quota  # noqa: E402

SKILL_DIR = SCRIPT_DIR.parent
CATALOG_PATH = SKILL_DIR / "references" / "voices_catalog.json"
CUSTOM_PATH = SKILL_DIR / "references" / "custom_voices.json"
PROFILES_PATH = SKILL_DIR / "references" / "voice_profiles.json"
SAMPLES_DIR = SKILL_DIR / "assets" / "samples"
PREVIEWS_DIR = SKILL_DIR / "assets" / "previews"


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def save_custom(data: dict[str, Any]) -> None:
    CUSTOM_PATH.parent.mkdir(parents=True, exist_ok=True)
    CUSTOM_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def get_client():
    if not os.environ.get("GEMINI_API_KEY"):
        print("Erro: variável de ambiente GEMINI_API_KEY não definida.", file=sys.stderr)
        sys.exit(1)
    try:
        from google import genai
    except ImportError:
        print("Erro: instale o SDK atual com: pip install 'google-genai>=2.25.0'", file=sys.stderr)
        sys.exit(1)
    return genai.Client(http_options={"api_version": "v1beta"})


def cmd_list(args: argparse.Namespace) -> None:
    catalog = load_json(CATALOG_PATH, {"prebuilt_voices": [], "official_samples": []})
    custom = load_json(CUSTOM_PATH, {"voices": []})
    search = (args.search or "").strip().lower()

    print("=== 30 Vozes de Estúdio Pré-construídas ===")
    print(f"{'Voz (ID)':<16} {'Estilo':<22} {'Prévia':<8} {'Indicação'}")
    print("-" * 88)
    for v in catalog["prebuilt_voices"]:
        haystack = f"{v['id']} {v['style_en']} {v['style_pt']} {v['best_for']}".lower()
        if search and search not in haystack:
            continue
        cached = (PREVIEWS_DIR / f"{v['id']}.wav").exists()
        status = "local" if cached else "-"
        style = f"{v['style_pt']} ({v['style_en']})"
        print(f"{v['id']:<16} {style:<22} {status:<8} {v['best_for']}")

    if custom.get("voices"):
        print("\n=== Vozes Personalizadas Salvas (Voice Design) ===")
        for v in custom["voices"]:
            haystack = f"{v.get('display_name','')} {v.get('description','')} {v.get('language_code','')}".lower()
            if search and search not in haystack:
                continue
            print(
                f"- {v['display_name']} | ID: {v['id']} | idioma: {v.get('language_code','-')} "
                f"| arquivo: {v.get('sample_file', '-')}"
            )

    print(f"\nPasta de amostras salvas: file://{SAMPLES_DIR.resolve()}")
    print("=== 6 Amostras Oficiais (.m4a) do Google AI Studio ===")
    for s in catalog.get("official_samples", []):
        print(f"- {s['name']}: {s['url']}")

    print(
        "\nPlayground gratuito (2.000+ vozes): "
        "https://aistudio.google.com/generate-speech?model=gemini-3.8-flash-tts"
    )


def cmd_profiles(_args: argparse.Namespace) -> None:
    profiles = load_json(PROFILES_PATH, {"profiles": {}}).get("profiles", {})
    print("=== Perfis de Voz Prontos do Canal ===")
    for key, p in profiles.items():
        cached = archive.find_existing_sample(profile_key=key)
        cache_info = f"salva -> {cached['sample_file']}" if cached else "ainda não gerada"
        print(f"\n[{key}] {p['label']}")
        print(f"  Uso:        {p['use_case']}")
        print(f"  Idioma:     {p['language_code']} | Gênero: {p['gender']}")
        print(f"  Base:       {p['prebuilt_base']} (alternativas: {', '.join(p.get('prebuilt_alternatives', []))})")
        print(f"  Estilo:     {p['style']}")
        print(f"  Prompt VD:  {p['design_prompt']}")
        print(f"  Amostra:    {cache_info}")
    print(f"\nPasta das amostras: file://{SAMPLES_DIR.resolve()}")


def cmd_saved(args: argparse.Namespace) -> None:
    registry = archive.load_registry()
    samples = registry.get("samples", [])
    print(f"Pasta de amostras salvas: file://{SAMPLES_DIR.resolve()}")
    if not samples:
        print("Nenhuma amostra salva ainda em assets/samples/.")
        return

    search = (args.search or "").strip().lower()
    print(f"\n=== Amostras Únicas Salvas ({len(samples)}) ===")
    for s in samples:
        haystack = f"{s.get('unique_name','')} {s.get('label','')} {s.get('voice_id','')} {s.get('style','')} {s.get('design_prompt','')}".lower()
        if search and search not in haystack:
            continue
        full_path = (SKILL_DIR / s["sample_file"]).resolve()
        exists_flag = "OK" if full_path.exists() else "AUSENTE"
        print(f"\n- {s['unique_name']} [{exists_flag}]")
        print(f"  Label/Perfil: {s.get('label')} ({s.get('profile_key') or '-'})")
        print(f"  Voz/Modelo:   {s.get('voice_id')} ({s.get('voice_type')}) | {s.get('model')} | {s.get('language_code')}")
        if s.get("style"):
            print(f"  Estilo:       {s['style']}")
        if s.get("design_prompt"):
            print(f"  Prompt VD:    {s['design_prompt']}")
        print(f"  Arquivo:      file://{full_path}")


def cmd_library(args: argparse.Namespace) -> None:
    client = get_client()
    kwargs: dict[str, Any] = {"type_": ["prebuilt"], "page_size": args.limit}
    if args.lang:
        kwargs["language_code"] = [args.lang]
    if args.gender:
        kwargs["gender"] = [args.gender]
    if args.pitch:
        kwargs["pitch"] = [args.pitch]
    if args.search:
        kwargs["search"] = args.search

    response = client.voices.list(**kwargs)
    voices = response.voices or []
    if not voices:
        print("Nenhuma voz encontrada com esses filtros.")
        return

    for v in voices:
        print(
            f"{v.id} | {v.display_name} ({v.language_code}, {v.accent}, "
            f"{v.gender}, pitch={v.pitch}): {v.description}"
        )


def cmd_create(args: argparse.Namespace) -> None:
    client = get_client()
    payload: dict[str, Any] = {
        "model": args.model,
        "type": "prompted",
        "display_name": args.name,
        "language_code": args.lang,
        "prompted": {"input": args.description},
    }
    if args.gender:
        payload["gender"] = args.gender

    print(f"Criando voz personalizada '{args.name}' ({args.lang}) via Voice Design...")
    created = client.voices.create(store=True, voice=payload)
    voice_id = created.id

    saved_entry = None
    if getattr(created, "sample_audio", None) and getattr(created.sample_audio, "data", None):
        raw = created.sample_audio.data
        audio_bytes = base64.b64decode(raw) if isinstance(raw, str) else raw
        saved_entry = archive.save_sample(
            audio_bytes,
            label=args.name,
            voice_id=voice_id,
            voice_type="prompted",
            model=args.model,
            language_code=args.lang,
            gender=args.gender or "",
            design_prompt=args.description,
            profile_key=args.profile or "",
            notes="Amostra retornada pelo Voice Design (CreateVoice).",
        )

    data = load_json(CUSTOM_PATH, {"voices": []})
    data.setdefault("voices", []).append(
        {
            "id": voice_id,
            "display_name": args.name,
            "language_code": args.lang,
            "gender": args.gender or "",
            "description": args.description,
            "model": args.model,
            "profile_key": args.profile or "",
            "unique_name": saved_entry["unique_name"] if saved_entry else "",
            "sample_file": saved_entry["sample_file"] if saved_entry else "",
        }
    )
    save_custom(data)

    print(f"Voz criada com sucesso! ID: {voice_id}")
    if saved_entry:
        print(f"Amostra única salva em: file://{(SKILL_DIR / saved_entry['sample_file']).resolve()}")
    print(f"Pasta de amostras: file://{SAMPLES_DIR.resolve()}")


def cmd_generate_profile(args: argparse.Namespace) -> None:
    profiles = load_json(PROFILES_PATH, {"profiles": {}}).get("profiles", {})
    p = profiles.get(args.profile)
    if not p:
        print(f"Erro: perfil '{args.profile}' não encontrado. Opções: {', '.join(profiles.keys())}", file=sys.stderr)
        sys.exit(1)

    if not args.force:
        existing = archive.find_existing_sample(profile_key=args.profile)
        if existing:
            print(f"[cache] Amostra já existe para '{args.profile}' — nenhuma cota consumida:")
            print(f"  Nome único: {existing['unique_name']}")
            print(f"  Arquivo:    file://{(SKILL_DIR / existing['sample_file']).resolve()}")
            print(f"  Pasta:      file://{SAMPLES_DIR.resolve()}")
            return

    if args.mode == "voice-design":
        create_args = argparse.Namespace(
            name=p["unique_prefix"],
            lang=p["language_code"],
            gender=p["gender"],
            description=p["design_prompt"],
            model=args.model,
            profile=args.profile,
        )
        cmd_create(create_args)
        return

    # Prebuilt voice + rich descriptive style direction (uses 1 TTS request).
    model_id = quota.pick_best_model(preferred=args.model, include_legacy=args.include_legacy)
    if not model_id:
        reset = quota.get_reset_info()
        print(f"Erro: cota diária esgotada. Próximo reset: {reset['reset_br']} (faltam {reset['countdown']}).", file=sys.stderr)
        sys.exit(2)

    client = get_client()
    voice_name = args.voice or p["prebuilt_base"]
    print(f"Gerando amostra do perfil '{args.profile}' (voz={voice_name}, modelo={model_id})...")
    try:
        interaction = client.interactions.create(
            model=model_id,
            input=[{
                "type": "user_input",
                "content": [{
                    "type": "text",
                    "text": args.text or p["sample_text"],
                    "annotations": [{
                        "type": "speech_metadata",
                        "style": p["style"],
                    }],
                }],
            }],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": voice_name}]},
        )
        raw = interaction.output_audio.data
        audio_bytes = base64.b64decode(raw) if isinstance(raw, str) else raw
        entry = archive.save_sample(
            audio_bytes,
            label=p["unique_prefix"],
            voice_id=voice_name,
            voice_type="profile",
            model=model_id,
            language_code=p["language_code"],
            gender=p["gender"],
            style=p["style"],
            design_prompt=p["design_prompt"],
            sample_text=args.text or p["sample_text"],
            profile_key=args.profile,
            notes=p["use_case"],
        )
        usage = quota.record_usage(model_id, 1)
        print(f"Amostra salva! Nome único: {entry['unique_name']}")
        print(f"Arquivo: file://{(SKILL_DIR / entry['sample_file']).resolve()}")
        print(f"Pasta:   file://{SAMPLES_DIR.resolve()}")
        print(f"Cota ({model_id}): {usage['used']}/{usage['limit']} usados | {usage['remaining']} restantes hoje")
    except Exception as exc:
        msg = str(exc)
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            quota.mark_exhausted(model_id)
            print(f"Limite atingido (429) em {model_id}. Marcado como esgotado até o reset.", file=sys.stderr)
            sys.exit(2)
        print(f"Erro ao gerar amostra: {msg}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Gerenciar vozes e amostras Gemini TTS")
    sub = parser.add_subparsers(dest="command", required=False)

    p_list = sub.add_parser("list", help="Lista as 30 vozes prontas, custom e amostras oficiais")
    p_list.add_argument("--search", help="Filtrar por nome, estilo ou finalidade")

    sub.add_parser("profiles", help="Lista os perfis prontos do canal (ex.: professora_infantil, documentario_firme)")

    p_saved = sub.add_parser("saved", help="Lista todas as amostras únicas salvas em assets/samples/")
    p_saved.add_argument("--search", help="Filtrar amostras salvas")

    p_lib = sub.add_parser("library", help="Consulta a Biblioteca Estendida (2.000+ vozes) via API")
    p_lib.add_argument("--lang", help="Código BCP-47 (ex.: pt-BR, en-US)")
    p_lib.add_argument("--gender", choices=["female", "male", "neutral"])
    p_lib.add_argument("--pitch", choices=["low", "medium", "high"])
    p_lib.add_argument("--search", help="Texto para buscar")
    p_lib.add_argument("--limit", type=int, default=30)

    p_create = sub.add_parser("create", help="Cria uma voz personalizada via Voice Design")
    p_create.add_argument("--name", required=True, help="Nome amigável da voz")
    p_create.add_argument("--lang", default="pt-BR", help="Idioma BCP-47 (ex.: pt-BR)")
    p_create.add_argument("--gender", choices=["female", "male", "neutral"])
    p_create.add_argument("--description", required=True, help="Descrição da voz em texto")
    p_create.add_argument("--profile", default="", help="Chave de perfil opcional")
    p_create.add_argument("--model", default="gemini-3.8-flash-tts")

    p_gen = sub.add_parser("generate-profile", help="Gera e salva amostra única de um perfil do canal")
    p_gen.add_argument("profile", help="Chave do perfil (ex.: professora_infantil, documentario_firme)")
    p_gen.add_argument("--mode", choices=["prebuilt", "voice-design"], default="prebuilt")
    p_gen.add_argument("--voice", help="Substitui a voz prebuilt padrão do perfil")
    p_gen.add_argument("--text", help="Substitui o texto de amostra do perfil")
    p_gen.add_argument("--model", default="gemini-3.8-flash-tts")
    p_gen.add_argument("--include-legacy", action="store_true")
    p_gen.add_argument("--force", action="store_true", help="Gera uma nova amostra mesmo se já existir em cache")

    args = parser.parse_args()
    cmd = args.command or "list"
    if cmd == "list":
        cmd_list(args)
    elif cmd == "profiles":
        cmd_profiles(args)
    elif cmd == "saved":
        cmd_saved(args)
    elif cmd == "library":
        cmd_library(args)
    elif cmd == "create":
        cmd_create(args)
    elif cmd == "generate-profile":
        cmd_generate_profile(args)


if __name__ == "__main__":
    main()
