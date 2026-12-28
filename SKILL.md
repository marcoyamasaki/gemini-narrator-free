---
name: gemini-narrator
description: Generate video narrations using Gemini TTS on the Free Tier with daily quota tracking (RPD/RPM), reset countdown in BRT, interactive language/purpose/voice selection, local HTML preview gallery, persistent uniquely-named voice samples inside the skill with replication metadata, and custom Voice Design creation. Works in Antigravity and Claude Code.
---

# Gemini Narrator (Free Tier TTS)

Use this skill to generate voiceovers and narrations for channel videos using the Gemini TTS Free Tier (`gemini-3.8-flash-tts` and `gemini-3.8-flash-lite-tts`), while tracking daily request limits and keeping a **portable, uniquely-named archive of voice samples** inside the skill folder.

## IMPORTANT — Context Hygiene (Progressive Disclosure)

- **Do NOT load, read, or inline audio files** (`.wav`, `.m4a`) from `assets/samples/` or `assets/previews/` when activating this skill.
- When the user wants to inspect or listen to a saved voice, **always show the clickable `file://` link to the folder** (`assets/samples/`) and the specific file path on screen instead of loading the audio into context.
- Every generated sample is stored **inside this skill directory** (`assets/samples/`) with its descriptive replication parameters in `references/voice_samples_registry.json`, so exporting/copying the skill folder to another PC brings all generated voices along.

## Step 0: First-Run Setup & Permissions Check (Mandatory on First Use)

Before doing anything else on the first run (or whenever `assets/setup_state.json` does not exist), run:

```bash
# In Antigravity:
python3 scripts/setup_check.py --host antigravity

# In Claude Code:
python3 scripts/setup_check.py --host claude
```

**Strict host isolation rule:**
- If running inside **Antigravity**: ask for and show **ONLY** Antigravity files, paths (`.agents/skills/gemini-narrator/` or `~/.gemini/config/skills/gemini-narrator/`), credential prompt (`GEMINI_API_KEY`), and permissions. **Do NOT mention Claude Code.**
- If running inside **Claude Code**: ask for and show **ONLY** Claude Code files, paths (`.claude/skills/gemini-narrator/` or `~/.claude/skills/gemini-narrator/`), `settings.json` env/permissions (`Bash(python3 *gemini-narrator/scripts/*)`), and `GEMINI_API_KEY`. **Do NOT mention Antigravity.**

Ask the user for every missing item reported by `setup_check.py` (API key, `google-genai >= 2.25.0`, folder creation/write permissions, script execution permissions, and optional channel script file). Once all checks pass, run:
```bash
python3 scripts/setup_check.py --host <active-host> --mark-done
```

## Requirements

- Environment variable: `GEMINI_API_KEY` (from Google AI Studio)
- Python 3.10+ with `pip install "google-genai>=2.25.0"`
- Always pin `api_version="v1beta"` (already handled in all bundled scripts)

## Free Tier Limits (Configured from AI Studio)

| Model | RPM | TPM | RPD | Status |
| :--- | :--- | :--- | :--- | :--- |
| `gemini-3.8-flash-tts` | 3 | 10K | 10 | Recommended (130+ languages) |
| `gemini-3.8-flash-lite-tts` | 3 | 10K | 10 | Recommended (101+ languages) |
| `gemini-3.1-flash-tts-preview` | 3 | 10K | 10 | Legacy (shuts down 2027-01-30) |
| `gemini-2.5-flash-preview-tts` | 3 | 10K | 10 | Legacy (shuts down 2027-01-30) |

- Combined daily budget on current models: **20 requests/day** (up to **40/day** temporarily if `--include-legacy` is used before 2027-01-30).
- Quotas reset daily at **00:00 America/Los_Angeles (PT)** — **05:00 BRT** in standard time (Nov–Mar) or **04:00 BRT** in US daylight time (Mar–Nov).
- Each request fits up to **~5,500 chars safely** (hard limit: 8,192 input tokens / 16,384 output tokens ≈ 10.9 min of audio).

## Built-in Channel Voice Profiles (`references/voice_profiles.json`)

- **`professora_infantil`** — Vídeos explicativos educacionais infantis (feminina, calma, acolhedora, professora). Base: `Vindemiatrix` (alternativas: `Sulafat`, `Achernar`).
- **`documentario_firme`** — Vídeos documentários (masculina, firme, grave, serena). Base: `Orus` (alternativas: `Charon`, `Gacrux`).

To inspect profiles or generate/cache their unique samples:
```bash
python3 scripts/voices.py profiles
python3 scripts/voices.py generate-profile professora_infantil
python3 scripts/voices.py generate-profile documentario_firme
```
*(By default, `generate-profile` reuses any existing cached sample in `assets/samples/` so quota is never wasted. Pass `--mode voice-design` to create a custom `voice_...` ID instead, or `--force` to generate a new unique sample.)*

## Mandatory Interactive Workflow

Before calling any quota-consuming TTS endpoint, **always follow these steps in order**:

### Step 1: ALWAYS show quota bar chart + weekly new-model check
**Mandatory rule on EVERY use:** always run and display the full horizontal bar chart of quotas, **including legacy models until their cutoff date (`shutdown_date`: `2027-01-30`)**, plus any newly discovered free-tier TTS models:

```bash
python3 scripts/quota.py status
```
- `quota.py status` automatically runs `scripts/sync_models.py` **once every 7 days** (tracked in `assets/models_sync_state.json`) to query `client.models.list()` (`v1beta`) and append any newly released TTS models to `references/voices_catalog.json`.
- Models whose `shutdown_date` has already passed are hidden and skipped automatically.
- To force a fresh discovery check immediately:
  ```bash
  python3 scripts/sync_models.py --force
  ```
- Display the full horizontal bar chart output (`[██████████░░░░░░░░░░]`), used / limit and remaining requests per model, next reset time in BRT, and countdown (`HHh MMm`).

### Step 2: Ask the user (if not already specified)
1. **Idioma** (e.g., `pt-BR`, `pt-PT`, `en-US`, `es-ES`).
2. **Finalidade / estilo do vídeo** (e.g., `professora_infantil`, `documentario_firme`, Shorts dinâmico, tutorial).
3. **Escolha da voz**: reuse a saved unique sample, pick from the 30 prebuilt voices, or create a new custom voice via **Voice Design**.

### Step 3: List voices, saved samples, and previews (0 quota)
```bash
python3 scripts/voices.py list
python3 scripts/voices.py saved
python3 scripts/preview_gallery.py build
```
- Always print the clickable folder link to `assets/samples/` (`file://.../assets/samples`) and `assets/preview_gallery.html` so the user can check saved voices locally.
- Share the **6 official `.m4a` sample links** from Google AI Studio and the [Speech Playground](https://aistudio.google.com/generate-speech?model=gemini-3.8-flash-tts) for browsing the 2,000+ Extended Voice Library.
- **Only** run `preview_gallery.py generate --voices ...` after explicit confirmation (each uncached preview costs 1 request).

### Step 4: Create a custom voice (Voice Design — optional)
```bash
python3 scripts/voices.py create \
  --name "Professora Infantil Calma" \
  --lang pt-BR \
  --gender female \
  --profile professora_infantil \
  --description "Uma professora brasileira calma, acolhedora e didática..."
```
- Calls `POST /v1beta/voices` (`type="prompted"`, `store=True`), stores the `voice_...` ID in `references/custom_voices.json`, and saves the unique WAV preview + full descriptive parameters in `assets/samples/` and `references/voice_samples_registry.json`.
- Note: **Voice Replication** (cloning from a real voice recording) requires a Paid Tier (Tier 1+). Only **Voice Design** (text prompt) is used here.

### Step 5: Dry-run estimate before generating
```bash
python3 scripts/narrate.py --file roteiro.txt --voice Vindemiatrix --lang pt-BR --out output.wav --dry-run
```
Show the number of chunks/requests required and how many remain today.

### Step 6: Generate narration WAV (auto-archives unique sample)
```bash
python3 scripts/narrate.py \
  --file roteiro.txt \
  --voice Vindemiatrix \
  --lang pt-BR \
  --style "calma, acolhedora, paciente e didática" \
  --out output.wav
```
- Splits long scripts into safe chunks (`<= 5500` chars).
- Waits 21s between chunks to respect the **3 RPM** limit.
- Auto-rotates to `gemini-3.8-flash-lite-tts` on exhaustion or `429`.
- Saves a **uniquely-named sample** inside `assets/samples/` with all descriptive parameters recorded in `references/voice_samples_registry.json`, and prints the clickable folder link.
- Prints updated quota status and next reset countdown.
