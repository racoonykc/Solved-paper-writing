"""Multi-source real citation verifier (OpenAlex + CrossRef + arXiv + optional Semantic Scholar & local index)."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Dict, List, Optional
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


@dataclass
class VerifiedReference:
    cite_key: str
    title: str
    authors: List[str]
    year: int
    venue: str
    doi: str = ""
    source: str = "openalex"

    def to_bibtex(self) -> str:
        def esc(s: str) -> str:
            t = (s or "").replace("&", r"\&").replace("%", r"\%").replace("_", r"\_")
            return t.replace(">", r"\textgreater{}").replace("<", r"\textless{}")
        corp_words = ("team", "group", "collaboration", "consortium", "committee", "institute", "laboratory", "labs")
        formatted_authors: List[str] = []
        for a in self.authors:
            cleaned = esc(a).strip()
            if not cleaned:
                continue
            if any(w in cleaned.lower().split() for w in corp_words):
                formatted_authors.append(f"{{{cleaned}}}")
            else:
                formatted_authors.append(cleaned)
        auth_str = " and ".join(formatted_authors) if formatted_authors else "{Unknown Author}"
        venue_clean = esc(self.venue or "arXiv preprint")
        entry_type = (
            "article"
            if any(w in venue_clean.lower() for w in ("journal", "arxiv", "nature", "transactions", "review"))
            else "inproceedings"
        )
        venue_field = "journal" if entry_type == "article" else "booktitle"
        return (
            f"@{entry_type}{{{self.cite_key},\n"
            f"  title={{{{{esc(self.title)}}}}},\n"
            f"  author={{{auth_str}}},\n"
            f"  {venue_field}={{{venue_clean}}},\n"
            f"  year={{{self.year}}}\n"
            f"}}"
        )


def _ascii_fold(text: str) -> str:
    """Fold Unicode diacritics to plain ASCII (e.g., 'Muñoz' -> 'Munoz')."""
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")


def _make_cite_key(authors: List[str], year: int, title: str) -> str:
    surname = "ref"
    if authors:
        parts = re.findall(r"[A-Za-z]+", _ascii_fold(authors[0]))
        if parts:
            surname = parts[-1].lower()
    stop = {"the", "for", "and", "with", "from", "towards", "using", "via", "into", "over"}
    words = [w.lower() for w in re.findall(r"[A-Za-z]{3,}", _ascii_fold(title)) if w.lower() not in stop]
    slug = words[0] if words else "paper"
    return f"{surname}{year}{slug}"


def search_openalex(query: str, limit: int = 5, timeout_s: int = 15) -> List[VerifiedReference]:
    """Query OpenAlex works API (supports optional OPENALEX_MAILTO / OPENALEX_API_KEY polite pool)."""
    params = {"search": query.strip(), "per-page": str(max(1, min(limit, 15)))}
    mailto = os.environ.get("OPENALEX_MAILTO", "").strip()
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if mailto:
        params["mailto"] = mailto
    if api_key:
        params["api_key"] = api_key
    url = f"https://api.openalex.org/works?{urllib.parse.urlencode(params)}"
    ua = f"paper-writing/0.1 (mailto:{mailto})" if mailto else "paper-writing/0.1"
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))

    refs: List[VerifiedReference] = []
    for w in data.get("results") or []:
        title = (w.get("title") or "").strip()
        authors = [
            a["author"]["display_name"]
            for a in (w.get("authorships") or [])
            if a.get("author", {}).get("display_name")
        ]
        year = int(w.get("publication_year") or 2024)
        if not title or not authors:
            continue
        loc = w.get("primary_location") or {}
        src = (loc.get("source") or {}).get("display_name") or "arXiv preprint"
        refs.append(
            VerifiedReference(
                cite_key=_make_cite_key(authors, year, title),
                title=title,
                authors=authors,
                year=year,
                venue=src,
                doi=str(w.get("doi") or ""),
                source="openalex",
            )
        )
    return refs


def search_crossref(query: str, limit: int = 5, timeout_s: int = 15) -> List[VerifiedReference]:
    """Query CrossRef REST API (free, zero API key required)."""
    q = urllib.parse.quote(query.strip())
    url = f"https://api.crossref.org/works?query={q}&rows={max(1, min(limit, 10))}"
    req = urllib.request.Request(url, headers={"User-Agent": "paper-writing/0.1"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))

    refs: List[VerifiedReference] = []
    for item in (data.get("message") or {}).get("items") or []:
        titles = item.get("title") or []
        title = (titles[0] if titles else "").strip()
        authors = [
            f"{a.get('given', '')} {a.get('family', '')}".strip()
            for a in (item.get("author") or [])
            if a.get("family")
        ]
        if not title or not authors:
            continue
        issued = (item.get("issued") or {}).get("date-parts") or [[2024]]
        year = int(issued[0][0]) if issued and issued[0] else 2024
        containers = item.get("container-title") or []
        venue = (containers[0] if containers else "").strip()
        if not venue:
            continue  # Skip venue-less stub records rather than emitting generic placeholder
        refs.append(
            VerifiedReference(
                cite_key=_make_cite_key(authors, year, title),
                title=title,
                authors=authors,
                year=year,
                venue=venue,
                doi=str(item.get("DOI") or ""),
                source="crossref",
            )
        )
    return refs


def search_arxiv(query: str, limit: int = 5, timeout_s: int = 15) -> List[VerifiedReference]:
    """Query arXiv Atom API filtered to CS/ML categories (free, zero API key required)."""
    raw_terms = [t for t in re.findall(r"[A-Za-z0-9\-]{2,}", query.strip())][:6]
    if not raw_terms:
        return []
    term_expr = " AND ".join(f"all:{t}" for t in raw_terms)
    search_q = urllib.parse.quote(f"({term_expr}) AND (cat:cs.* OR cat:stat.ML)")
    url = f"https://export.arxiv.org/api/query?search_query={search_q}&start=0&max_results={max(1, min(limit, 10))}"
    req = urllib.request.Request(url, headers={"User-Agent": "paper-writing/0.1"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    refs: List[VerifiedReference] = []
    for entry in root.findall("a:entry", ns):
        title = " ".join((entry.findtext("a:title", "", ns) or "").split())
        authors = [" ".join((a.findtext("a:name", "", ns) or "").split()) for a in entry.findall("a:author", ns)]
        pub = entry.findtext("a:published", "", ns) or ""
        year = int(pub[:4]) if len(pub) >= 4 and pub[:4].isdigit() else 2024
        aid_raw = entry.findtext("a:id", "", ns) or ""
        aid = aid_raw.rsplit("/", 1)[-1]
        if not title or not authors:
            continue
        refs.append(
            VerifiedReference(
                cite_key=_make_cite_key(authors, year, title),
                title=title,
                authors=authors,
                year=year,
                venue=f"arXiv preprint arXiv:{aid}" if aid else "arXiv preprint",
                source="arxiv",
            )
        )
    return refs


def search_semantic_scholar(
    query: str,
    limit: int = 5,
    *,
    api_key: Optional[str] = None,
    timeout_s: int = 15,
) -> List[VerifiedReference]:
    """Optional Semantic Scholar Graph API search (uses `S2_API_KEY` if configured)."""
    q = urllib.parse.quote(query.strip())
    url = f"https://api.semanticscholar.org/graph/v1/paper/search?query={q}&limit={max(1, min(limit, 10))}&fields=title,authors,year,venue"
    headers = {"User-Agent": "paper-writing/0.1"}
    key = (api_key or os.environ.get("S2_API_KEY") or "").strip()
    if key:
        headers["x-api-key"] = key
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    refs: List[VerifiedReference] = []
    for p in data.get("data") or []:
        title = (p.get("title") or "").strip()
        authors = [a.get("name", "").strip() for a in (p.get("authors") or []) if a.get("name")]
        year = int(p.get("year") or 2024)
        if not title or not authors:
            continue
        refs.append(
            VerifiedReference(
                cite_key=_make_cite_key(authors, year, title),
                title=title,
                authors=authors,
                year=year,
                venue=str(p.get("venue") or "arXiv preprint"),
                source="semantic_scholar",
            )
        )
    return refs


def search_local_sqlite(query: str, db_path: Path, limit: int = 5) -> List[VerifiedReference]:
    """Optional pluggable local SQLite index (`papers(title, authors, year, venue)`)."""
    if not db_path.exists():
        return []
    tokens = [t for t in re.findall(r"[A-Za-z0-9]{3,}", query)][:5]
    if not tokens:
        return []
    con = sqlite3.connect(str(db_path))
    try:
        where = " AND ".join("LOWER(title) LIKE ?" for _ in tokens)
        params = [f"%{t.lower()}%" for t in tokens] + [limit]
        rows = con.execute(f"SELECT title, authors, year, venue FROM papers WHERE {where} LIMIT ?", params).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()

    refs: List[VerifiedReference] = []
    for title, authors_raw, year, venue in rows:
        authors = [a.strip() for a in re.split(r"\s+and\s+|,|;", str(authors_raw or "")) if a.strip()]
        if not title or not authors:
            continue
        y = int(year or 2024)
        refs.append(
            VerifiedReference(
                cite_key=_make_cite_key(authors, y, str(title)),
                title=str(title),
                authors=authors,
                year=y,
                venue=str(venue or "Conference Proceedings"),
                source="local_sqlite",
            )
        )
    return refs


_OFF_DOMAIN_RE = re.compile(
    r"\b(radiomics|cancer|tumor|tumour|clinical|patient|hospital|quantum walk|entanglement|"
    r"economics|turing machine|graph coloring|galaxy|astronomy|infrared|medical|surgery|"
    r"pricing|portuguese|cognitive flow|human-computer|biology|protein|genome|chemistry)\b",
    re.IGNORECASE,
)


def _relevance_score(ref: VerifiedReference, query: str, topic_tokens: set[str]) -> int:
    if ref.year and ref.year < 2012:
        return 0
    blob = f"{ref.title} {ref.venue}"
    if _OFF_DOMAIN_RE.search(blob):
        return 0
    stop = {"the", "for", "and", "with", "from", "using", "via", "into", "over", "based", "efficient", "fast", "large"}
    q_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", query)} - stop
    t_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", ref.title)}
    q_hit = len(q_tokens & t_tokens)
    topic_hit = len(topic_tokens & t_tokens) if topic_tokens else 0
    # Require strong match: at least 2 query tokens OR (1 query token + 1 paper topic token)
    if q_hit >= 2 or (q_hit >= 1 and topic_hit >= 1):
        return q_hit * 3 + topic_hit * 2
    return 0


def search_references(
    query: str,
    limit: int = 5,
    *,
    s2_api_key: Optional[str] = None,
    local_db: Optional[Path] = None,
    topic_hint: str = "",
) -> List[VerifiedReference]:
    """Aggregate deduplicated, relevance-filtered verified papers across local index + arXiv + OpenAlex + CrossRef + optional S2."""
    found: List[VerifiedReference] = []
    if local_db and local_db.exists():
        found.extend(search_local_sqlite(query, local_db, limit=limit))

    # Prioritize arXiv (CS/ML high precision, free) alongside OpenAlex & CrossRef
    for fn in (
        lambda: search_arxiv(query, limit=max(limit, 5)),
        lambda: search_openalex(query, limit=limit),
        lambda: search_crossref(query, limit=max(3, limit)),
    ):
        try:
            found.extend(fn())
        except Exception:
            continue

    if (s2_api_key or os.environ.get("S2_API_KEY")) and len(found) < limit:
        try:
            found.extend(search_semantic_scholar(query, limit=limit, api_key=s2_api_key))
        except Exception:
            pass

    stop = {"the", "for", "and", "with", "from", "towards", "using", "via", "into", "over", "model", "models", "method", "paper", "learning"}
    topic_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", topic_hint or query)} - stop

    # Rank by strict lexical & domain relevance; drop unrelated hits (score == 0)
    scored = sorted(
        ((_relevance_score(r, query, topic_tokens), r) for r in found),
        key=lambda x: x[0],
        reverse=True,
    )

    dedup: List[VerifiedReference] = []
    seen_titles: set[str] = set()
    seen_keys: set[str] = set()
    for score, r in scored:
        if score <= 0:
            continue
        tnorm = re.sub(r"[^a-z0-9]", "", r.title.lower())
        if not tnorm or tnorm in seen_titles:
            continue
        seen_titles.add(tnorm)
        key = r.cite_key
        idx = 2
        while key in seen_keys:
            key = f"{r.cite_key}{idx}"
            idx += 1
        seen_keys.add(key)
        r.cite_key = key
        dedup.append(r)
        if len(dedup) >= limit:
            break
    return dedup


def merge_references_into_bib(bib_path: Path, refs: List[VerifiedReference]) -> Dict[str, int]:
    """Append deduplicated verified BibTeX entries into `references.bib`."""
    existing = bib_path.read_text(encoding="utf-8") if bib_path.exists() else "% Verified references\n"
    existing_keys = set(re.findall(r"^@\w+\{([^,\s]+)", existing, flags=re.M))

    added_blocks: List[str] = []
    for ref in refs:
        if ref.cite_key in existing_keys:
            continue
        existing_keys.add(ref.cite_key)
        added_blocks.append(ref.to_bibtex())

    if added_blocks:
        sep = "\n\n" if existing.strip() else ""
        bib_path.write_text(existing.rstrip() + sep + "\n\n".join(added_blocks) + "\n", encoding="utf-8")
    return {"added": len(added_blocks), "total": len(existing_keys)}


def list_bib_keys(bib_path: Path) -> List[str]:
    if not bib_path.exists():
        return []
    return sorted(set(re.findall(r"^@\w+\{([^,\s]+)", bib_path.read_text(encoding="utf-8", errors="ignore"), flags=re.M)))
