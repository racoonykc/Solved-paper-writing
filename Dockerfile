FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

# Install TeX Live, poppler-utils (pdftoppm/pdfinfo/pdftotext), git, and clean fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    texlive-latex-base \
    texlive-latex-recommended \
    texlive-latex-extra \
    texlive-science \
    texlive-fonts-recommended \
    texlive-bibtex-extra \
    texlive-lang-chinese \
    poppler-utils \
    fonts-liberation \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY templates ./templates
COPY examples ./examples

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir .

ENV PAPER_WORKSPACE=/app/workspace \
    PAPER_TEMPLATES_DIR=/app/templates \
    MPLCONFIGDIR=/tmp/matplotlib \
    STUDIO_HOST=0.0.0.0 \
    STUDIO_PORT=8816

EXPOSE 8816

CMD ["paper-writing", "serve", "--host", "0.0.0.0", "--port", "8816"]
