#!/usr/bin/env python3
"""Batch multiple video narrations into single Gemini TTS requests and split by silence.

Saves daily Free Tier RPD requests by combining scripts whose total estimated
duration is under 9.0 minutes (safe ceiling under the ~10.9-minute hard output
limit of 16,384 audio tokens @ 25 tokens/s). Uses pure Python stdlib (`wave`,
`struct`, `math`) to detect `<long pause> <long pause>` silence boundaries and
export one WAV per video.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import struct
import sys
import time
import wave
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import archive  # noqa: E402
import quota  # noqa: E402

SKILL_DIR = SCRIPT_DIR.parent
BATCH_STATE_PATH = SKILL_DIR / "assets" / "batch_state.json"

HARD_LIMIT_MINUTES = 10.9  # 16,384 audio tokens / 25 tokens/s = 655.36s (~10.9 min)
DEFAULT_SAFE_MAX_MINUTES = 9.0
DEFAULT_SAFE_MAX_CHARS = 7800  # well under 8,192 input tokens
SEPARATOR_TAG = "\n\n<long pause> <long pause>\n\n"
WORDS_PER_SECOND = 2.42  # ~145 wpm typical pt-BR narration
CHARS_PER_SECOND = 15.0  # conservative fallback for long words


def load_batch_state() -> dict[str, Any]:
    if not BATCH_STATE_PATH.exists():
        return {"tested_ok": False, "first_test_completed": False}
    try:
        return json.loads(BATCH_STATE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"tested_ok": False, "first_test_completed": False}


def save_batch_state(state: dict[str, Any]) -> None:
    BATCH_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    BATCH_STATE_PATH.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def estimate_duration_seconds(text: str) -> float:
    clean = text.strip()
    if not clean:
        return 0.0
    words = len(clean.split())
    by_words = words / WORDS_PER_SECOND
    by_chars = len(clean) / CHARS_PER_SECOND
    return max(by_words, by_chars)


def format_mmss(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    m, rem = divmod(s, 60)
    return f"{m:02d}:{rem:02d}"


def load_scripts(files: list[Path], dir_path: Path | None) -> list[dict[str, Any]]:
    paths: list[Path] = []
    if dir_path:
        if not dir_path.is_dir():
            print(f"Erro: pasta não encontrada: {dir_path}", file=sys.stderr)
            sys.exit(1)
        paths.extend(sorted(p for p in dir_path.iterdir() if p.is_file() and p.suffix.lower() in {".txt", ".md"}))
    for f in files:
        if not f.is_file():
            print(f"Erro: arquivo não encontrado: {f}", file=sys.stderr)
            sys.exit(1)
        paths.append(f)

    items: list[dict[str, Any]] = []
    for p in paths:
        txt = p.read_text(encoding="utf-8").strip()
        if not txt:
            continue
        dur = estimate_duration_seconds(txt)
        items.append({
            "path": str(p),
            "name": p.stem,
            "text": txt,
            "chars": len(txt),
            "words": len(txt.split()),
            "est_seconds": round(dur, 1),
        })
    return items


def pack_batches(
    items: list[dict[str, Any]],
    max_minutes: float = DEFAULT_SAFE_MAX_MINUTES,
    max_chars: int = DEFAULT_SAFE_MAX_CHARS,
) -> list[list[dict[str, Any]]]:
    """Group narrations sequentially so each request stays under max_minutes and max_chars."""
    safe_minutes = min(max_minutes, DEFAULT_SAFE_MAX_MINUTES)
    max_seconds = safe_minutes * 60.0
    sep_overhead_sec = 2.5  # estimated pause between concatenated scripts
    sep_chars = len(SEPARATOR_TAG)

    batches: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    cur_sec = 0.0
    cur_chars = 0

    for item in items:
        extra_sec = item["est_seconds"] + (sep_overhead_sec if current else 0.0)
        extra_chars = item["chars"] + (sep_chars if current else 0)
        if current and (cur_sec + extra_sec > max_seconds or cur_chars + extra_chars > max_chars):
            batches.append(current)
            current = [item]
            cur_sec = item["est_seconds"]
            cur_chars = item["chars"]
        else:
            current.append(item)
            cur_sec += extra_sec
            cur_chars += extra_chars

    if current:
        batches.append(current)
    return batches


def print_warnings_and_plan(
    items: list[dict[str, Any]],
    batches: list[list[dict[str, Any]]],
    max_minutes: float,
) -> None:
    print("=== Limite e Aviso de Qualidade ===")
    print(f"- Limite máximo rígido da API por requisição: ~{HARD_LIMIT_MINUTES:.1f} min (16.384 tokens de saída @ 25 tokens/s).")
    print(f"- Teto seguro para juntar narrações:          < {min(max_minutes, DEFAULT_SAFE_MAX_MINUTES):.1f} min por requisição.")
    print(
        "- AVISO: quando a narração fica muito longa ou junta vários vídeos na mesma chamada, "
        "pode haver perda de qualidade, variação de ritmo/tom ou instabilidades. "
        "Cabe a você decidir usar a concatenação e conferir os áudios separados."
    )
    print("")
    print(f"=== Plano de Concatenação ({len(items)} vídeo(s) -> {len(batches)} requisição(ões)) ===")
    saved = max(0, len(items) - len(batches))
    print(f"Economia estimada de cota: {saved} requisição(ões) diária(s).")
    for b_idx, batch in enumerate(batches, start=1):
        tot_sec = sum(x["est_seconds"] for x in batch) + max(0, len(batch) - 1) * 2.5
        tot_chars = sum(x["chars"] for x in batch)
        names = ", ".join(f"{x['name']} (~{format_mmss(x['est_seconds'])})" for x in batch)
        print(f"  Lote {b_idx}: {len(batch)} narração(ões) | ~{format_mmss(tot_sec)} | {tot_chars} chars -> {names}")
    print("")


def _compute_rms_windows(frames: bytes, sample_width: int, channels: int, sample_rate: int, win_ms: int = 40) -> tuple[list[float], int]:
    """Compute RMS energy for consecutive windows of win_ms milliseconds."""
    if sample_width != 2:
        raise ValueError(f"Apenas WAV PCM 16-bit é suportado para separação automática (recebido {sample_width*8}-bit).")
    win_samples = max(1, int(sample_rate * win_ms / 1000))
    frame_bytes = sample_width * channels
    total_frames = len(frames) // frame_bytes
    rms_list: list[float] = []

    for start in range(0, total_frames, win_samples):
        end = min(total_frames, start + win_samples)
        count = end - start
        if count <= 0:
            break
        chunk = frames[start * frame_bytes : end * frame_bytes]
        samples = struct.unpack(f"<{count * channels}h", chunk)
        if channels > 1:
            mono = samples[::channels]
        else:
            mono = samples
        mean_sq = sum(s * s for s in mono) / max(1, len(mono))
        rms_list.append(math.sqrt(mean_sq))

    return rms_list, win_samples


def split_wav_by_silence(
    wav_path: Path,
    weights: list[int],
    out_names: list[str],
    out_dir: Path,
    win_ms: int = 40,
    pad_ms: int = 120,
) -> list[dict[str, Any]]:
    """Split a combined WAV into len(weights) files using silence valleys near proportional targets."""
    n = len(weights)
    out_dir.mkdir(parents=True, exist_ok=True)

    with wave.open(str(wav_path), "rb") as wf:
        params = wf.getparams()
        frames = wf.readframes(wf.getnframes())

    if n == 1:
        dest = out_dir / f"{out_names[0]}.wav"
        dest.write_bytes(wav_path.read_bytes())
        dur = params.nframes / max(1, params.framerate)
        return [{"name": out_names[0], "file": str(dest), "start_sec": 0.0, "end_sec": round(dur, 2), "duration_sec": round(dur, 2)}]

    rms, win_samples = _compute_rms_windows(frames, params.sampwidth, params.nchannels, params.framerate, win_ms=win_ms)
    total_windows = len(rms)
    total_frames = params.nframes
    total_sec = total_frames / max(1, params.framerate)

    # Adaptive silence threshold relative to overall audio energy (robust across voices/volumes).
    sorted_rms = sorted(rms)
    noise_floor = sorted_rms[max(0, int(len(sorted_rms) * 0.08))]
    speech_level = sorted_rms[min(len(sorted_rms) - 1, int(len(sorted_rms) * 0.75))]
    silence_thresh = max(noise_floor * 2.5, speech_level * 0.08, 120.0)

    # Identify contiguous silence runs: (start_win, end_win, length_win, midpoint_win)
    runs: list[tuple[int, int, int, int]] = []
    run_start: int | None = None
    for i, val in enumerate(rms):
        if val <= silence_thresh:
            if run_start is None:
                run_start = i
        else:
            if run_start is not None:
                length = i - run_start
                if length >= 4:  # >= 160ms
                    runs.append((run_start, i, length, (run_start + i) // 2))
                run_start = None
    if run_start is not None:
        length = total_windows - run_start
        if length >= 4:
            runs.append((run_start, total_windows, length, (run_start + total_windows) // 2))

    # Proportional expected boundaries based on character length.
    total_weight = max(1, sum(weights))
    min_gap_win = max(1, int(1000 / win_ms))  # >= 1s per video
    search_radius_win = max(min_gap_win * 2, int(total_windows * 0.22))

    split_windows: list[int] = []
    cum = 0
    last_win = 0
    for idx in range(n - 1):
        cum += weights[idx]
        target = int(round((cum / total_weight) * total_windows))
        lo = max(last_win + min_gap_win, target - search_radius_win)
        hi = min(total_windows - min_gap_win * (n - 1 - idx), target + search_radius_win)
        if hi <= lo:
            lo = max(last_win + 1, min(total_windows - 1, target))
            hi = min(total_windows - 1, lo + 1)

        candidates = [r for r in runs if lo <= r[3] <= hi]
        if candidates:
            # Prefer longest silence run, slightly penalized by distance to proportional target.
            best = max(
                candidates,
                key=lambda r: r[2] - (abs(r[3] - target) / max(1, search_radius_win)) * 4.0,
            )
            chosen = best[3]
        else:
            # Fallback: lowest-energy window in [lo, hi].
            chosen = min(range(lo, hi + 1), key=lambda i: rms[min(i, total_windows - 1)])

        split_windows.append(chosen)
        last_win = chosen

    boundaries_win = [0] + split_windows + [total_windows]
    frame_bytes = params.sampwidth * params.nchannels
    pad_frames = int(params.framerate * pad_ms / 1000)

    results: list[dict[str, Any]] = []
    for i in range(n):
        f_start = boundaries_win[i] * win_samples
        f_end = total_frames if i == n - 1 else min(total_frames, boundaries_win[i + 1] * win_samples)

        # Lightly keep natural padding without clipping speech.
        if i > 0:
            f_start = max(0, f_start - pad_frames // 2)
        if i < n - 1:
            f_end = min(total_frames, f_end + pad_frames // 2)

        seg_frames = frames[f_start * frame_bytes : f_end * frame_bytes]
        dest = out_dir / f"{out_names[i]}.wav"
        with wave.open(str(dest), "wb") as out_wf:
            out_wf.setparams(params)
            out_wf.writeframes(seg_frames)

        start_s = f_start / max(1, params.framerate)
        end_s = f_end / max(1, params.framerate)
        results.append({
            "name": out_names[i],
            "file": str(dest),
            "start_sec": round(start_s, 2),
            "end_sec": round(end_s, 2),
            "duration_sec": round(end_s - start_s, 2),
        })

    return results


def cmd_plan(args: argparse.Namespace) -> None:
    print(quota.format_status())
    print("")
    items = load_scripts(args.files or [], args.dir)
    if not items:
        print("Erro: nenhum roteiro encontrado.", file=sys.stderr)
        sys.exit(1)
    batches = pack_batches(items, max_minutes=args.max_minutes)
    print_warnings_and_plan(items, batches, args.max_minutes)

    bstate = load_batch_state()
    if not bstate.get("tested_ok", False):
        print(
            "PRIMEIRA VEZ usando concatenação em lote: ao executar `run`, será feito um TESTE "
            "apenas com o Lote 1. Confira os áudios separados e depois rode `batch_narrate.py confirm-ok` "
            "para liberar novas concatenações completas."
        )


def cmd_run(args: argparse.Namespace) -> None:
    print(quota.format_status())
    print("")
    items = load_scripts(args.files or [], args.dir)
    if not items:
        print("Erro: nenhum roteiro encontrado.", file=sys.stderr)
        sys.exit(1)
    batches = pack_batches(items, max_minutes=args.max_minutes)
    print_warnings_and_plan(items, batches, args.max_minutes)

    bstate = load_batch_state()
    first_time_gate = (not bstate.get("tested_ok", False)) and (not args.confirm_batch_ok)
    if args.confirm_batch_ok:
        bstate["tested_ok"] = True
        save_batch_state(bstate)
        first_time_gate = False

    if first_time_gate:
        print(
            "PRIMEIRA VEZ usando concatenação em lote: vou executar um TESTE apenas com o Lote 1 "
            "para você verificar se a qualidade e a separação dos áudios ficaram boas antes de fazer "
            "novas concatenações."
        )
        batches_to_run = batches[:1]
    else:
        batches_to_run = batches

    if args.dry_run:
        print(f"[dry-run] Lotes que seriam enviados agora: {len(batches_to_run)} de {len(batches)}.")
        return

    if not os.environ.get("GEMINI_API_KEY"):
        print("Erro: variável GEMINI_API_KEY não definida.", file=sys.stderr)
        sys.exit(1)
    try:
        from google import genai
    except ImportError:
        print("Erro: instale o SDK com: pip install 'google-genai>=2.25.0'", file=sys.stderr)
        sys.exit(1)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    client = genai.Client(http_options={"api_version": "v1beta"})
    manifest_batches: list[dict[str, Any]] = []

    for b_idx, batch in enumerate(batches_to_run, start=1):
        if b_idx > 1:
            print("Aguardando 21s para respeitar o limite de 3 RPM...")
            time.sleep(21)

        combined_text = SEPARATOR_TAG.join(item["text"] for item in batch)
        content_item: dict[str, Any] = {"type": "text", "text": combined_text}
        if args.style.strip():
            content_item["annotations"] = [{"type": "speech_metadata", "style": args.style.strip()}]

        audio_bytes: bytes | None = None
        used_model = ""
        while audio_bytes is None:
            model_id = quota.pick_best_model(preferred=args.model, include_legacy=False)
            if not model_id:
                reset = quota.get_reset_info()
                print(
                    f"Erro: cota diária esgotada no Lote {b_idx}/{len(batches_to_run)}. "
                    f"Próximo reset: {reset['reset_br']} (faltam {reset['countdown']}).",
                    file=sys.stderr,
                )
                sys.exit(2)
            print(f"[Lote {b_idx}/{len(batches_to_run)}] Gerando {len(batch)} narração(ões) em 1 requisição ({model_id})...")
            try:
                interaction = client.interactions.create(
                    model=model_id,
                    input=[{"type": "user_input", "content": [content_item]}],
                    response_format={"type": "audio"},
                    generation_config={"speech_config": [{"voice": args.voice}]},
                )
                raw = interaction.output_audio.data
                audio_bytes = base64.b64decode(raw) if isinstance(raw, str) else raw
                used_model = model_id
                quota.record_usage(model_id, 1)
            except Exception as exc:
                msg = str(exc)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    quota.mark_exhausted(model_id)
                    print(f"  Limite atingido (429) em {model_id}. Tentando próximo modelo aprovado...")
                    continue
                print(f"Erro na geração do Lote {b_idx}: {msg}", file=sys.stderr)
                sys.exit(1)

        raw_wav_path = args.out_dir / f"_raw_lote_{b_idx:02d}.wav"
        raw_wav_path.write_bytes(audio_bytes)

        split_results = split_wav_by_silence(
            raw_wav_path,
            weights=[x["chars"] for x in batch],
            out_names=[x["name"] for x in batch],
            out_dir=args.out_dir,
        )

        # Save the first video audio as a unique sample inside the skill.
        if split_results:
            first_bytes = Path(split_results[0]["file"]).read_bytes()
            archive.save_sample(
                first_bytes,
                label=f"lote_{split_results[0]['name']}",
                voice_id=args.voice,
                voice_type="batch_narration_sample",
                model=used_model,
                language_code=args.lang,
                style=args.style.strip(),
                sample_text=batch[0]["text"][:400],
                notes=f"Amostra gerada em lote ({len(batch)} vídeos em 1 requisição).",
            )

        manifest_batches.append({
            "batch": b_idx,
            "model": used_model,
            "raw_wav": str(raw_wav_path),
            "outputs": split_results,
        })

        print(f"  Separado em {len(split_results)} arquivo(s):")
        for r in split_results:
            print(f"    - {r['file']} ({format_mmss(r['duration_sec'])} | corte {format_mmss(r['start_sec'])}–{format_mmss(r['end_sec'])})")

    manifest_path = args.out_dir / "batch_manifest.json"
    manifest_path.write_text(json.dumps(manifest_batches, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nManifesto salvo em: {manifest_path}")

    if first_time_gate:
        bstate["first_test_completed"] = True
        save_batch_state(bstate)
        print(
            "\nTESTE CONCLUÍDO! Verifique os áudios separados acima. "
            "Se a qualidade e os cortes estiverem corretos, confirme com:\n"
            "  python3 scripts/batch_narrate.py confirm-ok"
        )

    print("")
    print(quota.format_status())


def cmd_split(args: argparse.Namespace) -> None:
    items = load_scripts(args.files or [], args.dir)
    if not items:
        print("Erro: nenhum roteiro fornecido para calcular os cortes.", file=sys.stderr)
        sys.exit(1)
    results = split_wav_by_silence(
        args.wav,
        weights=[x["chars"] for x in items],
        out_names=[x["name"] for x in items],
        out_dir=args.out_dir,
    )
    print(f"Áudio separado em {len(results)} arquivo(s):")
    for r in results:
        print(f"  - {r['file']} ({format_mmss(r['duration_sec'])} | corte {format_mmss(r['start_sec'])}–{format_mmss(r['end_sec'])})")


def cmd_confirm_ok(_args: argparse.Namespace) -> None:
    bstate = load_batch_state()
    bstate["tested_ok"] = True
    bstate["first_test_completed"] = True
    save_batch_state(bstate)
    print("Teste de concatenação confirmado! Novas execuções em lote estão liberadas.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Concatenar 2+ narrações em 1 requisição Gemini TTS e separar por silêncio")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="Calcula lotes, duração estimada e avisos (0 cota)")
    p_plan.add_argument("--files", nargs="*", type=Path, help="Arquivos .txt/.md dos roteiros")
    p_plan.add_argument("--dir", type=Path, help="Pasta com roteiros (.txt/.md)")
    p_plan.add_argument("--max-minutes", type=float, default=DEFAULT_SAFE_MAX_MINUTES)

    p_run = sub.add_parser("run", help="Gera lote(s) e separa em 1 WAV por vídeo")
    p_run.add_argument("--files", nargs="*", type=Path, help="Arquivos .txt/.md dos roteiros")
    p_run.add_argument("--dir", type=Path, help="Pasta com roteiros (.txt/.md)")
    p_run.add_argument("--voice", required=True, help="Voz (ex.: Vindemiatrix, Orus, voice_...)")
    p_run.add_argument("--style", default="", help="Direção de estilo")
    p_run.add_argument("--lang", default="pt-BR")
    p_run.add_argument("--model", default="gemini-3.8-flash-tts")
    p_run.add_argument("--max-minutes", type=float, default=DEFAULT_SAFE_MAX_MINUTES)
    p_run.add_argument("--out-dir", type=Path, default=Path("./batch_out"))
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--confirm-batch-ok", action="store_true", help="Confirma que o teste inicial ficou OK")

    p_split = sub.add_parser("split", help="Re-separa um WAV concatenado existente (0 cota)")
    p_split.add_argument("--wav", type=Path, required=True)
    p_split.add_argument("--files", nargs="*", type=Path)
    p_split.add_argument("--dir", type=Path)
    p_split.add_argument("--out-dir", type=Path, default=Path("./batch_out"))

    sub.add_parser("confirm-ok", help="Libera lotes completos após verificar o primeiro teste")

    args = parser.parse_args()
    if args.command == "plan":
        cmd_plan(args)
    elif args.command == "run":
        cmd_run(args)
    elif args.command == "split":
        cmd_split(args)
    elif args.command == "confirm-ok":
        cmd_confirm_ok(args)


if __name__ == "__main__":
    main()
