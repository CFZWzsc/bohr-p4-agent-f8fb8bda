"""Multi-format offline corpus ingestion, provenance hashing, and env snapshotting."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import subprocess
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

try:
    import fitz as _fitz  # type: ignore
except ImportError:
    _fitz = None

try:
    import pypdf as _pypdf  # type: ignore
except ImportError:
    _pypdf = None


SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|bearer)\s*[:=]\s*['\"]?([A-Za-z0-9_.\-/+=]{6,})['\"]?"
)
RETRACTION_MARK = re.compile(
    r"\b(retract(?:ed|ion)|withdrawn|expression\s+of\s+concern|corrigendum\s+invalidat)\b",
    re.IGNORECASE,
)
DIRECTION_POS = re.compile(
    r"\b(significant(?:ly)?\s+(?:improv\w*|increas\w*|enhanc\w*|boost\w*|rais\w*|reduc\w*)|"
    r"outperform(?:ed|s)?|higher\s+selectiv\w*|superior|favou?r(?:s|ed)?|beneficial|gain(?:ed)?|"
    r"caus(?:e[sd]?|ing)|induc(?:e[sd]?|ing)|promot(?:e[sd]?|ing)|enhanc(?:e[sd]?|ing)|"
    r"improv(?:e[sd]?|ing)|increas(?:e[sd]?|ing)|predict(?:s|ed|ing)?|protect(?:s|ed|ing)?|"
    r"correlat(?:e[sd]?|ing)\s+with|associated\s+with|driv(?:e[sd]?|ing)|"
    r"preserv(?:e[sd]?|ing)|reduc(?:e[sd]?|ing)\s+(?:acute|injury|risk|mortality|severity|pyroptosis|damage))\b",
    re.IGNORECASE,
)
DIRECTION_NEG = re.compile(
    r"\b(no\s+significant(?:\s+difference)?|not\s+significant(?:ly)?|"
    r"did\s+not\s+(?:improv\w*|increas\w*|enhanc\w*|predict\w*|reduc\w*)|"
    r"failed\s+to\s+(?:reproduc\w*|improv\w*|predict\w*|confirm\w*|show\w*)|"
    r"no\s+association|not\s+associated|but\s+not\s+with|not\s+with\b|unrelated|"
    r"null\s+effect|indistinguishable|no\s+benefit|comparable\s+to\s+baseline|"
    r"weak\s+and\s+not\s+significant)\b",
    re.IGNORECASE,
)
DIRECTION_MIX = re.compile(
    r"\b(mixed\s+result|context[- ]dependent|trade[- ]?off|inconclusive|partial(?:ly)?\s+improv|regime[- ]dependent|after\s+adjustment)\b",
    re.IGNORECASE,
)
COND_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:°\s*C|℃|K|MPa|bar|kPa|atm|wt%|mol%|%|mL/min|h|hr|hrs|min|mg|g|kg|L|mM|μM|nM)|"
    r"\d+\s+(?:patients|mice|subjects|samples|animals|cohorts|participants)|"
    r"p\s*[<=>]\s*0?\.\d+|n\s*=\s*\d+|"
    r"prospective\s+cohort|genetic\s+deletion|after\s+adjustment|fixed[- ]bed\s+reactor)",
    re.IGNORECASE,
)
DOI_PATTERN = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Z0-9]+)\b", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"\b(19\d{2}|20\d{2})\b")

SUPPORTED_EXTS = frozenset({
    ".json", ".jsonl", ".csv", ".tsv", ".md", ".txt", ".pdf", ".bib", ".ris", ".xml"
})


@dataclass(frozen=True)
class SourceUnit:
    unit_id: str
    title: str
    year: str
    doi: str
    file_name: str
    locator: str
    body_text: str
    excerpt: str
    is_retracted: bool
    retraction_note: str
    title_only: bool
    direction: str
    conditions: tuple[str, ...]
    terms: frozenset[str]


@dataclass(frozen=True)
class ProvenanceEntry:
    relative_name: str
    size_bytes: int
    sha256: str
    kind: str


@dataclass(frozen=True)
class EnvSnapshot:
    yaml_names: tuple[str, ...]
    redacted_lines: tuple[str, ...]
    pdf_backend: str


@dataclass(frozen=True)
class LedgerBundle:
    case_id: str
    case_meta: dict[str, Any]
    task_text: str
    units: tuple[SourceUnit, ...]
    provenance: tuple[ProvenanceEntry, ...]
    env: EnvSnapshot
    corpus_blob: str


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _redact_text(text: str) -> str:
    return SECRET_PATTERN.sub(lambda m: f"{m.group(1)}=<REDACTED>", text)


def _norm_space(raw: Any) -> str:
    match raw:
        case None:
            return ""
        case str() as s:
            return re.sub(r"\s+", " ", s).strip()
        case list() as seq:
            return re.sub(r"\s+", " ", " ".join(_norm_space(x) for x in seq if x)).strip()
        case dict() as mapping:
            return re.sub(r"\s+", " ", " ".join(f"{k}: {_norm_space(v)}" for k, v in mapping.items())).strip()
        case other:
            return re.sub(r"\s+", " ", str(other)).strip()


def _tokenize_domain(text: str) -> frozenset[str]:
    stop = {
        "the", "and", "for", "with", "that", "from", "this", "were", "have", "over",
        "into", "under", "than", "also", "been", "such", "only", "both", "more",
        "study", "paper", "result", "results", "data", "using", "used", "showed",
        "which", "their", "between", "about", "after", "before", "when", "where",
    }
    words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9\-]{2,}", text.lower())
    return frozenset(w for w in words if w not in stop and not w.isdigit())


def _classify_direction(text: str) -> str:
    has_neg = bool(DIRECTION_NEG.search(text))
    has_pos = bool(DIRECTION_POS.search(text))
    has_mix = bool(DIRECTION_MIX.search(text))
    match (has_pos, has_neg, has_mix):
        case (True, True, _):
            return "mixed"
        case (_, _, True):
            return "mixed"
        case (True, False, False):
            return "favours"
        case (False, True, False):
            return "no_difference"
        case _:
            return "neutral"


def _extract_conditions(text: str) -> tuple[str, ...]:
    seen: list[str] = []
    for match in COND_PATTERN.finditer(text):
        token = re.sub(r"\s+", " ", match.group(1)).strip()
        if token not in seen:
            seen.append(token)
        if len(seen) >= 8:
            break
    return tuple(seen)


def _pick_excerpt(text: str, max_chars: int = 240) -> str:
    cleaned = _norm_space(text)
    if not cleaned:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned
    sentences = re.split(r"(?<=[.!?。！？])\s+", cleaned)
    for sent in sentences:
        if 35 <= len(sent) <= max_chars and (DIRECTION_POS.search(sent) or DIRECTION_NEG.search(sent) or COND_PATTERN.search(sent)):
            return sent.strip()
    return cleaned[:max_chars].rsplit(" ", 1)[0].strip()


def _build_unit(
    idx: int,
    unit_id: str,
    title: str,
    year: str,
    doi: str,
    file_name: str,
    locator: str,
    raw_body: str,
    explicit_retracted: bool = False,
    retraction_note: str = "",
) -> SourceUnit:
    clean_title = _norm_space(title) or f"Source {idx}"
    clean_body = _norm_space(raw_body)
    joined = f"{clean_title} {clean_body}".strip()
    found_doi = doi or (DOI_PATTERN.search(joined).group(1) if DOI_PATTERN.search(joined) else "")
    found_year = year or (YEAR_PATTERN.search(joined).group(1) if YEAR_PATTERN.search(joined) else "")
    retracted = explicit_retracted or bool(RETRACTION_MARK.search(f"{clean_title} {retraction_note}"))
    note = _norm_space(retraction_note) or ("Flagged retracted/withdrawn in source metadata." if retracted else "")
    title_only = len(clean_body) < 28
    excerpt = _pick_excerpt(clean_body if not title_only else clean_title)
    direction = "quarantined" if retracted else _classify_direction(clean_body if not title_only else clean_title)
    return SourceUnit(
        unit_id=_norm_space(unit_id) or f"S{idx:02d}",
        title=clean_title,
        year=_norm_space(found_year),
        doi=_norm_space(found_doi),
        file_name=file_name,
        locator=locator,
        body_text=clean_body,
        excerpt=excerpt,
        is_retracted=retracted,
        retraction_note=note,
        title_only=title_only,
        direction=direction,
        conditions=_extract_conditions(joined),
        terms=_tokenize_domain(joined),
    )


def _read_pdf_text(path: Path) -> str:
    if _fitz is not None:
        try:
            doc = _fitz.open(str(path))
            return "\n".join(page.get_text("text") for page in doc)
        except Exception:
            pass
    if _pypdf is not None:
        try:
            reader = _pypdf.PdfReader(str(path))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        except Exception:
            pass
    try:
        proc = subprocess.run(
            ["pdftotext", str(path), "-"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout
    except Exception:
        pass
    raw = path.read_bytes()
    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.DOTALL):
        try:
            decompressed = zlib.decompress(match.group(1))
            printable = re.findall(rb"[A-Za-z0-9.,;:()\-+%/\s]{8,}", decompressed)
            if printable:
                chunks.append(b" ".join(printable).decode("latin-1", errors="ignore"))
        except Exception:
            continue
    return "\n".join(chunks)


def _extract_from_mapping(row: dict[str, Any], file_name: str, row_idx: int) -> SourceUnit:
    uid = _norm_space(row.get("source_id") or row.get("id") or row.get("doc_id") or row.get("record_id") or "")
    title = _norm_space(row.get("title") or row.get("name") or row.get("heading") or "")
    year = _norm_space(row.get("year") or row.get("date") or "")
    doi = _norm_space(row.get("doi") or "")
    abstract = _norm_space(row.get("abstract") or "")
    full_text = _norm_space(
        row.get("text")
        or row.get("content")
        or row.get("summary")
        or row.get("finding")
        or row.get("findings")
        or row.get("body")
        or ""
    )
    if abstract and full_text and abstract.lower() not in full_text.lower():
        body = f"{abstract} {full_text}"
    else:
        body = full_text or abstract
    flag_raw = row.get("retracted")
    status_raw = _norm_space(row.get("status") or row.get("publication_status") or "").lower()
    retracted = bool(flag_raw is True or str(flag_raw).lower() in {"true", "1", "yes"}) or (
        "retract" in status_raw or "withdraw" in status_raw
    )
    ret_note = _norm_space(row.get("retraction_reason") or row.get("retraction_note") or "")
    locator = _norm_space(row.get("locator") or f"{file_name}#row={row_idx}")
    return _build_unit(row_idx, uid, title, year, doi, file_name, locator, body, retracted, ret_note)


def _parse_bib(text: str, file_name: str, start_idx: int) -> list[SourceUnit]:
    units: list[SourceUnit] = []
    entries = re.split(r"(?=@\w+\s*\{)", text)
    for offset, block in enumerate(entries):
        block = block.strip()
        if not block.startswith("@"):
            continue
        head = re.match(r"@\w+\s*\{\s*([^,\s]+)", block)
        uid = head.group(1) if head else f"BIB{start_idx + offset:02d}"
        fields: dict[str, str] = {}
        for m in re.finditer(r"(\w+)\s*=\s*[\{\"]([^}\"]*)[\}\"]", block, re.DOTALL):
            fields[m.group(1).lower()] = _norm_space(m.group(2))
        title = fields.get("title", uid)
        body = fields.get("abstract") or fields.get("note") or ""
        units.append(_build_unit(
            start_idx + len(units), uid, title, fields.get("year", ""), fields.get("doi", ""),
            file_name, f"{file_name}@{uid}", body,
        ))
    return units


def _parse_ris(text: str, file_name: str, start_idx: int) -> list[SourceUnit]:
    units: list[SourceUnit] = []
    current: dict[str, str] = {}
    for line in text.splitlines():
        if re.match(r"^ER\s+-", line):
            if current:
                units.append(_build_unit(
                    start_idx + len(units),
                    current.get("ID", f"RIS{start_idx + len(units):02d}"),
                    current.get("TI", current.get("T1", "RIS Record")),
                    current.get("PY", ""),
                    current.get("DO", ""),
                    file_name,
                    f"{file_name}#rec={len(units) + 1}",
                    current.get("AB", current.get("N1", "")),
                ))
                current = {}
            continue
        m = re.match(r"^([A-Z0-9]{2})\s+-\s+(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            current[key] = f"{current[key]} {val}".strip() if key in current else val
    return units


def _parse_xml(text: str, file_name: str, start_idx: int) -> list[SourceUnit]:
    units: list[SourceUnit] = []
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return [_build_unit(start_idx, f"XML{start_idx:02d}", file_name, "", "", file_name, file_name, text[:2000])]
    records = root.findall(".//record") or root.findall(".//article") or root.findall(".//item") or [root]
    for i, node in enumerate(records, start=1):
        title = _norm_space("".join(node.findtext("title") or ""))
        body = _norm_space("".join(node.findtext("abstract") or node.findtext("body") or node.itertext()))
        if not title and len(body) < 10:
            continue
        units.append(_build_unit(
            start_idx + len(units),
            node.attrib.get("id", f"XML{start_idx + len(units):02d}"),
            title or f"{file_name} item {i}",
            node.findtext("year") or "",
            node.findtext("doi") or "",
            file_name,
            f"{file_name}#item={i}",
            body,
        ))
    return units


def _parse_file(path: Path, rel_name: str, start_idx: int) -> tuple[list[SourceUnit], str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        text = _read_pdf_text(path)
        first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), rel_name)
        return ([_build_unit(start_idx, f"PDF{start_idx:02d}", first_line[:140], "", "", rel_name, f"{rel_name}#p1", text)], text)

    raw_text = path.read_text(encoding="utf-8", errors="replace")
    match ext:
        case ".json":
            try:
                obj = json.loads(raw_text)
            except json.JSONDecodeError:
                return ([_build_unit(start_idx, f"J{start_idx:02d}", rel_name, "", "", rel_name, rel_name, raw_text)], raw_text)
            match obj:
                case list() as seq:
                    rows = [x for x in seq if isinstance(x, dict)]
                    return ([_extract_from_mapping(r, rel_name, start_idx + i) for i, r in enumerate(rows)], raw_text)
                case dict() as mapping:
                    nested = mapping.get("records") or mapping.get("sources") or mapping.get("documents")
                    if isinstance(nested, list):
                        rows = [x for x in nested if isinstance(x, dict)]
                        return ([_extract_from_mapping(r, rel_name, start_idx + i) for i, r in enumerate(rows)], raw_text)
                    return ([_extract_from_mapping(mapping, rel_name, start_idx)], raw_text)
                case _:
                    return ([], raw_text)
        case ".jsonl":
            out: list[SourceUnit] = []
            for line_no, line in enumerate(raw_text.splitlines(), start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        out.append(_extract_from_mapping(item, rel_name, start_idx + line_no - 1))
                except json.JSONDecodeError:
                    continue
            return (out, raw_text)
        case ".csv" | ".tsv":
            delim = "\t" if ext == ".tsv" else ","
            reader = csv.DictReader(io.StringIO(raw_text), delimiter=delim)
            out = [_extract_from_mapping(dict(row), rel_name, start_idx + i) for i, row in enumerate(reader)]
            return (out, raw_text)
        case ".bib":
            return (_parse_bib(raw_text, rel_name, start_idx), raw_text)
        case ".ris":
            return (_parse_ris(raw_text, rel_name, start_idx), raw_text)
        case ".xml":
            return (_parse_xml(raw_text, rel_name, start_idx), raw_text)
        case ".md" | ".txt":
            lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
            title = lines[0].lstrip("#").strip() if lines else rel_name
            body = "\n".join(lines[1:]) if len(lines) > 1 else raw_text
            return ([_build_unit(start_idx, f"DOC{start_idx:02d}", title, "", "", rel_name, f"{rel_name}#L1", body)], raw_text)
        case _:
            return ([], "")


def _scan_environment(input_dir: Path) -> EnvSnapshot:
    yaml_names: list[str] = []
    redacted_lines: list[str] = []
    env_dir = input_dir / "environment"
    if env_dir.is_dir():
        for yp in sorted(env_dir.glob("*.y*ml")):
            yaml_names.append(yp.name)
            try:
                txt = yp.read_text(encoding="utf-8", errors="replace")
                for ln in txt.splitlines()[:30]:
                    clean = _redact_text(ln.strip())
                    if clean:
                        redacted_lines.append(clean)
            except Exception:
                continue
    backend = "pymupdf" if _fitz is not None else ("pypdf" if _pypdf is not None else "stdlib_flate")
    return EnvSnapshot(tuple(yaml_names), tuple(redacted_lines[:40]), backend)


def load_corpus_ledger(input_dir: Path) -> LedgerBundle:
    """Ingest case metadata, task text, inline records, and local literature files."""
    case_meta: dict[str, Any] = {}
    for cand in ("case.json", "input.json"):
        cp = input_dir / cand
        if cp.is_file():
            try:
                loaded = json.loads(cp.read_text(encoding="utf-8-sig"))
                if isinstance(loaded, dict):
                    case_meta = loaded
                    break
            except Exception:
                continue

    task_text = ""
    tp = input_dir / "task.md"
    if tp.is_file():
        try:
            task_text = tp.read_text(encoding="utf-8", errors="replace")
        except Exception:
            task_text = ""

    case_id = _norm_space(case_meta.get("case_id") or case_meta.get("id") or "UNSPECIFIED_CASE")
    units: list[SourceUnit] = []
    provenance: list[ProvenanceEntry] = []
    corpus_parts: list[str] = [json.dumps(case_meta, ensure_ascii=False), task_text]

    inline_records = case_meta.get("records") or case_meta.get("sources") or []
    if isinstance(inline_records, list):
        for idx, rec in enumerate(inline_records, start=1):
            if isinstance(rec, dict):
                units.append(_extract_from_mapping(rec, "case.json", idx))

    if input_dir.is_dir():
        for path in sorted(input_dir.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(input_dir).as_posix()
            if rel.startswith("environment/"):
                continue
            if path.name in {"case.json", "input.json", "task.md"}:
                raw = path.read_bytes()
                provenance.append(ProvenanceEntry(rel, len(raw), _sha256_bytes(raw), "metadata"))
                continue
            if path.suffix.lower() not in SUPPORTED_EXTS:
                continue
            raw = path.read_bytes()
            provenance.append(ProvenanceEntry(rel, len(raw), _sha256_bytes(raw), path.suffix.lower().lstrip(".")))
            parsed_units, raw_txt = _parse_file(path, rel, len(units) + 1)
            units.extend(parsed_units)
            if raw_txt:
                corpus_parts.append(raw_txt)

    # Deduplicate by (unit_id, title.lower()) preserving first occurrence
    deduped: list[SourceUnit] = []
    seen_keys: set[tuple[str, str]] = set()
    for u in units:
        key = (u.unit_id, u.title.lower()[:60])
        if key not in seen_keys:
            seen_keys.add(key)
            deduped.append(u)

    return LedgerBundle(
        case_id=case_id,
        case_meta=case_meta,
        task_text=task_text,
        units=tuple(deduped),
        provenance=tuple(provenance),
        env=_scan_environment(input_dir),
        corpus_blob="\n".join(corpus_parts),
    )
