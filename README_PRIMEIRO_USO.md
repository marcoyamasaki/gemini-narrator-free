# Relatório de Primeiro Uso — Skill `gemini-narrator`

Este guia explica como instalar, testar e usar pela primeira vez o pacote portátil **`gemini-narrator-skill.zip`** (`26.01 MB`, `78 arquivos`), mantendo compatibilidade com **Claude Code** e **Antigravity**.

> [!NOTE]
> Os arquivos locais de estado (`setup_state.json` e `quota_state.json`) foram **intencionalmente excluídos** do `.zip` para que o checklist de primeira execução dispare corretamente no novo ambiente. Todas as **30 vozes em `pt-BR` (`001_` a `030_`)**, as **6 amostras oficiais em inglês (`.m4a`)**, o **registro de parâmetros de replicação** e a **galeria HTML offline** estão incluídos.

---

## Conteúdo do pacote (`gemini-narrator-skill.zip`)

| Item | Quantidade | Finalidade |
| :--- | :--- | :--- |
| `gemini-narrator/SKILL.md` | 1 | Instruções e fluxo interativo compatível com Claude Code e Antigravity |
| `gemini-narrator/scripts/*.py` | 8 | `setup_check.py`, `quota.py`, `sync_models.py`, `voices.py`, `archive.py`, `preview_gallery.py`, `narrate.py`, `batch_narrate.py` |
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
| Planejar lote de vídeos (`< 9 min`/req) | `python3 scripts/batch_narrate.py plan --files video1.txt video2.txt video3.txt` | Não |
| Gerar lote e separar em 1 WAV/vídeo | `python3 scripts/batch_narrate.py run --files video1.txt video2.txt --voice Vindemiatrix --lang pt-BR --out-dir ./saida_lote` | Sim (1 req/lote) |
| Checar novos modelos TTS (semanal) | `python3 scripts/sync_models.py --force` | Não |

---

## Agrupar 2 ou mais narrações em 1 requisição (`batch_narrate.py`)

Para economizar requisições diárias no plano gratuito, a skill permite **concatenar 2 ou mais roteiros na mesma chamada da API** e depois **separar automaticamente o áudio retornado** em 1 arquivo `.wav` para cada vídeo.

### Como funciona (passo a passo)

```mermaid
flowchart LR
  A["1. Roteiros (.txt/.md)"] --> B["2. Calcula duração estimada"]
  B --> C["3. Agrupa lotes < 9 min"]
  C --> D["4. Junta com <long pause>"]
  D --> E["5. 1 chamada Gemini TTS"]
  E --> F["6. Detecta silêncios (RMS)"]
  F --> G["7. Separa 1 .wav por vídeo"]
```

1. **Estimativa de duração:** para cada roteiro enviado, o script estima o tempo de fala usando `max(palavras ÷ 2,42, caracteres ÷ 15,0)` (~145 palavras/min em `pt-BR`).
2. **Agrupamento inteligente (`< 9,0 min`):** junta roteiros em sequência dentro do mesmo lote até atingir **9 minutos** ou **7.800 caracteres** (margem segura abaixo do limite rígido de **~10,9 min / 16.384 tokens** de áudio e **8.192 tokens** de entrada). Se um roteiro não couber, ele abre o próximo lote automaticamente.
3. **Aviso de qualidade:** antes de gastar cota, exibe o plano de lotes, quantas requisições serão economizadas e alerta que narrações longas/agrupadas podem perder qualidade, variar ritmo/tom ou apresentar instabilidades.
4. **Teste obrigatório na 1ª vez:** se `assets/batch_state.json` ainda não estiver confirmado, a skill envia **somente o Lote 1** e para ali para você ouvir os cortes antes de liberar lotes completos com `confirm-ok`.
5. **Concatenação com marcadores de silêncio:** entre cada roteiro do lote, o script insere `\n\n<long pause> <long pause>\n\n` (tags em inglês recomendadas pela documentação do Gemini TTS mesmo para textos em `pt-BR`) e envia tudo em **1 única requisição**.
6. **Separação automática por silêncio (Python puro):** analisa o `.wav` retornado em janelas de `40 ms` calculando a energia RMS, identifica os **vales de silêncio mais longos** próximos aos pontos proporcionais do tamanho de cada roteiro e fatia exatamente no meio da pausa (com ~`120 ms` de margem para não cortar sílabas).
7. **Saída organizada:** salva 1 `.wav` para cada vídeo, preserva o áudio bruto `_raw_lote_XX.wav` (para re-separar sem gastar cota se precisar), grava `batch_manifest.json` com os timestamps de cada corte e arquiva uma amostra única em `assets/samples/`.

```bash
# 1. Calcular agrupamento, duração estimada, economia de cota e avisos (0 cota)
python3 scripts/batch_narrate.py plan --files video1.txt video2.txt video3.txt

# 2. Gerar e separar automaticamente (na 1ª vez executa apenas o Lote 1 como teste)
python3 scripts/batch_narrate.py run \
  --files video1.txt video2.txt video3.txt \
  --voice Vindemiatrix \
  --lang pt-BR \
  --style "calma, acolhedora e didática" \
  --out-dir ./saida_lote

# 3. Liberar concatenações completas após conferir o primeiro teste
python3 scripts/batch_narrate.py confirm-ok

# 4. Re-separar um WAV concatenado existente sem gastar cota
python3 scripts/batch_narrate.py split \
  --wav ./saida_lote/_raw_lote_01.wav \
  --files video1.txt video2.txt \
  --out-dir ./saida_lote
```

---

## Limites gratuitos configurados (Google AI Studio)

| Modelo | RPM | TPM | RPD | Observação |
| :--- | :--- | :--- | :--- | :--- |
| `gemini-3.8-flash-tts` | 3 | 10K | 10 | Recomendado (130+ idiomas) |
| `gemini-3.8-flash-lite-tts` | 3 | 10K | 10 | Recomendado (101+ idiomas) |

- **Modelos legados desativados:** `gemini-3.1-flash-tts-preview`, `gemini-2.5-flash-preview-tts` e `gemini-2.5-pro-preview-tts` foram removidos do gráfico e da rotação automática.
- **Descoberta semanal de novos modelos:** `scripts/sync_models.py` consulta a API **1 vez por semana**; se surgir um novo modelo TTS gratuito, ele aparece como `NOVO (aguardando teste)` e a skill pergunta se você quer fazer um teste de narração antes de começar a usar.
- **Reset diário:** `00:00 America/Los_Angeles (PT)` → **`05:00 BRT`** (horário padrão) ou **`04:00 BRT`** (horário de verão dos EUA).
- **Segurança de RPM:** `narrate.py` e `batch_narrate.py` aguardam automaticamente **21 segundos** entre blocos/lotes para não estourar o limite de `3 RPM`.
- **Proteção contra regeração:** todas as amostras novas recebem ID incremental (`031_`, `032_`, ...) com `male`/`female` no nome e metadados completos em `references/voice_samples_registry.json`.

> [!TIP]
> Se no dia do teste você já tiver gastado parte da cota no computador anterior, rode `python3 scripts/quota.py record <modelo> --count <N>` ou consulte o saldo real em `https://aistudio.google.com/rate-limit`.

---

## Regras obrigatórias da skill

Estas regras ficam embutidas no `SKILL.md` e nos scripts para garantir segurança, economia de cota e consistência em todo uso:

1. **Gráfico em barras da cota em todo uso:** antes de gerar qualquer áudio, a skill sempre exibe `quota.py status` com a barra horizontal (`[██████████░░░░░░░░░░]`), requisições restantes e contagem regressiva para o reset (`00:00 PT` → `05:00`/`04:00 BRT`).
2. **Modelos legados proibidos e ocultos:** `gemini-3.1-flash-tts-preview`, `gemini-2.5-flash-preview-tts` e `gemini-2.5-pro-preview-tts` **nunca** são usados nem exibidos no gráfico.
3. **Descoberta semanal de novos modelos (1x a cada 7 dias):** `sync_models.py` consulta a API automaticamente uma vez por semana. Se surgir um novo modelo TTS, ele entra como `NOVO (aguardando teste)` e a skill **pergunta se você quer fazer um teste de narração antes de começar a usar**.
4. **Higiene de contexto (não carrega áudios):** os arquivos `.wav` e `.m4a` de `assets/samples/` e `assets/official_samples/` nunca são lidos no contexto ao ativar a skill — ela exibe apenas os links da pasta e da galeria `preview_gallery.html`.
5. **Isolamento estrito de ambiente:** no **Claude Code** pede e exibe somente caminhos, `settings.json` e permissões do Claude Code; no **Antigravity** pede e exibe somente caminhos, credenciais e permissões do Antigravity.
6. **Amostras únicas, ordenadas e portáteis:** toda voz/narração gerada é salva dentro da skill (`assets/samples/`) com **ID incremental** (`001_`, `002_`, ..., `031_`), **`male`/`female`** no nome e parâmetros completos em `references/voice_samples_registry.json`.
7. **Proteção de cota e `RPM`:** sempre faz estimativa (`--dry-run` / `plan`) antes de chamar a API, respeita **21 segundos** de intervalo entre requisições (`3 RPM`) e alterna automaticamente entre `gemini-3.8-flash-tts` e `gemini-3.8-flash-lite-tts` se um esgotar ou retornar `429`.
8. **Agrupamento em lote seguro (`< 9 min`):** sempre informa o limite rígido (`~10,9 min`), o teto seguro (`< 9,0 min`), alerta sobre possível perda de qualidade/instabilidade e na **1ª vez** roda somente o **Lote 1 como teste** até confirmação com `confirm-ok`.

---

## O que a skill pede ao usar pela primeira vez na conversa

### Etapa 1 — Verificação inicial (apenas na 1ª execução)
Enquanto `assets/setup_state.json` não existir, a skill roda `setup_check.py` e pede **somente o que estiver faltando** no seu ambiente:

- **Chave da API:** `GEMINI_API_KEY` (gratuita do Google AI Studio).
- **Dependência Python:** `google-genai >= 2.25.0` (e Python `>= 3.10`).
- **Permissões locais:** execução dos scripts Python (`scripts/*.py`) e escrita em `assets/` e `references/`.

*(No **Claude Code**, sugere apenas `.claude/skills/`, `settings.json` e permissão `Bash(python3 *gemini-narrator/scripts/*)`. No **Antigravity**, sugere apenas `.agents/skills/` ou `~/.gemini/config/skills/` e o painel seguro de credenciais.)*

### Etapa 2 — Perguntas antes de gerar a narração
Depois de mostrar o gráfico de barras da cota e os links das prévias locais, a skill pergunta:

1. **Idioma:** confirmar `pt-BR` ou informar outro idioma (ex.: `en-US`, `es-ES`).
2. **Finalidade / estilo do vídeo:** ex.: `professora_infantil` (feminina, calma, educacional infantil), `documentario_firme` (masculina, firme), Shorts dinâmico ou tutorial.
3. **Qual voz usar:** escolher uma das **30 vozes salvas** (`001_`–`030_`), reutilizar um perfil pronto ou criar uma nova voz personalizada via **Voice Design** (por descrição em texto).
4. **Roteiro(s):** texto direto ou arquivo(s) `.txt`/`.md` (1 vídeo ou 2+ vídeos para agrupar na mesma requisição).
5. **Confirmação de gasto de cota:** após exibir o `--dry-run` (ou o plano de lotes `< 9 min` + aviso de qualidade), pergunta se pode gerar.
6. **Se usar lote pela 1ª vez:** pede para você ouvir os áudios separados do **Lote 1** e confirmar se ficou tudo OK (`confirm-ok`) antes de concatenar novos lotes.
7. **Se aparecer modelo TTS novo na semana:** pergunta se você deseja fazer um **teste de narração** antes de aprovar o modelo para uso.

---

## Licença

Distribuído sob a licença **MIT** — veja o arquivo [LICENSE](LICENSE).
