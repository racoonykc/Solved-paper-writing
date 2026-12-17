# Solved-paper-writing

> **A structured LaTeX first-drafting assistant that turns research notes, experiment logs, or a codebase into an editable initial manuscript — with citation verification, vector figure drafting, live PDF compilation, and Bring-Your-Own-Key (BYOK) privacy.**

[![Status: Preview](https://img.shields.io/badge/Status-Preview%20%C2%B7%20Active%20Development-EDA51F.svg)](https://github.com/racoonykc/Solved-paper-writing)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Docker Ready](https://img.shields.io/badge/Docker-TeX%20Live%20Included-2496ED.svg)](Dockerfile)
[![Org: einsia.ai](https://img.shields.io/badge/Organization-einsia.ai-111827.svg)](https://einsia.ai)
[![Sample PDF 1](https://img.shields.io/badge/Sample%201-TangentJEPA%20ICML%20Draft%20(8p%20%C2%B7%2060%20Refs)-C83136.svg)](https://github.com/racoonykc/Solved-paper-writing/blob/main/docs/assets/sample_paper_icml2026.pdf)
[![Sample PDF 2](https://img.shields.io/badge/Sample%202-Riemann%20Hypothesis%20Draft%20(8p%20Body%20%2B%20App)-2E54A1.svg)](https://github.com/racoonykc/Solved-paper-writing/blob/main/docs/assets/sample_paper_riemann_hypothesis_8p.pdf)

> **Positioning & Human-Review Notice:** This tool is intended solely to help researchers produce a **structured first draft** and save mechanical time on LaTeX formatting, citation lookup, and initial figure layout. **It is strongly NOT recommended for direct submission.** Every scientific claim, derivation, number, citation, and figure **must undergo thorough human review and editing**. Automation can save formatting time, **but it cannot replace the intellectual effort and deep thinking required for a good paper.**（本工具仅用于辅助快速形成论文**初版**、节省排版与整理等机械时间，**强烈不建议直接用于投稿**；所有论点、推导、实验数据、引用与图表均须经过作者严谨的**人工审核与修改**。工具可以节约时间，但**并不能节约一篇好论文该有的思考量**。）
>
> **Preview Status & Built-in Template:** This repository is an early **Preview** release with a built-in **ICML-style submission template** (`templates/icml2026/`, 8-page two-column layout, section budgets, citation ratios, and basic layout checks). It is under **active, rapid iteration** — more venue templates and workflow refinements are in progress. Stay tuned.（当前为 **Preview 预览版本**，内置了一套 **ICML 风格投稿模板**；仓库仍在高速迭代完善中，敬请期待后续更新。）
>
> **About & Responsible Use:** An open-source project by **[einsia.ai](https://einsia.ai)**'s Auto Research Team. This repository is purely a drafting and typesetting tool; whether it is used responsibly or misused rests entirely with the user. Please follow your target venue's LLM disclosure and research integrity policies. (本项目仅作为一个辅助工具，善用与滥用均存乎于使用者的行为，请务必遵守各学术会议与期刊的科研诚信及 AI 披露规范。)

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

## Overview & Design Goals

Drafting a structured manuscript from raw notes often spends substantial mechanical effort on LaTeX boilerplate, page budgeting, citation lookup, and figure layout. **Solved-paper-writing** organizes these mechanical steps into a **budgeted, geometry-constrained first-draft pipeline**, leaving authors more time to focus on research design, technical correctness, and careful human revision:

- **Built-in ICML-Style Template (`venue.yaml`)**: Includes an **ICML-style 8-page two-column** template (`templates/icml2026/`) defining page-by-page float slots, section word budgets, citation ratios, visual palettes, and LaTeX conformance checks.
- **Template Importer**: Extract a reusable `venue.yaml` + `latex/` blueprint from an existing PDF or arXiv LaTeX archive (`.zip` / `.tar.gz`), with explicit confirmation prompts whenever column count or page limits change.
- **Grounded Citations (OpenAlex / CrossRef / arXiv)**: Queries real academic metadata, verifies authors and venues, and merges deduplicated BibTeX directly into `references.bib` (no extra API key required). Authors should still manually verify citation relevance and accuracy.
- **Modular Section Authoring + Live PDF Preview**: Each section lives in an isolated file (`sections/00_abstract.tex` … `sections/06_impact.tex`). A change-triggered sandboxed `pdflatex -no-shell-escape` compiler updates the live PDF preview and exports an Overleaf-compatible `.zip` for human editing.
- **Preview Mode with Explicit Provenance (`PROVENANCE.md`)**: When experimenting with layout pacing before final measurements finish, Preview Mode marks placeholder target plots with `Preview target` watermarks and generates a `PROVENANCE.md` report separating `REAL` vs. `PREVIEW_TARGET` assets so nothing placeholder is ever confused with real data.
- **Zero-Storage BYOK & Local Subscription CLI Support**: Works with **Anthropic**, **OpenAI**, **OpenRouter**, **DeepSeek**, **Gemini**, **vLLM**, or locally without an API key via **Claude (`claude-cli`)**, **Codex (`codex-cli`)**, or **Gemini (`gemini-cli`)**. Includes **3-tier model routing** (`balanced` / `high` / `pro`) to help control drafting costs. In the Web Studio, keys stay strictly in browser `sessionStorage` and are never written to server disk.

---

## Vector-Native Scientific Figure Pipeline

Clear diagrams and legible plots help readers grasp a paper's structure and results quickly, yet preparing clean vector figures in LaTeX is often time-consuming. This repository includes a modular vector figure drafting workflow designed to produce editable starting figures for authors to review and refine:

- **Vector-Native Output (PDF / SVG / TikZ / Matplotlib)**: Compiles diagrams and charts to scalable vector PDFs with consistent typography (`Liberation Sans` / hierarchical font tiers) and grayscale-legible color palettes.
- **Iterative Visual Checks + Early Stopping**: Supports multi-round visual checks with consecutive low-delta early stopping (`pixel_diff <= 2.2%`) and thumbnail-based follow-up edits inside the Web Studio.
- **Explicit Real vs. Preview Provenance**: Plots verified empirical measurements directly, or marks placeholder layout drafts in **Preview Mode** (`PROVENANCE.md` separates `REAL` vs. `PREVIEW_TARGET` assets).
- **Modular Asset Packs + Optional BYOK Text-to-Image**: Optionally download open-source SVG icons, layout references, and plotting recipes via `paper-writing download-assets`, or attach OpenAI `gpt-image-1` / Google Gemini Imagen for raster illustrations.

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

## Responsible Use & Limitations

- **First-Draft Aid Only (Not for Direct Submission)**: Outputs from this repository are intended strictly as an **initial draft** to reduce mechanical formatting and organization overhead. We **strongly advise against submitting generated manuscripts directly** without thorough human verification, rewriting, and critical scrutiny.
- **No Substitute for Scientific Thinking**: While automation can accelerate LaTeX typesetting, reference formatting, and figure prototyping, **it cannot replace the depth of thought, technical rigor, and original insight that define a strong research paper**.
- **Author Responsibility**: Users remain solely responsible for validating all scientific claims, mathematical derivations, experimental numbers, citations, and complying with venue LLM disclosure and research integrity policies.

## License

MIT License — see [LICENSE](LICENSE).
