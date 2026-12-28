#!/usr/bin/env python3
"""Generate cached voice preview WAVs and a self-contained HTML preview gallery."""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import quota  # noqa: E402

SKILL_DIR = SCRIPT_DIR.parent
CATALOG_PATH = SKILL_DIR / "references" / "voices_catalog.json"
CUSTOM_PATH = SKILL_DIR / "references" / "custom_voices.json"
PREVIEWS_DIR = SKILL_DIR / "assets" / "previews"
GALLERY_PATH = SKILL_DIR / "assets" / "preview_gallery.html"

DEFAULT_SAMPLE_TEXT = {
    "pt-BR": "Olá! Esta é uma prévia da minha voz para a narração dos vídeos do seu canal.",
    "pt-PT": "Olá! Esta é uma prévia da minha voz para a narração dos vídeos do seu canal.",
    "en-US": "Hello! This is a preview of my voice for your channel's video narrations.",
    "es-ES": "¡Hola! Esta es una vista previa de mi voz para la narración de los videos de tu canal.",
}


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def build_html() -> Path:
    catalog = load_json(CATALOG_PATH, {"prebuilt_voices": [], "official_samples": [], "models": {}})
    custom = load_json(CUSTOM_PATH, {"voices": []})
    state = quota.load_state()
    reset = quota.get_reset_info()

    model_rows = []
    for mid, meta in catalog.get("models", {}).items():
        u = quota.get_model_usage(state, mid)
        badge_cls = "rec" if meta["status"] == "recommended" else "legacy"
        label_status = "Recomendado" if meta["status"] == "recommended" else "Legado (até 30/01/2027)"
        pct = int(round((u["used"] / u["limit"]) * 100)) if u["limit"] > 0 else 0
        bar_cls = "fill exhausted" if u["exhausted"] else ("fill warn" if pct >= 70 else "fill ok")
        model_rows.append(
            f"<tr>"
            f"<td><code>{html.escape(mid)}</code></td>"
            f"<td style='min-width:170px'>"
            f"<div class='bar'><div class='{bar_cls}' style='width:{min(100, pct)}%'></div></div>"
            f"<span class='bar-label'>{pct}% usado · {u['remaining']} restantes</span>"
            f"</td>"
            f"<td><strong>{u['used']} / {u['limit']}</strong></td>"
            f"<td><strong>{u['remaining']}</strong></td>"
            f"<td>{u['rpm']}</td>"
            f"<td><span class='badge {badge_cls}'>{label_status}</span></td>"
            f"</tr>"
        )

    official_cards = []
    for s in catalog.get("official_samples", []):
        local_rel = s.get("local_file", "")
        local_path = SKILL_DIR / local_rel if local_rel else None
        if local_path and local_path.exists():
            try:
                src = str(local_path.resolve().relative_to(GALLERY_PATH.parent.resolve()))
            except ValueError:
                src = s["url"]
            badge_label = "Local · 0 cota"
        else:
            src = s["url"]
            badge_label = "Oficial Google"
        official_cards.append(
            f"<div class='card'>"
            f"<div class='card-top'><strong>{html.escape(s['name'])}</strong><span class='badge official'>{badge_label}</span></div>"
            f"<p class='desc'>{html.escape(s['description'])}</p>"
            f"<audio controls preload='none' src='{html.escape(src)}'></audio>"
            f"</div>"
        )

    registry = load_json(SKILL_DIR / "references" / "voice_samples_registry.json", {"samples": []})
    latest_by_voice: dict[str, dict[str, Any]] = {}
    for entry in registry.get("samples", []):
        vid = entry.get("voice_id", "")
        rel = entry.get("sample_file", "")
        if vid and rel and (SKILL_DIR / rel).exists():
            latest_by_voice[vid.lower()] = entry

    voice_cards = []
    for v in catalog.get("prebuilt_voices", []):
        sample = latest_by_voice.get(v["id"].lower())
        wav_path = PREVIEWS_DIR / f"{v['id']}.wav"
        meta_line = html.escape(v["style_en"])
        extra_badges = ""
        search_extra = ""
        if sample:
            sample_path = SKILL_DIR / sample["sample_file"]
            try:
                src = str(sample_path.resolve().relative_to(GALLERY_PATH.parent.resolve()))
            except ValueError:
                src = f"previews/{v['id']}.wav"
            seq_str = f"{int(sample.get('seq_id', 0)):03d}" if str(sample.get("seq_id", "")).isdigit() else ""
            gender = (sample.get("gender") or "").lower()
            model_used = sample.get("model") or ""
            profile_key = sample.get("profile_key") or ""
            if seq_str:
                extra_badges += f"<span class='badge official'>#{seq_str}</span> "
            if gender in ("male", "female"):
                extra_badges += f"<span class='badge custom'>{gender}</span> "
            meta_line = f"{html.escape(v['style_en'])} · <code>{html.escape(model_used)}</code>"
            search_extra = f" {seq_str} {gender} {model_used} {profile_key} {sample.get('unique_name', '')}"
            audio_block = f"<audio controls preload='none' src='{html.escape(src)}'></audio>"
        elif wav_path.exists():
            audio_block = f"<audio controls preload='none' src='previews/{html.escape(v['id'])}.wav'></audio>"
        else:
            audio_block = (
                f"<div class='no-audio'>Prévia local ainda não gerada. Rode: "
                f"<code>python3 scripts/preview_gallery.py generate --voices {html.escape(v['id'])}</code></div>"
            )
        search_attr = html.escape(
            f"{v['id']} {v['style_en']} {v['style_pt']} {v['best_for']}{search_extra}".lower()
        )
        voice_cards.append(
            f"<div class='card voice-card' data-search='{search_attr}' data-style='{html.escape(v['style_en'].lower())}'>"
            f"<div class='card-top'><strong>{html.escape(v['id'])}</strong><div>{extra_badges}<span class='badge style'>{html.escape(v['style_pt'])}</span></div></div>"
            f"<p class='sub'>{meta_line}</p>"
            f"<p class='desc'>{html.escape(v['best_for'])}</p>"
            f"{audio_block}"
            f"</div>"
        )

    custom_cards = []
    for v in custom.get("voices", []):
        pfile = Path(v.get("preview_file", "")) if v.get("preview_file") else None
        if pfile and pfile.exists():
            try:
                rel = pfile.resolve().relative_to(GALLERY_PATH.parent.resolve())
                audio_block = f"<audio controls preload='none' src='{html.escape(str(rel))}'></audio>"
            except ValueError:
                audio_block = f"<audio controls preload='none' src='file://{html.escape(str(pfile.resolve()))}'></audio>"
        else:
            audio_block = "<div class='no-audio'>Sem arquivo de prévia local.</div>"
        custom_cards.append(
            f"<div class='card'>"
            f"<div class='card-top'><strong>{html.escape(v.get('display_name', v['id']))}</strong><span class='badge custom'>{html.escape(v.get('language_code', 'custom'))}</span></div>"
            f"<p class='sub'><code>{html.escape(v['id'])}</code></p>"
            f"<p class='desc'>{html.escape(v.get('description', ''))}</p>"
            f"{audio_block}"
            f"</div>"
        )

    custom_section = (
        f"<section><h2>Vozes Personalizadas (Voice Design)</h2><div class='grid'>{''.join(custom_cards)}</div></section>"
        if custom_cards
        else ""
    )

    page = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Galeria de Vozes — Gemini TTS</title>
  <style>
    :root {{
      --bg: #0b1020;
      --surface: #131b33;
      --border: #243054;
      --text: #e8eefc;
      --muted: #9aa7c7;
      --accent: #6aa9ff;
      --ok: #38d39f;
      --warn: #f5b942;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 24px;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; }}
    h1 {{ margin: 0 0 6px; font-size: 1.65rem; }}
    h2 {{ margin: 28px 0 12px; font-size: 1.2rem; }}
    p.lead {{ margin: 0 0 18px; color: var(--muted); }}
    .quota-box {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      overflow-x: auto;
    }}
    .reset-info {{ color: var(--warn); font-size: 0.92rem; margin: 0 0 10px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    th, td {{ padding: 8px 10px; text-align: left; border-bottom: 1px solid var(--border); }}
    th {{ color: var(--muted); font-weight: 600; }}
    .controls {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      margin: 12px 0 16px;
    }}
    input[type="search"] {{
      flex: 1;
      min-width: 240px;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font-size: 0.95rem;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
      gap: 14px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
    .sub {{ margin: 0; color: var(--muted); font-size: 0.8rem; }}
    .desc {{ margin: 0 0 6px; color: #cbd5f0; font-size: 0.88rem; flex: 1; }}
    .badge {{
      font-size: 0.72rem;
      padding: 2px 8px;
      border-radius: 999px;
      white-space: nowrap;
    }}
    .badge.style {{ background: rgba(106,169,255,0.16); color: var(--accent); }}
    .badge.official {{ background: rgba(56,211,159,0.16); color: var(--ok); }}
    .badge.custom {{ background: rgba(245,185,66,0.18); color: var(--warn); }}
    .badge.rec {{ background: rgba(56,211,159,0.16); color: var(--ok); }}
    .badge.legacy {{ background: rgba(245,185,66,0.18); color: var(--warn); }}
    .bar {{
      width: 100%;
      height: 10px;
      border-radius: 999px;
      background: rgba(255,255,255,0.08);
      overflow: hidden;
      margin-bottom: 4px;
    }}
    .fill {{ height: 100%; border-radius: 999px; transition: width 0.2s ease; }}
    .fill.ok {{ background: var(--ok); }}
    .fill.warn {{ background: var(--warn); }}
    .fill.exhausted {{ background: #ef6461; }}
    .bar-label {{ font-size: 0.74rem; color: var(--muted); }}
    audio {{ width: 100%; height: 34px; }}
    .no-audio {{
      font-size: 0.78rem;
      color: var(--muted);
      background: rgba(255,255,255,0.03);
      border: 1px dashed var(--border);
      border-radius: 8px;
      padding: 8px;
    }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.82em; }}
    .links {{ margin-top: 24px; color: var(--muted); font-size: 0.88rem; }}
    a {{ color: var(--accent); }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Galeria de Vozes — Gemini TTS (Free Tier)</h1>
    <p class="lead">Ouça e compare as vozes antes de gerar a narração do vídeo. Prévias em cache local não consomem cota.</p>

    <div class="quota-box">
      <p class="reset-info">Próximo reset da cota diária: <strong>{html.escape(reset['reset_br'])}</strong> (faltam {html.escape(reset['countdown'])})</p>
      <table>
        <thead><tr><th>Modelo</th><th>Uso</th><th>Usado / Limite</th><th>Restantes</th><th>RPM</th><th>Status</th></tr></thead>
        <tbody>{''.join(model_rows)}</tbody>
      </table>
    </div>

    {custom_section}

    <section>
      <h2>Amostras Oficiais do Google AI Studio (.m4a — 0 cota)</h2>
      <div class="grid">{''.join(official_cards)}</div>
    </section>

    <section>
      <h2>30 Vozes de Estúdio Pré-construídas</h2>
      <div class="controls">
        <input id="search" type="search" placeholder="Filtrar por nome, estilo ou finalidade (ex.: documentário, shorts, suave, Kore)..." />
      </div>
      <div class="grid" id="voice-grid">{''.join(voice_cards)}</div>
    </section>

    <p class="links">
      Explorar as 2.000+ vozes gratuitas no navegador:
      <a href="https://aistudio.google.com/generate-speech?model=gemini-3.8-flash-tts" target="_blank" rel="noopener">Speech Playground</a> ·
      <a href="https://aistudio.google.com/apps/bundled/voice-library" target="_blank" rel="noopener">Gemini Voice Library</a> ·
      <a href="https://aistudio.google.com/rate-limit" target="_blank" rel="noopener">Painel de Limites</a>
    </p>
  </div>

  <script>
    const input = document.getElementById('search');
    const cards = Array.from(document.querySelectorAll('.voice-card'));
    input.addEventListener('input', () => {{
      const q = input.value.trim().toLowerCase();
      for (const c of cards) {{
        c.style.display = !q || c.dataset.search.includes(q) ? '' : 'none';
      }}
    }});
  </script>
</body>
</html>
"""
    GALLERY_PATH.parent.mkdir(parents=True, exist_ok=True)
    GALLERY_PATH.write_text(page, encoding="utf-8")
    return GALLERY_PATH


def cmd_generate(args: argparse.Namespace) -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        print("Erro: variável GEMINI_API_KEY não definida.", file=sys.stderr)
        sys.exit(1)
    try:
        from google import genai
    except ImportError:
        print("Erro: instale o SDK com: pip install 'google-genai>=2.25.0'", file=sys.stderr)
        sys.exit(1)

    catalog = load_json(CATALOG_PATH, {"prebuilt_voices": []})
    by_id = {v["id"].lower(): v for v in catalog["prebuilt_voices"]}
    requested = [x.strip() for x in args.voices.split(",") if x.strip()] if args.voices else [v["id"] for v in catalog["prebuilt_voices"]]

    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    pending = []
    for name in requested:
        v = by_id.get(name.lower())
        if not v:
            print(f"Aviso: voz '{name}' não encontrada no catálogo das 30 vozes.", file=sys.stderr)
            continue
        out = PREVIEWS_DIR / f"{v['id']}.wav"
        if out.exists() and not args.overwrite:
            print(f"[cache] {v['id']} já existe em {out}")
            continue
        pending.append((v, out))

    if not pending:
        print("Nenhuma prévia nova para gerar.")
        print(f"Galeria atualizada em: {build_html()}")
        return

    sample_text = args.text or DEFAULT_SAMPLE_TEXT.get(args.lang, DEFAULT_SAMPLE_TEXT["pt-BR"])
    client = genai.Client(http_options={"api_version": "v1beta"})

    generated = 0
    for idx, (v, out) in enumerate(pending):
        model_id = quota.pick_best_model(preferred=args.model, include_legacy=args.include_legacy)
        if not model_id:
            reset = quota.get_reset_info()
            print(f"Cota diária esgotada. Restantes para gerar depois: {len(pending) - idx}. Reset em {reset['reset_br']}.")
            break

        if generated > 0:
            # Respect 3 RPM free-tier limit safely.
            time.sleep(21)

        try:
            print(f"Gerando prévia de {v['id']} com {model_id}...")
            interaction = client.interactions.create(
                model=model_id,
                input=[{
                    "type": "user_input",
                    "content": [{
                        "type": "text",
                        "text": sample_text,
                        "annotations": [{
                            "type": "speech_metadata",
                            "style": v["sample_style"],
                        }],
                    }],
                }],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": v["id"]}]},
            )
            audio_data = interaction.output_audio.data
            audio_bytes = base64.b64decode(audio_data) if isinstance(audio_data, str) else audio_data
            out.write_bytes(audio_bytes)
            usage = quota.record_usage(model_id, 1)
            generated += 1
            print(f"  OK -> {out} ({model_id}: {usage['remaining']} restantes hoje)")
        except Exception as exc:
            msg = str(exc)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                quota.mark_exhausted(model_id)
                print(f"  Limite atingido (429) em {model_id}. Marcado como esgotado até o reset.")
                continue
            print(f"  Erro ao gerar {v['id']}: {msg}", file=sys.stderr)
            break

    gallery = build_html()
    print(f"Galeria HTML atualizada: {gallery}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Galeria HTML e cache de prévias Gemini TTS")
    sub = parser.add_subparsers(dest="command", required=False)

    sub.add_parser("build", help="Gera assets/preview_gallery.html (0 cota)")

    p_gen = sub.add_parser("generate", help="Gera prévias .wav em cache (consome 1 req por voz)")
    p_gen.add_argument("--voices", help="Lista separada por vírgula (ex.: Charon,Kore,Puck)")
    p_gen.add_argument("--lang", default="pt-BR", help="Idioma da frase de teste (padrão: pt-BR)")
    p_gen.add_argument("--text", help="Frase customizada de prévia")
    p_gen.add_argument("--model", default="gemini-3.8-flash-tts")
    p_gen.add_argument("--include-legacy", action="store_true", help="Permite usar 3.1/2.5 Flash TTS")
    p_gen.add_argument("--overwrite", action="store_true", help="Regerar prévias já existentes")

    args = parser.parse_args()
    cmd = args.command or "build"
    if cmd == "build":
        path = build_html()
        print(f"Galeria gerada em: {path}")
    elif cmd == "generate":
        cmd_generate(args)


if __name__ == "__main__":
    main()
