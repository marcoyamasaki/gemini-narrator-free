#!/usr/bin/env python3
"""Generate channel video narrations with Gemini TTS Free Tier.

Automatically splits long scripts into safe chunks, respects RPM/RPD limits,
tracks local daily quota (00:00 PT reset -> BRT), and concatenates WAV chunks.
"""

from __future__ import annotations

import argparse
import base64
import io
import os
import sys
import time
import wave
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import archive  # noqa: E402
import quota  # noqa: E402


def split_script(text: str, max_chars: int = quota.DEFAULT_MAX_CHARS_PER_CHUNK) -> list[str]:
    clean = text.strip()
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]

    paragraphs = [p.strip() for p in clean.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
            # Split oversized paragraph on sentence boundaries.
            words = para.split()
            buf = ""
            for w in words:
                candidate = f"{buf} {w}".strip()
                if len(candidate) > max_chars and buf:
                    chunks.append(buf)
                    buf = w
                else:
                    buf = candidate
            if buf:
                if current and len(current) + 2 + len(buf) <= max_chars:
                    current = f"{current}\n\n{buf}"
                else:
                    if current:
                        chunks.append(current)
                    current = buf
            continue

        candidate = f"{current}\n\n{para}".strip() if current else para
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = para

    if current:
        chunks.append(current)
    return chunks


def concat_wav_bytes(wav_list: list[bytes]) -> bytes:
    if len(wav_list) == 1:
        return wav_list[0]
    out_buf = io.BytesIO()
    params = None
    with wave.open(out_buf, "wb") as out_wav:
        for data in wav_list:
            with wave.open(io.BytesIO(data), "rb") as in_wav:
                if params is None:
                    params = in_wav.getparams()
                    out_wav.setparams(params)
                out_wav.writeframes(in_wav.readframes(in_wav.getnframes()))
    return out_buf.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="Gerar narração de vídeo com Gemini TTS gratuito")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", type=Path, help="Arquivo .txt/.md com o roteiro")
    group.add_argument("--text", type=str, help="Texto direto da narração")

    parser.add_argument("--voice", required=True, help="Nome da voz (ex.: Charon) ou ID custom (voice_...)")
    parser.add_argument("--style", default="", help="Direção de estilo (ex.: 'calmo, informativo e envolvente')")
    parser.add_argument("--lang", default="pt-BR", help="Idioma da narração (informativo para o log)")
    parser.add_argument("--model", default="gemini-3.8-flash-tts", help="Modelo preferencial")
    parser.add_argument("--include-legacy", action="store_true", help="Permite fallback para 3.1/2.5 Flash TTS")
    parser.add_argument("--out", type=Path, required=True, help="Caminho do arquivo .wav de saída")
    parser.add_argument("--max-chars", type=int, default=quota.DEFAULT_MAX_CHARS_PER_CHUNK)
    parser.add_argument("--dry-run", action="store_true", help="Apenas mostra a estimativa e cota sem chamar a API")
    args = parser.parse_args()

    text = args.file.read_text(encoding="utf-8") if args.file else args.text
    chunks = split_script(text, max_chars=args.max_chars)
    if not chunks:
        print("Erro: roteiro vazio.", file=sys.stderr)
        sys.exit(1)

    state = quota.load_state()
    reset = quota.get_reset_info()
    rec_rem = (
        quota.get_model_usage(state, "gemini-3.8-flash-tts")["remaining"]
        + quota.get_model_usage(state, "gemini-3.8-flash-lite-tts")["remaining"]
    )
    print(f"Idioma: {args.lang} | Voz: {args.voice} | Blocos necessários: {len(chunks)}")
    print(f"Cota restante (modelos 3.8): {rec_rem} req | Reset: {reset['reset_br']} (faltam {reset['countdown']})")

    if args.dry_run:
        print("[dry-run] Nenhuma requisição foi enviada.")
        return

    if not os.environ.get("GEMINI_API_KEY"):
        print("Erro: variável GEMINI_API_KEY não definida.", file=sys.stderr)
        sys.exit(1)

    try:
        from google import genai
    except ImportError:
        print("Erro: instale o SDK com: pip install 'google-genai>=2.25.0'", file=sys.stderr)
        sys.exit(1)

    client = genai.Client(http_options={"api_version": "v1beta"})
    wav_parts: list[bytes] = []

    for idx, chunk in enumerate(chunks, start=1):
        if idx > 1:
            # Stay safely under 3 RPM limit.
            print("Aguardando 21s para respeitar o limite de 3 RPM...")
            time.sleep(21)

        success = False
        while not success:
            model_id = quota.pick_best_model(
                preferred=args.model,
                include_legacy=args.include_legacy,
            )
            if not model_id:
                print(
                    f"Erro: cota diária esgotada no bloco {idx}/{len(chunks)}. "
                    f"Próximo reset: {reset['reset_br']} (faltam {reset['countdown']}).",
                    file=sys.stderr,
                )
                sys.exit(2)

            content_item: dict = {"type": "text", "text": chunk}
            if args.style.strip():
                content_item["annotations"] = [{
                    "type": "speech_metadata",
                    "style": args.style.strip(),
                }]

            print(f"[{idx}/{len(chunks)}] Gerando com {model_id} ({len(chunk)} chars)...")
            try:
                interaction = client.interactions.create(
                    model=model_id,
                    input=[{"type": "user_input", "content": [content_item]}],
                    response_format={"type": "audio"},
                    generation_config={"speech_config": [{"voice": args.voice}]},
                )
                audio_data = interaction.output_audio.data
                audio_bytes = base64.b64decode(audio_data) if isinstance(audio_data, str) else audio_data
                wav_parts.append(audio_bytes)
                usage = quota.record_usage(model_id, 1)
                print(f"  OK ({model_id}: {usage['used']}/{usage['limit']} usados, {usage['remaining']} restantes)")
                success = True
            except Exception as exc:
                msg = str(exc)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    quota.mark_exhausted(model_id)
                    print(f"  Limite atingido (429) em {model_id}. Tentando próximo modelo disponível...")
                    continue
                print(f"Erro na chamada TTS ({model_id}): {msg}", file=sys.stderr)
                sys.exit(1)

    final_wav = concat_wav_bytes(wav_parts)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(final_wav)
    # Save first chunk as a unique local sample inside the skill so the style can be auditioned and replicated later.
    saved = archive.save_sample(
        wav_parts[0],
        label=args.out.stem,
        voice_id=args.voice,
        voice_type="narration_sample",
        model=args.model,
        language_code=args.lang,
        style=args.style.strip(),
        sample_text=chunks[0][:400],
        notes=f"Amostra salva automaticamente ao gerar {args.out.name}",
    )
    print(f"\nNarração concluída: {args.out} ({len(final_wav) / 1024:.1f} KB)")
    print(f"Amostra única salva: file://{(archive.SKILL_DIR / saved['sample_file']).resolve()}")
    print(f"Pasta de amostras:   file://{archive.SAMPLES_DIR.resolve()}")
    print(quota.format_status(include_legacy=args.include_legacy))


if __name__ == "__main__":
    main()
