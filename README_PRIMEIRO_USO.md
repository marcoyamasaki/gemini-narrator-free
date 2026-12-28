# Relatório de Primeiro Uso — Skill `gemini-narrator`

Este guia explica como instalar, testar e usar pela primeira vez o pacote portátil **`gemini-narrator-skill.zip`** (`26.01 MB`, `78 arquivos`), mantendo compatibilidade com **Claude Code** e **Antigravity**.

> [!NOTE]
> Os arquivos locais de estado (`setup_state.json` e `quota_state.json`) foram **intencionalmente excluídos** do `.zip` para que o checklist de primeira execução dispare corretamente no novo ambiente. Todas as **30 vozes em `pt-BR` (`001_` a `030_`)**, as **6 amostras oficiais em inglês (`.m4a`)**, o **registro de parâmetros de replicação** e a **galeria HTML offline** estão incluídos.

---

## Conteúdo do pacote (`gemini-narrator-skill.zip`)

| Item | Quantidade | Finalidade |
| :--- | :--- | :--- |
| `gemini-narrator/SKILL.md` | 1 | Instruções e fluxo interativo compatível com Claude Code e Antigravity |
| `gemini-narrator/scripts/*.py` | 6 | `setup_check.py`, `quota.py`, `voices.py`, `archive.py`, `preview_gallery.py`, `narrate.py` |
| `gemini-narrator/references/*.json` | 4 | Catálogo das 30 vozes, 2 perfis prontos do canal, registro de replicação e vozes customizadas |
| `gemini-narrator/assets/samples/*.wav` | 30 | Amostras únicas (`001_` a `030_`, com `male`/`female`) salvas em ordem cronológica |
| `gemini-narrator/assets/previews/*.wav` | 30 | Cópias para reprodução rápida na galeria HTML |
| `gemini-narrator/assets/official_samples/*.m4a` | 6 | Amostras oficiais do Google AI Studio em inglês (offline, 0 cota) |
| `gemini-narrator/assets/preview_gallery.html` | 1 | Galeria local com player, busca e barra horizontal de cota |

---

## Opção A — Primeiro uso no Claude Code

### 1. Extrair a skill na pasta do Claude Code
**Global (todos os projetos):**
```bash
mkdir -p ~/.claude/skills
unzip -o gemini-narrator-skill.zip -d ~/.claude/skills/
chmod +x ~/.claude/skills/gemini-narrator/scripts/*.py
```

**Ou apenas em um projeto específico:**
```bash
mkdir -p .claude/skills
unzip -o gemini-narrator-skill.zip -d .claude/skills/
chmod +x .claude/skills/gemini-narrator/scripts/*.py
```

### 2. Pré-requisitos (Python e SDK)
```bash
pip install "google-genai>=2.25.0"
```

### 3. Configurar chave e permissões (`~/.claude/settings.json` ou `.claude/settings.json`)
Defina `GEMINI_API_KEY` no shell ou no `settings.json` do Claude Code:
```json
{
  "env": {
    "GEMINI_API_KEY": "SUA_CHAVE_DO_AI_STUDIO"
  },
  "permissions": {
    "allow": [
      "Bash(python3 *gemini-narrator/scripts/*)"
    ]
  }
}
```

### 4. Validar a primeira execução
```bash
python3 ~/.claude/skills/gemini-narrator/scripts/setup_check.py --host claude
```
Se todos os itens aparecerem como `OK`, finalize a inicialização:
```bash
python3 ~/.claude/skills/gemini-narrator/scripts/setup_check.py --host claude --mark-done
```

### 5. Testar o carregamento em uma conversa nova no Claude Code
Inicie uma sessão nova do Claude Code e envie:
> *Use a skill gemini-narrator para mostrar minha cota disponível e listar as vozes salvas para narração em pt-BR.*

Comportamento esperado:
1. O agente lê `SKILL.md` **sem carregar os arquivos de áudio** no contexto.
2. Verifica o ambiente (`setup_check.py --host claude`) e mostra apenas configurações do Claude Code se faltar algo.
3. Exibe a **barra horizontal de cota** (`quota.py status`) e o horário de reset em **BRT** (`00:00 PT`).
4. Mostra os 2 perfis prontos (`professora_infantil` e `documentario_firme`), o link da pasta `assets/samples/` e o caminho de `assets/preview_gallery.html`.

---

## Opção B — Primeiro uso no Antigravity

### 1. Extrair a skill na pasta do Antigravity
**Global (todos os projetos):**
```bash
mkdir -p ~/.gemini/config/skills
unzip -o gemini-narrator-skill.zip -d ~/.gemini/config/skills/
chmod +x ~/.gemini/config/skills/gemini-narrator/scripts/*.py
```

**Ou apenas em um projeto específico:**
```bash
mkdir -p .agents/skills
unzip -o gemini-narrator-skill.zip -d .agents/skills/
chmod +x .agents/skills/gemini-narrator/scripts/*.py
```

### 2. Pré-requisitos e chave
```bash
pip install "google-genai>=2.25.0"
```
Configure `GEMINI_API_KEY` no painel seguro de credenciais do Antigravity (ou como variável de ambiente).

### 3. Validar a primeira execução
```bash
python3 ~/.gemini/config/skills/gemini-narrator/scripts/setup_check.py --host antigravity
```
Com tudo `OK`:
```bash
python3 ~/.gemini/config/skills/gemini-narrator/scripts/setup_check.py --host antigravity --mark-done
```

---

## Fluxo diário de narração (comum aos dois)

```mermaid
flowchart LR
  A["1. Checar cota (quota.py)"] --> B["2. Escolher idioma, perfil e voz"]
  B --> C["3. Ouvir prévias locais (0 cota)"]
  C --> D["4. Estimar blocos (--dry-run)"]
  D --> E["5. Gerar WAV (narrate.py)"]
  E --> F["6. Salvar amostra única (031_...)"]
```

### Comandos principais (rodar dentro da pasta `gemini-narrator/`)
| Ação | Comando | Consome cota? |
| :--- | :--- | :--- |
| Verificar ambiente | `python3 scripts/setup_check.py --host claude` *(ou `antigravity`)* | Não |
| Ver cota + barra horizontal | `python3 scripts/quota.py status` | Não |
| Ver perfis do canal | `python3 scripts/voices.py profiles` | Não |
| Listar amostras salvas (`001_`–`030_`) | `python3 scripts/voices.py saved` | Não |
| Atualizar galeria HTML | `python3 scripts/preview_gallery.py build` | Não |
| Estimar requisições do roteiro | `python3 scripts/narrate.py --file roteiro.txt --voice Erinome --lang pt-BR --out out.wav --dry-run` | Não |
| Gerar narração | `python3 scripts/narrate.py --file roteiro.txt --voice Erinome --lang pt-BR --style "calma e didática" --out out.wav` | Sim (1 req/bloco até 5.500 chars) |
| Criar voz personalizada (*Voice Design*) | `python3 scripts/voices.py create --name "Minha Voz" --lang pt-BR --gender female --description "..."` | Sim (cria `voice_...` + salva amostra) |

---

## Limites gratuitos configurados (Google AI Studio)

| Modelo | RPM | TPM | RPD | Observação |
| :--- | :--- | :--- | :--- | :--- |
| `gemini-3.8-flash-tts` | 3 | 10K | 10 | Recomendado (130+ idiomas) |
| `gemini-3.8-flash-lite-tts` | 3 | 10K | 10 | Recomendado (101+ idiomas) |
| `gemini-3.1-flash-tts-preview` | 3 | 10K | 10 | Legado (desliga em 30/01/2027) |
| `gemini-2.5-flash-preview-tts` | 3 | 10K | 10 | Legado (desliga em 30/01/2027) |

- **Reset diário:** `00:00 America/Los_Angeles (PT)` → **`05:00 BRT`** (horário padrão) ou **`04:00 BRT`** (horário de verão dos EUA).
- **Segurança de RPM:** o `narrate.py` aguarda automaticamente **21 segundos** entre blocos para não estourar o limite de `3 RPM`.
- **Proteção contra regeração:** todas as amostras novas recebem ID incremental (`031_`, `032_`, ...) com `male`/`female` no nome e metadados completos em `references/voice_samples_registry.json`.

> [!TIP]
> Se no dia do teste você já tiver gastado parte da cota no computador anterior, rode `python3 scripts/quota.py record <modelo> --count <N>` ou consulte o saldo real em `https://aistudio.google.com/rate-limit`.
