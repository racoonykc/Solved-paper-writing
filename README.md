# Solved-paper-writing

> **From rough notes, experiment logs, or a GitHub repo to a strict, conference-ready LaTeX PDF — with verified citations, vector figures, live PDF split-screen compilation, and Bring-Your-Own-Key (BYOK) privacy.**

[![Status: Preview](https://img.shields.io/badge/Status-Preview%20%C2%B7%20Rapidly%20Iterating-EDA51F.svg)](https://github.com/racoonykc/Solved-paper-writing)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Docker Ready](https://img.shields.io/badge/Docker-One--Click%20TeX%20Live-2496ED.svg)](Dockerfile)
[![Org: einsia.ai](https://img.shields.io/badge/Organization-einsia.ai-111827.svg)](https://einsia.ai)
[![Sample PDF 1](https://img.shields.io/badge/Sample%201-TangentJEPA%20ICML%202026%20(8p%20%C2%B7%2060%20Refs)-C83136.svg)](https://github.com/racoonykc/Solved-paper-writing/blob/main/docs/assets/sample_paper_icml2026.pdf)
[![Sample PDF 2](https://img.shields.io/badge/Sample%202-Riemann%20Hypothesis%20Proof%20(8p%20Body%20%2B%20App)-2E54A1.svg)](https://github.com/racoonykc/Solved-paper-writing/blob/main/docs/assets/sample_paper_riemann_hypothesis_8p.pdf)

> **Preview Release Notice:** This repository is currently an early **Preview** release and ships with a built-in **ICML-style conference submission template** (`templates/icml2026/`, 8-page two-column layout, page-by-page float budgets, citation ratios, and strict venue conformance checks). The repo is under **rapid, active iteration** — more conference templates, interactive PDF/LaTeX editing, and figure-system upgrades are on the way. Stay tuned!（当前为 **Preview 预览版本**，**内置了一套完整的 ICML 风格投稿模板**（8 页双栏版式、逐页图表与字数预算、引用比例及排版硬校验）。仓库正处于**高速迭代开发**阶段，更多顶会模板与重磅能力正在路上，敬请期待后续更新！）
>
> **About & Attribution:** This is an open-source project by **[einsia.ai](https://einsia.ai)**'s Auto Research Team.
>
> **Responsible Use Disclaimer:** This repository is purely a software tool for academic drafting, citation verification, and LaTeX typesetting. **Whether it is used responsibly or misused rests entirely with the user.** Please follow your target venue's LLM disclosure and research integrity policies. (本项目仅作为一个工具，善用与滥用均存乎于使用者的行为，请务必遵守各学术会议与期刊的科研诚信及 AI 披露规范。)

<p align="center">
  <img src="docs/assets/meme_hero.png" alt="I have completely solved paper writing." width="520" />
</p>

<p align="center">
  <img src="docs/assets/showcase_preview.png" alt="Sample 1: TangentJEPA ICML 2026 Two-Column Output" width="100%" />
  <br />
  <b><a href="https://github.com/racoonykc/Solved-paper-writing/blob/main/docs/assets/sample_paper_icml2026.pdf">📄 Example 1 — Preview Full Sample PDF Online (TangentJEPA · ICML 2026 · 8-Page Body + 60 Verified Citations)</a></b>
  &nbsp;·&nbsp;
  <a href="https://raw.githubusercontent.com/racoonykc/Solved-paper-writing/main/docs/assets/sample_paper_icml2026.pdf">⬇️ Direct Download (.pdf)</a>
</p>

<p align="center">
  <img src="docs/assets/showcase_riemann_preview.png" alt="Sample 2: 8-Page Analytic Proof Exposition of the Riemann Hypothesis" width="100%" />
  <br />
  <b><a href="https://github.com/racoonykc/Solved-paper-writing/blob/main/docs/assets/sample_paper_riemann_hypothesis_8p.pdf">📄 Example 2 — Preview Full Sample PDF Online (8-Page Riemann Hypothesis Proof Exposition · 7 Vector Figures + Appendices A–F)</a></b>
  &nbsp;·&nbsp;
  <a href="https://raw.githubusercontent.com/racoonykc/Solved-paper-writing/main/docs/assets/sample_paper_riemann_hypothesis_8p.pdf">⬇️ Direct Download (.pdf)</a>
</p>

---

## Why This Exists

Most LLM paper writers dump bloated prose into broken LaTeX with hallucinated BibTeX keys, overflowing equations, and mismatched page limits. **Solved-paper-writing** treats academic writing as a **budgeted, geometry-constrained engineering pipeline**:

- **Venue-Calibrated Layout (`venue.yaml`)**: Ships with an official **ICML 2026 8-page two-column** blueprint (`templates/icml2026/`) defining page-by-page float slots, section word budgets, citation ratios, visual palettes, and strict academic prose rules.
- **Community Template Importer**: Drop in any published PDF or arXiv LaTeX archive (`.zip` / `.tar.gz`) to extract a reusable `venue.yaml` + `latex/` template — with mandatory confirmation gates whenever column count or page limits change.
- **Real Citations Only (Zero Hallucinated BibTeX)**: Built-in **OpenAlex** citation verifier queries real papers, verifies authors and venues, and merges deduplicated BibTeX directly into `references.bib` (no extra API key required).
- **Parallel Fenced Authoring + Live PDF Split Pane**: Each section lives inside an isolated slot (`sections/00_abstract.tex` … `sections/06_impact.tex`). A change-triggered isolated `pdflatex -no-shell-escape` compiler updates the live PDF preview and Overleaf-ready `.zip` export automatically.
- **Preview Mode with Explicit Provenance (`PROVENANCE.md`)**: Need to validate visual pacing before final experiments finish? Toggle Preview Mode to synthesize target plots clearly watermarked `Preview target`, alongside an auto-generated `PROVENANCE.md` separating `REAL` vs. `PREVIEW_TARGET` assets.
- **Zero-Storage BYOK & Subscription Account CLI Support**: Works with **Anthropic**, **OpenAI**, **OpenRouter**, **DeepSeek**, **Gemini**, **vLLM** — **or with ZERO API key locally** using your existing **Claude Pro/Max (`claude-cli`)**, **ChatGPT Plus/Pro (`codex-cli`)**, or **Google/Gemini (`gemini-cli`)** subscription! Includes **3-tier mixed model routing** (`balanced` default / `high` / `pro`) to save ~60–70% cost while keeping architecture quality high. In the Web Studio, keys stay strictly in browser `sessionStorage` and never touch server disk.

---

## Publication-Grade Scientific Figure System

> **In top-tier conferences (ICML / NeurIPS / ICLR / CVPR), reviewers form their first impression from your figures in the first 30 seconds.** Great writing alone is not enough — **figures are half the paper**.

Instead of dumping ugly default plots or blurry raster AI images into LaTeX, our figure system treats scientific illustration as a first-class, vector-native subsystem:

- **Vector-Native Output (PDF / SVG / TikZ / Matplotlib)**: Every diagram and chart is compiled to crisp, infinitely scalable vector PDFs with venue-matched typography (`Liberation Sans` / hierarchical font tiers) and cohesive grayscale-legible color palettes.
- **Iterative Visual Refinement + Early Stopping**: Supports multi-round visual inspection with **0-error consecutive low-delta early stopping** (`pixel_diff <= 2.2%`) and clickable thumbnail revision directly inside the Web Studio.
- **Hybrid Real + Preview Provenance**: Plot verified empirical measurements directly, combine real experiment screenshots with vector axes, or enable **Preview Mode** (`PROVENANCE.md` automatically separates `REAL` vs. `PREVIEW_TARGET` assets).
- **Zero-Bloat Asset Packs + Optional BYOK Text-to-Image**: Pull 640 open-source SVG icons, 168 layout blueprints, and 361 plotting recipes via `paper-writing download-assets`, and optionally attach OpenAI `gpt-image-1` or Google Gemini Imagen for complex raster artwork.

<p align="center">
  <img src="docs/assets/fig_showcase_insightpro.jpg" alt="Conceptual Figure Showcase — InsightPro Context Compression" width="94%" />
  <br />
  <em>Conceptual double-ring synthesis diagram (from <a href="https://github.com/Einsia/InsightPro">InsightPro</a>): vector typography, balanced geometry, and instant visual hierarchy.</em>
</p>

---

## Ecosystem & Related Project: InsightPro

Looking for **what to write about** before writing the paper? Check out our sister project at **einsia.ai** — **[InsightPro](https://github.com/Einsia/InsightPro)** (*"InsightPro: Condensed Domain Knowledge as a First Step toward Autonomous Research"*):

- **What it solves**: Reading thousands of papers in a subfield (~16M raw tokens) blows past LLM context windows. **InsightPro** distills **256,227 top-venue AI papers** (2016–2026 across NeurIPS, ICML, ICLR, CVPR, ACL) spanning **856 research domains** into **53,301 source-linked insights** and **51,858 open problems** (~137× compression into ~116k tokens per domain) so agents can ingest an entire field in one pass.
- **Links**:
  - **GitHub**: [https://github.com/Einsia/InsightPro](https://github.com/Einsia/InsightPro)
  - **Hugging Face Dataset**: [https://huggingface.co/datasets/Einsia/InsightPro](https://huggingface.co/datasets/Einsia/InsightPro)
  - **Paper**: [arXiv:2611.40962](https://arxiv.org/abs/2611.40962)
  - **Portal & Demo**: [lab.einsia.ai/insightpro](https://lab.einsia.ai/insightpro/) · [insightpro-demo.einsia.ai](https://insightpro-demo.einsia.ai)

---

## Architecture

```mermaid
flowchart LR
    In["GitHub Repo / ZIP / PDF / Draft"] --> Ingest["ingest.bundle"]
    Ingest --> Pipe["pipeline.writer\n(Outline -> Parallel Sections -> Polish)"]
    Venue["templates/icml2026/venue.yaml"] --> Budget["layout.budget & gates"]
    Budget --> Pipe
    Pipe --> Cite["citations.verifier\n(OpenAlex -> BibTeX)"]
    Pipe --> Fig["figures.generator\n(Vector PDF/PNG + PROVENANCE.md)"]
    Cite --> Latex["latex.compiler\n(Sandboxed pdflatex + bibtex)"]
    Fig --> Latex
    Pipe --> Latex
    Latex --> Audit["layout.conformance\n(0 overfull / 0 undef cites)"]
    Audit --> UI["web.server Studio\n(Chat + Live PDF + Overleaf .zip)"]
```

---

## Quick Start

### Option 1: Docker One-Click (Recommended — Zero LaTeX Setup!)

Pull the pre-built image from GHCR (published automatically via GitHub Actions), or build locally:

```bash
# Fastest: pull pre-built image (includes TeX Live + fonts + poppler)
docker run -p 8816:8816 -v $(pwd)/workspace:/app/workspace \
  ghcr.io/racoonykc/solved-paper-writing:latest

# Or build locally
git clone https://github.com/racoonykc/Solved-paper-writing.git
cd Solved-paper-writing
cp .env.example .env    # See docs/CONFIGURATION.md for all optional API keys
docker compose up --build
```

Open **http://localhost:8816** in your browser, click **API & Account Settings** in the bottom-left corner, paste your API key (stored in browser tab memory only) or pick a local subscription CLI (`claude-cli` / `codex-cli` / `gemini-cli`), and start writing.

### Option 2: Local Python Installation

Requires Python 3.10+, `pdflatex` / `bibtex` (TeX Live), and `pdftoppm` (`poppler-utils`):

```bash
pip install -e ".[dev]"
pytest -v
paper-writing serve --host 127.0.0.1 --port 8816
```

---

## CLI Usage

```bash
# 1. Initialize a new ICML 2026 project from a draft, ZIP, PDF, or GitHub repo
paper-writing init my_paper --venue icml2026 --title "My Paper Title" --source examples/minimal_draft/draft.md

# 2. Run the full writing + citation verification + sandboxed compile pipeline
#    Uses 3-tier mixed routing (`balanced` default / `high` / `pro`)
paper-writing write my_paper --venue icml2026 --tier balanced --provider anthropic --api-key "$ANTHROPIC_API_KEY"
#    Or run locally with ZERO API key via your Claude / ChatGPT / Google account CLI:
#    paper-writing write my_paper --venue icml2026 --provider claude-cli   # or codex-cli / gemini-cli

# 3. Compile & check strict venue conformance (0 overfull hboxes, 0 undefined citations)
paper-writing compile workspace/projects/my_paper --venue icml2026

# 4. Verify & merge real citations via OpenAlex (no key needed)
paper-writing verify-cites --bib workspace/projects/my_paper/references.bib --query "speculative decoding transformers"

# 5. Export Overleaf-ready ZIP bundle
paper-writing export-zip workspace/projects/my_paper

# 6. Import a new community venue template from any PDF or LaTeX archive
paper-writing import-template --source path/to/neurips_paper.pdf --id neurips2026

# 7. (Optional) Download visual asset pack (640 SVG icons + 167 layouts + 120+ plotting recipes)
paper-writing download-assets
# Or from a Hugging Face Dataset mirror:
# paper-writing download-assets --repo racoonykc/paper-writing-assets
```

---

## API Keys & Optional External Assets

Only **one LLM API key** is required. Text-to-image APIs (`gpt-image-1` / Gemini Imagen), Semantic Scholar, Hugging Face visual asset packs, and Overleaf Git tokens are all **100% optional** and degrade gracefully when left blank.

See **[docs/CONFIGURATION.md](docs/CONFIGURATION.md)** for the full step-by-step setup table.

---

## Adding Community Venue Templates

We ship **ICML 2026** out of the box and welcome PRs for **NeurIPS, ICLR, CVPR, ACL, AAAI**, and custom tech reports. See [templates/README.md](templates/README.md) for the exact `venue.yaml` schema and automated importer CLI.

---

## Security & BYOK Design

- **No Server-Side Key Persistence**: Web Studio credentials live only in `sessionStorage` and are sent via `X-LLM-API-Key` headers for the active request. Session JSON files store conversation messages only.
- **Secret Redaction**: All HTTP errors and exceptions pass through automatic credential scrubbing before returning to the client.
- **Sandboxed LaTeX**: Every compilation executes `pdflatex -no-shell-escape` with `openin_any=p` and `openout_any=p`.

## Responsible Use Disclaimer

- **Tool Neutrality & Responsible Use**: This project is strictly a productivity and typesetting tool. Responsible use and misuse alike rest solely with the user. Users are responsible for verifying all scientific claims, experimental data, citations, and complying with venue policies.

## License

MIT License — see [LICENSE](LICENSE).
