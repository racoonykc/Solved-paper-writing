# API & External Asset Configuration Guide

**I-have-sloved-paper-writing** follows a strict **Bring Your Own Key (BYOK)** and **modular external asset** design:
- You only **must** configure **one LLM API key**.
- Every other API (text-to-image, Semantic Scholar, Hugging Face asset packs, Overleaf Git sync) is **100% optional** and degrades gracefully when left blank.
- In the Web Studio, keys entered in **API Settings (BYOK)** are stored strictly in browser tab `sessionStorage` and transmitted per request over HTTP headers — **never persisted to server disk**.

---

## Quick Overview of All Configuration Slots

| Slot | Required? | Env Variables | Fallback When Blank |
|---|---|---|---|
| **1. Primary LLM** | **Required** | `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL_*` | None (required for drafting & orchestration) |
| **2. Text-to-Image** | Optional | `IMAGE_GEN_PROVIDER`, `IMAGE_GEN_API_KEY`, `IMAGE_GEN_BASE_URL`, `IMAGE_GEN_MODEL` | Pure vector figures (Matplotlib / SVG / TikZ) + user screenshots |
| **3. Citation Search** | Optional | `S2_API_KEY`, `CITATIONS_LOCAL_DB` | Free online **OpenAlex + CrossRef + arXiv** (zero key needed!) |
| **4. Heavy Visual Assets (HF)** | Optional | `HF_ASSETS_REPO`, `HF_TOKEN` | Built-in Matplotlib vector plotting & standard styling |
| **5. Overleaf Git Sync** | Optional | `OVERLEAF_GIT_TOKEN` | Export Overleaf-ready `.zip` directly from Web UI or CLI |

---

## 1. Primary LLM API (Required)

Copy `.env.example` to `.env`, or enter credentials in the Web Studio UI (**API Settings (BYOK)**).

### Option A: Anthropic (Claude)
```bash
LLM_PROVIDER=anthropic
LLM_API_KEY=sk-ant-...
LLM_MODEL_PRO=claude-opus-4-6
LLM_MODEL_BALANCED=claude-sonnet-4-6
LLM_MODEL_ECO=claude-haiku-4-5
```

### Option B: OpenAI / OpenRouter / DeepSeek / Gemini (OpenAI-Compatible) / vLLM
```bash
LLM_PROVIDER=openai
LLM_API_KEY=sk-...
# Examples:
#   OpenAI:     https://api.openai.com/v1
#   OpenRouter: https://openrouter.ai/api/v1
#   DeepSeek:   https://api.deepseek.com/v1
#   Local vLLM: http://localhost:8000/v1
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL_PRO=gpt-4.1
LLM_MODEL_BALANCED=gpt-4.1-mini
LLM_MODEL_ECO=gpt-4.1-nano
```

### Option C: No API Key? Use Your Subscription Account Locally (CLI Login)
If you already have a **Claude Pro/Max**, **ChatGPT Plus/Pro**, or **Google/Gemini** account (including Gemini's free tier), you can run locally with **zero API key** via the official vendor CLIs:

```bash
# 1) Claude Pro / Max account
npm i -g @anthropic-ai/claude-code && claude login
LLM_PROVIDER=claude-cli

# 2) ChatGPT Plus / Pro account
npm i -g @openai/codex && codex login
LLM_PROVIDER=codex-cli

# 3) Google / Gemini account (free tier works!)
npm i -g @google/gemini-cli && gemini
LLM_PROVIDER=gemini-cli
```

You can also select `claude-cli`, `codex-cli`, or `gemini-cli` directly in the Web Studio's **API & Account Settings** modal.

### 3-Tier Mixed Model Routing (`balanced` Default / `high` / `pro`)

To keep architecture diagrams and narrative planning sharp while cutting API cost by ~60–70%, `paper-writing` routes stages across three presets:

| Preset | Orchestrator / Outline / Architecture Fig | Bulk Section Drafts / Data Plots | Polishing |
|---|---|---|---|
| **`balanced` (Default)** | `BALANCED` (e.g. Sonnet / `gpt-4.1-mini`) | `ECO` (e.g. Haiku / `gpt-4.1-nano`) | `BALANCED` |
| **`high` (Hybrid)** | `PRO` (e.g. Opus / `gpt-4.1`) | `BALANCED` | `BALANCED` |
| **`pro` (All-Flagship)** | `PRO` | `PRO` | `PRO` |

Switch tiers anytime via `--tier balanced|high|pro`, `LLM_TIER=...`, or the topbar selector in the Web Studio.

---

## 2. Text-to-Image API (Optional — For Complex Illustrative Panels)

By default, all data plots and geometric diagrams render purely as crisp vector PDFs/SVGs with **zero image-generation API cost**. If you want the agent to generate custom raster illustrations (e.g., robotic scenes or conceptual artwork) to embed inside composite figures, configure one of the providers below:

### OpenAI / OpenAI-Compatible (`gpt-image-1`)
```bash
IMAGE_GEN_PROVIDER=openai
IMAGE_GEN_API_KEY=sk-...
IMAGE_GEN_BASE_URL=https://api.openai.com/v1
IMAGE_GEN_MODEL=gpt-image-1
```

### Google Gemini Imagen (`imagen-3.0-generate-002`)
```bash
IMAGE_GEN_PROVIDER=gemini
IMAGE_GEN_API_KEY=AIza...
IMAGE_GEN_MODEL=imagen-3.0-generate-002
```

---

## 3. Citation Verification & Optional Local Paper Index

Out of the box, `paper-writing` verifies real papers and authors via **OpenAlex**, **CrossRef**, and **arXiv** with **no API key and zero local database required**.

To optionally boost recall or query an offline conference library:
```bash
# Optional Semantic Scholar Graph API key (free academic tier available)
S2_API_KEY=

# Optional local SQLite paper index (table: papers(title, authors, year, venue))
CITATIONS_LOCAL_DB=./workspace/citations/papers.db
```

---

## 4. Heavy Visual Asset Packs on Hugging Face Hub (Optional)

To keep this GitHub repository ultra-lightweight (`< 300 KB`), large optional visual asset packs (SVG icon packs, figure layout blueprints, code recipes, stock photos) are **not** committed to Git.

Instead, pull the official visual asset pack (`assets_pack.tar.gz`, ~40 MB) directly from GitHub Releases or a Hugging Face Dataset mirror:

```bash
# Default: downloads from GitHub Release v0.1.0 into ./workspace/assets/
paper-writing download-assets

# Or download from a Hugging Face Dataset mirror:
paper-writing download-assets \
  --repo racoonykc/paper-writing-assets \
  --filename assets_pack.tar.gz

# For private Hugging Face datasets, pass --hf-token or set HF_TOKEN in .env
```

Recommended split when publishing your own visual asset dataset on Hugging Face:
- `icons/` — Open-source MIT/CC SVG icons (Fluent Emoji, Tabler Icons, Simple Icons; ~1–2 MB)
- `layouts/` — Reusable figure layout blueprints (structure / plot / showcase; ~4 MB)
- `recipes/` — Reusable Matplotlib/SVG plotting recipes (~35 MB)
- `photos/` — Cleared royalty-free illustrative photos (optional)

---

## 5. Overleaf Git Sync (Optional)

You can always click **Export .zip** in the Web Studio (or run `paper-writing export-zip <project_dir>`) and upload directly to Overleaf.

If you prefer pushing milestones directly via Overleaf Git integration, generate a Git token in Overleaf Account Settings and pass it via `OVERLEAF_GIT_TOKEN` (never written into `.git/config`).
