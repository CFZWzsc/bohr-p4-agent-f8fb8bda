"""Multi-format offline corpus ingestion, PDF decoding, and safe environment discovery."""
from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path
from typing import Any

from . import SourceRecord

_DOI_RX = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s\"'<>\]\)]+)", re.I)
_YEAR_RX = re.compile(r"\b(19[6-9]\d|20[0-3]\d)\b")
_RETRACT_RX = re.compile(r"\b(?:retracted(?:\s+article|\s+paper|\s+study)?|retraction\s+notice|withdrawn\s+by\s+publisher|expression\s+of\s+concern)\b|已撤稿|撤回声明", re.I)
_SECRET_RX = re.compile(r"(?i)(?:asp_|cpk_|secret|token|password|api[_-]?key|authorization|bearer|cookie|private[_-]?key)")


def _sha256_bytes(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def _clean_space(raw: str) -> str:
    return re.sub(r"\s+", " ", (raw or "").strip())


def _extract_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    hit = _DOI_RX.search(str(raw))
    return hit.group(1).strip().rstrip(".,;:").lower() if hit else None


def _stdlib_pdf_fallback(raw_bytes: bytes) -> str:
    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, re.S):
        stream_data = match.group(1)
        try:
            decoded = zlib.decompress(stream_data)
        except Exception:  # noqa: BLE001
            decoded = stream_data
        for tok in re.findall(rb"\(([^()]{3,300})\)", decoded):
            piece = tok.decode("latin-1", errors="ignore")
            if sum(ch.isalnum() for ch in piece) >= 3:
                chunks.append(piece)
    return _clean_space(" ".join(chunks))


def decode_docx_document(docx_path: Path) -> str:
    try:
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(str(docx_path), "r") as zf:
            root = ET.fromstring(zf.read("word/document.xml"))
        paras = []
        for p in root.findall(f".//{ns}p"):
            txt = "".join(t.text or "" for t in p.findall(f".//{ns}t")).strip()
            if txt:
                paras.append(txt)
        return "\n\n".join(paras)
    except Exception:  # noqa: BLE001
        return ""


def decode_pdf_document(pdf_path: Path) -> str:
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import fitz  # type: ignore
        with fitz.open(str(pdf_path)) as doc:
            pages = [page.get_text("text") or "" for page in doc]
        joined = "\n\n".join(pages).strip()
        if joined:
            return joined
    except Exception:  # noqa: BLE001
        pass
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(str(pdf_path))
        joined = "\n\n".join((p.extract_text() or "") for p in reader.pages).strip()
        if joined:
            return joined
    except Exception:  # noqa: BLE001
        pass
    cli = shutil.which("pdftotext")
    if cli:
        try:
            proc = subprocess.run([cli, str(pdf_path), "-"], capture_output=True, text=True, timeout=25)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except Exception:  # noqa: BLE001
            pass
    try:
        return _stdlib_pdf_fallback(pdf_path.read_bytes())
    except Exception:  # noqa: BLE001
        return ""


class CorpusLoader:
    """Ingests case.json, task.md, environment metadata, and all local literature files."""

    def __init__(self, input_dir: Path, pkg_root: Path) -> None:
        self.input_dir = input_dir
        self.pkg_root = pkg_root

    def inspect_environment(self) -> dict[str, Any]:
        yaml_paths = [
            Path("/app/environment/resources.yaml"),
            Path("/environment/resources.yaml"),
            self.input_dir / "environment" / "resources.yaml",
            self.pkg_root / "environment" / "resources.yaml",
        ]
        discovered_yaml: list[str] = []
        listed_tools: list[str] = []
        for yp in yaml_paths:
            if not yp.is_file():
                continue
            discovered_yaml.append(str(yp))
            try:
                for ln in yp.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if _SECRET_RX.search(ln):
                        continue
                    m = re.match(r"^\s*-\s*([A-Za-z0-9_.-]+)\s*$", ln)
                    if m and m.group(1) not in listed_tools:
                        listed_tools.append(m.group(1))
            except Exception:  # noqa: BLE001
                continue

        common_names: list[str] = []
        for cdir in (Path("/app/environment/common"), Path("/environment/common"), self.input_dir / "environment" / "common"):
            if cdir.is_dir():
                for child in sorted(cdir.iterdir()):
                    if child.is_file() and not _SECRET_RX.search(child.name):
                        common_names.append(child.name)

        py_caps: dict[str, bool] = {}
        for mod in ("fitz", "pypdf"):
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    __import__(mod)
                py_caps[mod] = True
            except Exception:  # noqa: BLE001
                py_caps[mod] = False

        cli_caps = {name: bool(shutil.which(name)) for name in ("pdftotext", "ocr-tool", "tesseract")}
        return {
            "yaml_descriptors": discovered_yaml,
            "common_assets": common_names[:20],
            "declared_tools": listed_tools[:20],
            "python_extractors": py_caps,
            "cli_extractors": cli_caps,
            "network_used": False,
        }

    def load_all(self) -> tuple[dict[str, Any], str, list[SourceRecord], list[dict[str, Any]], str]:
        case_data: dict[str, Any] = {}
        task_text = ""
        records: list[SourceRecord] = []
        provenance_entries: list[dict[str, Any]] = []
        corpus_blobs: list[str] = []

        if not self.input_dir.exists():
            return case_data, task_text, records, provenance_entries, ""

        case_file = self.input_dir / "case.json"
        if case_file.is_file():
            raw = case_file.read_bytes()
            provenance_entries.append({"rel": "case.json", "bytes": len(raw), "sha256": _sha256_bytes(raw)})
            txt = raw.decode("utf-8-sig", errors="replace")
            corpus_blobs.append(txt)
            try:
                parsed = json.loads(txt)
                if isinstance(parsed, dict):
                    case_data = parsed
            except Exception:  # noqa: BLE001
                case_data = {}

        # Merge nested Wenyon input.json if case.json lacks inline question/records
        if not any(case_data.get(k) for k in ("records", "papers", "documents", "literature", "sources", "research_question", "question", "topic")):
            for ip in sorted(self.input_dir.rglob("input.json")):
                if "__pycache__" in ip.parts:
                    continue
                try:
                    raw_i = ip.read_bytes()
                    loaded_i = json.loads(raw_i.decode("utf-8-sig", errors="replace"))
                    if isinstance(loaded_i, dict):
                        corpus_blobs.append(raw_i.decode("utf-8-sig", errors="replace"))
                        for k, v in loaded_i.items():
                            if k not in case_data or case_data[k] in (None, "", [], {}):
                                case_data[k] = v
                        break
                except Exception:  # noqa: BLE001
                    continue

        for tf in ("task.md", "task.txt"):
            tp = self.input_dir / tf
            if tp.is_file():
                raw = tp.read_bytes()
                provenance_entries.append({"rel": tf, "bytes": len(raw), "sha256": _sha256_bytes(raw)})
                tstr = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(tstr)
                if not task_text:
                    task_text = tstr

        seq = 0

        def _append_record(payload: dict[str, Any], origin_rel: str, blob_hash: str) -> None:
            nonlocal seq
            seq += 1
            title = str(payload.get("title") or payload.get("name") or "").strip()
            abstract = str(payload.get("abstract") or payload.get("abstractText") or payload.get("summary") or "").strip()
            full_text = str(payload.get("full_text") or payload.get("fulltext") or payload.get("text") or payload.get("body") or "").strip()
            verbatim_pool = abstract or full_text or title
            joined = "\n".join(x for x in (title, abstract, full_text) if x)
            yr_src = payload.get("year") or payload.get("pubYear") or payload.get("publication_year")
            yr: int | None = None
            if yr_src is not None:
                ym = _YEAR_RX.search(str(yr_src))
                if ym:
                    yr = int(ym.group(1))
            if yr is None and joined:
                ym = _YEAR_RX.search(joined[:500])
                if ym:
                    yr = int(ym.group(1))

            retracted_flag = bool(payload.get("retracted") is True)
            status_val = str(payload.get("status") or payload.get("publication_status") or "").lower()
            retraction_note = ""
            if retracted_flag or "retract" in status_val:
                retracted_flag = True
                retraction_note = str(payload.get("retraction_reason") or "Explicitly marked retracted in metadata.")
            elif _RETRACT_RX.search(title + "\n" + abstract[:400]):
                retracted_flag = True
                retraction_note = "Retraction or publisher withdrawal indicator detected in title/abstract."

            title_only = (not abstract.strip()) and (len(full_text.strip()) < 80)
            sid = str(payload.get("source_id") or payload.get("record_id") or payload.get("id") or f"S{seq:02d}")
            records.append(
                SourceRecord(
                    source_id=sid,
                    origin_file=origin_rel,
                    title=title,
                    abstract=abstract[:2000],
                    full_text=full_text[:12000],
                    year=yr,
                    doi=_extract_doi(payload.get("doi") or payload.get("DOI") or joined),
                    venue=str(payload.get("venue") or payload.get("journal") or "").strip(),
                    retracted=retracted_flag,
                    retraction_note=retraction_note,
                    title_only=title_only,
                    verbatim_pool=verbatim_pool[:12000],
                    sha256=blob_hash,
                )
            )

        # Inline case.json records
        case_sha = provenance_entries[0]["sha256"] if provenance_entries else ""
        for container_key in ("records", "papers", "documents", "literature", "sources", "items", "citations"):
            val = case_data.get(container_key)
            if isinstance(val, list):
                for entry in val:
                    if isinstance(entry, dict):
                        _append_record(entry, "case.json", case_sha)

        # Standalone source files
        for path in sorted(self.input_dir.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            rel = path.relative_to(self.input_dir).as_posix()
            if rel.lower().startswith("environment/") or path.name.lower() in {"case.json", "task.md", "task.txt"}:
                continue
            raw = path.read_bytes()
            fhash = _sha256_bytes(raw)
            provenance_entries.append({"rel": rel, "bytes": len(raw), "sha256": fhash})
            ext = path.suffix.lower()
            if ext == ".json":
                txt = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(txt)
                self._ingest_json(txt, rel, fhash, _append_record)
            elif ext == ".jsonl":
                txt = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(txt)
                for ln in txt.splitlines():
                    ln = ln.strip()
                    if not ln:
                        continue
                    try:
                        obj = json.loads(ln)
                        if isinstance(obj, dict):
                            _append_record(obj, rel, fhash)
                    except Exception:  # noqa: BLE001
                        continue
            elif ext in {".csv", ".tsv"}:
                txt = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(txt)
                sep = "\t" if ext == ".tsv" else ","
                for row in csv.DictReader(txt.splitlines(), delimiter=sep):
                    lowered = {str(k).strip().lower(): v for k, v in row.items() if k}
                    if any(k in lowered for k in ("title", "abstract", "doi", "source_id", "record_id", "id")):
                        _append_record(lowered, rel, fhash)
            elif ext in {".md", ".txt"}:
                txt = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(txt)
                if txt.strip():
                    m_hd = re.search(r"(?im)^(?:#\s+(.+)|title\s*:\s*(.+))$", txt)
                    title = (m_hd.group(1) or m_hd.group(2)).strip() if m_hd else path.stem
                    _append_record({"source_id": path.stem, "title": title, "text": txt}, rel, fhash)
            elif ext == ".pdf":
                txt = decode_pdf_document(path)
                if txt:
                    corpus_blobs.append(txt)
                first_ln = txt.splitlines()[0].strip()[:180] if txt.strip() else path.stem
                _append_record({"source_id": path.stem, "title": first_ln, "text": txt}, rel, fhash)
            elif ext == ".docx":
                txt = decode_docx_document(path)
                if txt:
                    corpus_blobs.append(txt)
                first_ln = txt.splitlines()[0].strip()[:180] if txt.strip() else path.stem
                _append_record({"source_id": path.stem, "title": first_ln, "text": txt}, rel, fhash)
            elif ext == ".bib":
                txt = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(txt)
                for item in self._parse_bib(txt):
                    _append_record(item, rel, fhash)
            elif ext == ".ris":
                txt = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(txt)
                for item in self._parse_ris(txt):
                    _append_record(item, rel, fhash)
            elif ext == ".xml":
                txt = raw.decode("utf-8-sig", errors="replace")
                corpus_blobs.append(txt)
                for item in self._parse_xml(txt, path.stem):
                    _append_record(item, rel, fhash)

        # Ensure unique source_ids deterministically
        dedup_ids: dict[str, int] = {}
        normalized: list[SourceRecord] = []
        for rec in records:
            cnt = dedup_ids.get(rec.source_id, 0) + 1
            dedup_ids[rec.source_id] = cnt
            final_id = rec.source_id if cnt == 1 else f"{rec.source_id}_{cnt}"
            if final_id != rec.source_id:
                normalized.append(SourceRecord(**{**rec.__dict__, "source_id": final_id}))
            else:
                normalized.append(rec)

        # Append decoded record text so JSON unicode escapes (e.g. \u00b0 -> °) always verify verbatim
        for rec in normalized:
            for chunk in (rec.title, rec.abstract, rec.full_text):
                if chunk:
                    corpus_blobs.append(chunk)

        return case_data, task_text, normalized, provenance_entries, "\n\n".join(corpus_blobs)

    @staticmethod
    def _ingest_json(txt: str, rel: str, fhash: str, add_fn: Any) -> None:
        try:
            obj = json.loads(txt)
        except Exception:  # noqa: BLE001
            return
        if isinstance(obj, list):
            for el in obj:
                if isinstance(el, dict) and any(k in el for k in ("title", "abstract", "doi", "DOI", "id", "source_id")):
                    add_fn(el, rel, fhash)
            return
        if not isinstance(obj, dict):
            return
        for key in ("records", "papers", "documents", "items", "results", "sources"):
            if isinstance(obj.get(key), list):
                for el in obj[key]:
                    if isinstance(el, dict):
                        add_fn(el, rel, fhash)
                return
        if isinstance(obj.get("message"), dict) and isinstance(obj["message"].get("items"), list):
            for el in obj["message"]["items"]:
                if isinstance(el, dict):
                    add_fn(el, rel, fhash)
            return
        if any(k in obj for k in ("title", "abstract", "doi", "DOI")):
            add_fn(obj, rel, fhash)

    @staticmethod
    def _parse_bib(txt: str) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for block in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,([\s\S]*?)\n\s*\}", txt):
            row: dict[str, Any] = {"source_id": block.group(2).strip(), "type": block.group(1).lower()}
            for fld in re.finditer(r"(\w+)\s*=\s*(?:\{([^}]*)\}|\"([^\"]*)\"|(\d+))", block.group(3)):
                row[fld.group(1).lower()] = (fld.group(2) or fld.group(3) or fld.group(4) or "").strip()
            if row.get("title") or row.get("doi"):
                entries.append(row)
        return entries

    @staticmethod
    def _parse_ris(txt: str) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        buf: dict[str, Any] = {}
        for line in txt.splitlines():
            m = re.match(r"^([A-Z0-9]{2})\s+-\s*(.*)$", line.strip())
            if not m:
                continue
            tag, val = m.group(1), m.group(2).strip()
            if tag == "ER":
                if buf:
                    entries.append(buf)
                    buf = {}
            elif tag in {"TI", "T1"}:
                buf["title"] = val
            elif tag in {"AB", "N2"}:
                buf["abstract"] = (buf.get("abstract", "") + " " + val).strip()
            elif tag in {"PY", "Y1"}:
                buf["year"] = val
            elif tag == "DO":
                buf["doi"] = val
            elif tag == "ID":
                buf["source_id"] = val
        if buf:
            entries.append(buf)
        return entries

    @staticmethod
    def _parse_xml(txt: str, stem: str) -> list[dict[str, Any]]:
        try:
            root = ET.fromstring(txt)
        except Exception:  # noqa: BLE001
            return []
        nodes = root.findall(".//article") or root.findall(".//record") or [root]
        out: list[dict[str, Any]] = []
        for i, nd in enumerate(nodes, 1):
            def _pick(*tags: str) -> str:
                for tg in tags:
                    el = nd.find(f".//{tg}")
                    if el is not None:
                        val = " ".join(el.itertext()).strip()
                        if val:
                            return val
                return ""
            ti, ab = _pick("article-title", "title"), _pick("abstract", "AbstractText")
            if ti or ab:
                out.append({"source_id": f"{stem}_{i}" if len(nodes) > 1 else stem, "title": ti, "abstract": ab, "year": _pick("year"), "doi": _pick("doi", "article-id")})
        return out
