# Venue Templates

This repository ships with **one flagship, production-tested template** out of the box:

- **`icml2026`** — Official ICML 2026 two-column 8-page conference template with page-by-page float planning, citation budgets, typography/palette rules, and venue-calibrated prose constraints.

## Importing or Contributing a New Venue Template

You can add NeurIPS, ICLR, CVPR, ACL, or custom arXiv/technical-report templates in **two ways**:

### Option 1: Automatic Import from a PDF or LaTeX Archive (CLI or Web Studio)
```bash
# Import directly from a published PDF or arXiv LaTeX .tar.gz / .zip
paper-writing import-template --source path/to/exemplar_paper.pdf --id neurips2026
paper-writing import-template --source path/to/arxiv_source.tar.gz --id iclr2026
```
The importer automatically inspects page count, column layout (single vs. two-column), section budgets, bibliography style, and `.sty`/`.cls` files, generating a clean `templates/<venue_id>/venue.yaml` + `latex/` folder.

### Option 2: Manual Contribution (PR Welcome!)
Duplicate `templates/icml2026/` to `templates/<your_venue>/` with:
```text
templates/<your_venue>/
├── venue.yaml          # Document geometry, writing rules, citation budget, page plan
└── latex/
    ├── <venue>.sty     # Official conference style files
    ├── <venue>.bst     # Bibliography style
    └── main_template.tex
```

> **Note on Layout Gates:** Whenever you switch an existing project to a template with a **different column count** (1-col ↔ 2-col) or **different body page limit** (e.g., 8p → 10p), both the CLI and Web Studio trigger a mandatory confirmation gate before reflowing floats and section budgets.
