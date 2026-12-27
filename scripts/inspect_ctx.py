"""Deterministic Multi-Source Deep Research Orchestration Auditor for agent-f8fb8bda.

Ingests /input/case.json, /input/task.md, and all separate multi-source corpus files
(JSON, CSV, TSV, Markdown, TXT, PDF via PyMuPDF/pypdf/pdftotext), performs DAG
sub-question decomposition with topological execution plan, aligns each source record
with verbatim quotes and locators (quarantining retracted records), audits pairwise
directional conflicts without taking sides, classifies bounded batch-internal research
gaps, writes synthesis_matrix.csv, screening_log.csv, and provenance.json, and validates
final /app/output/result.json.

Subcommands:
  audit    --input <dir> --work <dir> --out <dir>
  check    --result <file> --input <dir>
  selftest
"""
from __future__ import annotations
import argparse
import contextlib
import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any
FACET_DEFS = [('target_population', 'Target object/population/material & scope', [], re.compile('\\b(patients?|adults?|children|cells?|materials?|electrolytes?|catalysts?|models?|datasets?|mice|cohort)\\b|患者|人群|材料|模型|对象', re.I)), ('mechanism', 'Underlying mechanism or causal pathway', ['SQ1'], re.compile('\\b(mechanism|pathway|kinetics?|diffusion|interface|interaction|mediat|inhibit|activat|degrad)\\b|机制|机理|通路|界面', re.I)), ('methods_design', 'Experimental/analytical methods and protocols', ['SQ1'], re.compile('\\b(method|protocol|trial|rct|cohort|assay|sinter|synthesis|benchmark|algorithm|imaging|spectroscopy)\\b|方法|设计|实验|算法', re.I)), ('comparison', 'Head-to-head comparisons, baselines, and trade-offs', ['SQ1', 'SQ3'], re.compile('\\b(compar|versus|\\bvs\\.?\\b|baseline|control|placebo|outperform|benchmark|alternative)\\b|对比|对照|基线|优劣', re.I)), ('outcomes', 'Quantitative outcomes, effect direction, and safety/limits', ['SQ1', 'SQ3'], re.compile('\\b(outcome|effect|efficacy|efficiency|conductivity|accuracy|hba1c|risk|survival|yield|stability|safety|limitation)\\b|效果|结局|指标|安全性|局限', re.I)), ('temporal_evidence', 'Temporal evolution and recent evidence coverage', ['SQ1'], re.compile('\\b(20\\d{2}|recent|trend|longitudinal|follow[- ]up|evolution|year)\\b|时间|年份|随访|趋势', re.I))]
POS_RE = re.compile('\\b(improv\\w*|reduc(?:ed|es|ing)\\s+(?:risk|resistance|hba1c|loss|error)|increas(?:ed|es|ing)\\s+(?:efficiency|conductivity|survival|accuracy|yield)|significan(?:t|tly)\\s+(?:better|higher|lower|improv\\w*|reduc\\w*)|outperform\\w*|suppress(?:ed|es|ing)\\s+dendrite|effective)\\b|显著改善|显著提高|显著降低|优于', re.I)
NEG_RE = re.compile('\\b(no\\s+(?:significant\\s+)?difference|no\\s+benefit|did\\s+not\\s+(?:improve|reduce|differ)|failed\\s+to|worse|increased\\s+risk|rapid\\s+(?:fade|degradation)|ineffective|null\\s+effect|not\\s+significant)\\b|无显著差异|未见改善|失败|恶化|无明显效果', re.I)
RETRACT_RE = re.compile('\\b(retracted|retraction|withdrawn\\s+due\\s+to)\\b|撤稿|已撤回', re.I)
YEAR_RE = re.compile('\\b(19\\d{2}|20\\d{2})\\b')
STOPWORDS = {'about', 'after', 'among', 'based', 'between', 'could', 'during', 'effect', 'effects', 'from', 'have', 'into', 'more', 'other', 'over', 'paper', 'results', 'showed', 'study', 'studies', 'such', 'that', 'their', 'there', 'these', 'this', 'through', 'under', 'using', 'were', 'which', 'while', 'with', 'within'}
STRICT_PLACEHOLDER_RE = re.compile('(?:^|\\[\\s*)(?:TODO|TBD|PLACEHOLDER|PENDING_AGENT|待填|未产出)\\b', re.I)

def _norm_ws(s: Any) -> str:
    return _aux_inspectctxr2_c0_norm_ctx(s)

def _sha256_file(p: Path) -> str:
    return _aux_inspectctxr2_c0_HashStage(p).feed().hexdigest()

def _extract_pdf_text(pdf_path: Path) -> str:
    return _aux_inspectctxr2_c0_PdfExtractor(pdf_path).extract()

def _keywords(text: str) -> set[str]:
    return {w.lower() for w in re.findall('[A-Za-z][A-Za-z0-9_-]{3,}', text) if w.lower() not in STOPWORDS}

def _effect_quote(title: str, abstract: str, body: str) -> tuple[str, str]:
    return _aux_inspectctxr2_c0_QuoteStage(title, abstract, body).run()

def _detect_direction(text: str) -> str:
    flags = (bool(POS_RE.search(text)), bool(NEG_RE.search(text)))
    dispatch = {(True, True): 'mixed', (False, True): 'no_difference', (True, False): 'favours', (False, False): 'unclear'}
    return dispatch[flags]

def _load_input(input_dir: Path) -> tuple[dict[str, Any], str, list[dict[str, Any]], list[dict[str, Any]], str]:
    return _aux_inspectctxr2_c0_InputLoader(input_dir).run()

def run_audit(input_dir: Path, work_dir: Path, out_dir: Path) -> dict[str, Any]:
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    (case_obj, rq, records, provenance, _) = _load_input(input_dir)
    ctx = _aux_inspectctxr2_c1_AuditCtx(input_dir=input_dir, work_dir=work_dir, out_dir=out_dir, case_id=str(case_obj.get('case_id') or case_obj.get('id') or 'unknown'), rq=rq, records=records, provenance=provenance)
    decomposer = _aux_inspectctxr2_c1_Decomposer(ctx)
    decomposer.build_subquestions()
    decomposer.build_stages()
    _aux_inspectctxr2_c1_Aligner(ctx).align()
    _aux_inspectctxr2_c1_ConflictScanner(ctx).scan()
    _aux_inspectctxr2_c1_GapAnalyzer(ctx).analyze()
    writer = _aux_inspectctxr2_c1_ArtifactWriter(ctx)
    writer.write_csvs()
    writer.write_provenance()
    audit = _aux_inspectctxr2_c1_ReportBuilder(ctx).build()
    (work_dir / 'deep_research_audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return audit

def check_result(result_path: Path, input_dir: Path) -> dict[str, Any]:
    ctx = _aux_inspectctxr2_c2_CheckCtx(result_path=result_path, input_dir=input_dir)
    verifier = _aux_inspectctxr2_c2_ResultVerifier(ctx)
    early = verifier.load_result()
    if early is not None:
        return early
    verifier.load_case()
    verifier.verify_contract()
    verifier.verify_quotes()
    return verifier.build()

def run_selftest() -> int:
    with tempfile.TemporaryDirectory(prefix='dr_auditor_st_') as td:
        tp = Path(td)
        ctx = _aux_inspectctxr2_c2_SelftestCtx(root=tp, input_dir=tp / 'in', work_dir=tp / 'work', out_dir=tp / 'out')
        runner = _aux_inspectctxr2_c2_SelftestRunner(ctx)
        runner.seed_inputs()
        runner.run_audit()
        runner.evaluate()
        return runner.report()

def main(argv: list[str] | None=None) -> int:
    ap = argparse.ArgumentParser(description='Deterministic deep research orchestration auditor')
    sub = ap.add_subparsers(dest='subcmd')
    p_aud = sub.add_parser('audit')
    p_aud.add_argument('--input', type=Path, required=True)
    p_aud.add_argument('--work', type=Path, required=True)
    p_aud.add_argument('--out', type=Path, required=True)
    p_chk = sub.add_parser('check')
    p_chk.add_argument('--result', type=Path, required=True)
    p_chk.add_argument('--input', type=Path, required=True)
    sub.add_parser('selftest')
    args = ap.parse_args(argv)
    ctx = _aux_inspectctxr2_c2_CliCtx(args=args)
    runner = _aux_inspectctxr2_c2_CliRunner(ctx)
    dispatch = {'selftest': lambda : run_selftest(), 'audit': runner.run_audit_cmd, 'check': runner.run_check_cmd}
    handler = dispatch.get(args.subcmd)
    if handler is not None:
        return handler()
    ap.print_help()
    return 0
from dataclasses import dataclass, field

class _aux_inspectctxr2_c0_HashStage:

    def __init__(self, path: Path) -> None:
        self.path = path
        self.digest = hashlib.sha256()

    def feed(self) -> '_aux_inspectctxr2_c0_HashStage':
        with self.path.open('rb') as fh:
            for chunk in iter(lambda : fh.read(65536), b''):
                self.digest.update(chunk)
        return self

    def hexdigest(self) -> str:
        return self.digest.hexdigest()

class _aux_inspectctxr2_c0_PdfExtractor:

    def __init__(self, pdf_path: Path) -> None:
        self.pdf_path = pdf_path

    def via_fitz(self) -> str:
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                import fitz
            doc = fitz.open(str(self.pdf_path))
            txt = '\n\n'.join(((pg.get_text('text') or '').strip() for pg in doc))
            doc.close()
            return txt if len(txt.strip()) >= 30 else ''
        except Exception:
            return ''

    def via_pypdf(self) -> str:
        try:
            import pypdf
            reader = pypdf.PdfReader(str(self.pdf_path))
            return '\n\n'.join(((pg.extract_text() or '').strip() for pg in reader.pages))
        except Exception:
            return ''

    def via_cli(self) -> str:
        if not shutil.which('pdftotext'):
            return ''
        proc = subprocess.run(['pdftotext', str(self.pdf_path), '-'], capture_output=True, text=True, timeout=30)
        return proc.stdout if proc.returncode == 0 else ''

    def extract(self) -> str:
        stages = (self.via_fitz, self.via_pypdf, self.via_cli)
        return next((out for out in (stage() for stage in stages) if out), '')

class _aux_inspectctxr2_c0_QuoteStage:
    _QUANT_RE = re.compile('\\b(?:p\\s*[<=>]|%|CI\\b|mS/cm|mg/L|HbA1c|OR\\s*=|HR\\s*=)\\b', re.I)

    def __init__(self, title: str, abstract: str, body: str) -> None:
        self.title = title
        self.abstract = abstract
        self.body = body

    def _sentences(self, txt: str) -> list[str]:
        return [s.strip() for s in re.split('(?<=[.!?。！？])\\s+', _norm_ws(txt)) if len(s.strip()) >= 20]

    def _is_signal(self, s: str) -> bool:
        return bool(POS_RE.search(s) or NEG_RE.search(s) or self._QUANT_RE.search(s))

    def _pick(self, field_name: str, txt: str) -> tuple[str, str] | None:
        if not txt.strip():
            return None
        sents = self._sentences(txt)
        if not sents:
            return None
        chosen = next((s for s in sents if self._is_signal(s)), sents[0])
        return (chosen[:280], field_name)

    def run(self) -> tuple[str, str]:
        fields = (('abstract', self.abstract), ('text', self.body))
        for (field_name, txt) in fields:
            picked = self._pick(field_name, txt)
            if picked is not None:
                return picked
        return (_norm_ws(self.title)[:280], 'title_fallback')

class _aux_inspectctxr2_c0_RecordBuilder:

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    def _year(self, raw: dict[str, Any], comb: str) -> int | None:
        yr_raw = raw.get('year') or raw.get('pubYear')
        if yr_raw is not None and YEAR_RE.search(str(yr_raw)):
            return int(YEAR_RE.search(str(yr_raw)).group(1))
        if YEAR_RE.search(comb[:500]):
            return int(YEAR_RE.search(comb[:500]).group(1))
        return None

    def _retracted(self, raw: dict[str, Any], comb: str) -> bool:
        return bool(raw.get('retracted') is True or RETRACT_RE.search(str(raw.get('status') or '') + ' ' + comb[:400]))

    def add(self, raw: dict[str, Any], src_file: str, idx: int) -> None:
        title = _norm_ws(raw.get('title') or raw.get('name') or '')
        abstract = _norm_ws(raw.get('abstract') or raw.get('abstractText') or raw.get('summary') or '')
        body = _norm_ws(raw.get('full_text') or raw.get('text') or raw.get('body') or raw.get('snippets') or '')
        comb = '\n'.join((x for x in (title, abstract, body) if x))
        if not comb:
            return
        rid = str(raw.get('source_id') or raw.get('record_id') or raw.get('id') or f'S{idx:02d}')
        (quote, q_field) = _effect_quote(title, abstract, body)
        self.records.append({'source_id': rid, 'source_file': src_file, 'title': title, 'abstract': abstract[:1800], 'body': body[:8000], 'combined': comb[:10000], 'year': self._year(raw, comb), 'doi': _norm_ws(raw.get('doi') or raw.get('DOI') or ''), 'venue': _norm_ws(raw.get('venue') or raw.get('journal') or ''), 'retracted': self._retracted(raw, comb), 'direction': _detect_direction(abstract or body or title), 'quote': quote, 'quote_field': q_field, 'title_only': q_field == 'title_fallback'})

class _aux_inspectctxr2_c0_InputLoader:
    _CASE_RECORD_KEYS = ('records', 'sources', 'papers', 'documents', 'literature', 'items')
    _JSON_RECORD_KEYS = ('records', 'sources', 'papers', 'documents', 'items', 'results')
    _SINGLE_RECORD_KEYS = ('title', 'abstract', 'text')

    def __init__(self, input_dir: Path) -> None:
        self.input_dir = input_dir
        self.case_obj: dict[str, Any] = {}
        self.task_md = ''
        self.builder = _aux_inspectctxr2_c0_RecordBuilder()
        self.provenance: list[dict[str, Any]] = []
        self.corpus_chunks: list[str] = []

    def _add(self, raw: dict[str, Any], src_file: str) -> None:
        self.builder.add(raw, src_file, len(self.builder.records) + 1)

    def _load_case_json(self) -> None:
        cp = self.input_dir / 'case.json'
        if not cp.is_file():
            return
        try:
            loaded = json.loads(cp.read_text(encoding='utf-8-sig'))
            if isinstance(loaded, dict):
                self.case_obj = loaded
        except Exception:
            pass

    def _load_task_md(self) -> None:
        tp = self.input_dir / 'task.md'
        if not tp.is_file():
            return
        self.task_md = tp.read_text(encoding='utf-8-sig', errors='replace')
        self.corpus_chunks.append(self.task_md)

    def _ingest_case_records(self) -> None:
        for rk in self._CASE_RECORD_KEYS:
            rv = self.case_obj.get(rk)
            if isinstance(rv, list):
                for item in rv:
                    if isinstance(item, dict):
                        self._add(item, 'case.json')

    def _ingest_json(self, p: Path, rel: str) -> None:
        txt = p.read_text(encoding='utf-8-sig', errors='replace')
        self.corpus_chunks.append(txt)
        try:
            obj = json.loads(txt)
        except Exception:
            return
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict):
                    self._add(item, rel)
            return
        if not isinstance(obj, dict):
            return
        found = False
        for rk in self._JSON_RECORD_KEYS:
            if isinstance(obj.get(rk), list):
                for item in obj[rk]:
                    if isinstance(item, dict):
                        self._add(item, rel)
                found = True
                break
        if not found and any((k in obj for k in self._SINGLE_RECORD_KEYS)):
            self._add(obj, rel)

    def _ingest_table(self, p: Path, rel: str, ext: str) -> None:
        txt = p.read_text(encoding='utf-8-sig', errors='replace')
        self.corpus_chunks.append(txt)
        delimiter = '\t' if ext == '.tsv' else ','
        for row in csv.DictReader(txt.splitlines(), delimiter=delimiter):
            self._add({str(k).strip().lower(): v for (k, v) in row.items() if k}, rel)

    def _ingest_text(self, p: Path, rel: str) -> None:
        txt = p.read_text(encoding='utf-8-sig', errors='replace')
        self.corpus_chunks.append(txt)
        if not txt.strip():
            return
        m_t = re.search('(?im)^(?:#\\s+(.+)|title\\s*:\\s*(.+))$', txt)
        title = (m_t.group(1) or m_t.group(2)).strip() if m_t else p.stem
        self._add({'source_id': p.stem, 'title': title, 'text': txt}, rel)

    def _ingest_pdf(self, p: Path, rel: str) -> None:
        txt = _extract_pdf_text(p)
        if txt:
            self.corpus_chunks.append(txt)
        first = txt.splitlines()[0].strip()[:180] if txt.strip() else p.stem
        self._add({'source_id': p.stem, 'title': first, 'text': txt}, rel)

    def _ingest_file(self, p: Path) -> None:
        rel = p.relative_to(self.input_dir).as_posix()
        self.provenance.append({'rel': rel, 'bytes': p.stat().st_size, 'sha256': _sha256_file(p)[:16]})
        if p.name in {'case.json', 'task.md'}:
            if p.name == 'case.json':
                self.corpus_chunks.append(p.read_text(encoding='utf-8-sig', errors='replace'))
            return
        ext = p.suffix.lower()
        dispatch = {'.json': lambda : self._ingest_json(p, rel), '.csv': lambda : self._ingest_table(p, rel, ext), '.tsv': lambda : self._ingest_table(p, rel, ext), '.md': lambda : self._ingest_text(p, rel), '.txt': lambda : self._ingest_text(p, rel), '.pdf': lambda : self._ingest_pdf(p, rel)}
        handler = dispatch.get(ext)
        if handler is not None:
            handler()

    def _walk_files(self) -> None:
        for p in sorted(self.input_dir.rglob('*')):
            if not p.is_file() or '__pycache__' in p.parts:
                continue
            self._ingest_file(p)

    def _research_question(self) -> str:
        rq = _norm_ws(self.case_obj.get('research_question') or self.case_obj.get('question') or self.case_obj.get('topic') or self.case_obj.get('task_instruction') or '')
        if rq or not self.task_md.strip():
            return rq
        for ln in self.task_md.splitlines():
            lc = ln.strip().lstrip('# ').strip()
            if len(lc) >= 12:
                return lc
        return rq

    def run(self) -> tuple[dict[str, Any], str, list[dict[str, Any]], list[dict[str, Any]], str]:
        self._load_case_json()
        self._load_task_md()
        self._ingest_case_records()
        self._walk_files()
        return (self.case_obj, self._research_question(), self.builder.records, self.provenance, '\n\n'.join(self.corpus_chunks))

@dataclass
class _aux_inspectctxr2_c1_AuditCtx:
    input_dir: Path
    work_dir: Path
    out_dir: Path
    case_id: str = 'unknown'
    rq: str = ''
    records: list[dict[str, Any]] = field(default_factory=list)
    provenance: Any = None
    subquestions: list[dict[str, Any]] = field(default_factory=list)
    stages: list[dict[str, Any]] = field(default_factory=list)
    record_alignment: list[dict[str, Any]] = field(default_factory=list)
    sq_buckets: dict[str, list[dict[str, Any]]] = field(default_factory=lambda : defaultdict(list))
    retracted_ids: list[str] = field(default_factory=list)
    unscreened_ids: list[str] = field(default_factory=list)
    valid_recs: list[dict[str, Any]] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    conflict_audit: dict[str, Any] = field(default_factory=dict)
    research_gaps: list[dict[str, Any]] = field(default_factory=list)

class _aux_inspectctxr2_c1_Decomposer:

    def __init__(self, ctx: _aux_inspectctxr2_c1_AuditCtx) -> None:
        self.ctx = ctx

    def build_subquestions(self) -> None:
        ctx = self.ctx
        corpus = ctx.rq + ' ' + ' '.join((r['title'] for r in ctx.records[:10]))
        ctx.subquestions = [{'sq_id': f'SQ{len(ctx.subquestions) + 1}', 'facet': fid, 'description': label, 'depends_on': [d for d in deps if int(d[2:]) <= len(ctx.subquestions)], 'query_terms': sorted(list(_keywords(ctx.rq + ' ' + label)))[:8], 'stop_condition': 'All supplied local corpus records screened; no external network search performed.'} for (idx, (fid, label, deps, pat)) in enumerate(FACET_DEFS, 1) if idx == 1 or pat.search(corpus)]

    def build_stages(self) -> None:
        ctx = self.ctx
        placed: set[str] = set()
        rem = list(ctx.subquestions)
        st_idx = 0
        while rem:
            ready = [sq for sq in rem if all((d in placed for d in sq['depends_on']))] or [rem[0]]
            ctx.stages.append({'stage': st_idx, 'parallel_subquestions': [sq['sq_id'] for sq in ready]})
            placed.update((sq['sq_id'] for sq in ready))
            rem = [sq for sq in rem if sq['sq_id'] not in placed]
            st_idx += 1

class _aux_inspectctxr2_c1_Aligner:

    def __init__(self, ctx: _aux_inspectctxr2_c1_AuditCtx) -> None:
        self.ctx = ctx

    def _facet_bonus(self, facet: str, combined: str) -> int:
        return sum((2 for (fid, _, _, pat) in FACET_DEFS if fid == facet and pat.search(combined)))

    def _score_record(self, rec: dict[str, Any]) -> tuple[list[tuple[int, str]], list[str]]:
        t_kw = _keywords(rec['title'])
        a_kw = _keywords(rec['abstract'])
        b_kw = _keywords(rec['body'])
        scores: list[tuple[int, str]] = []
        matched: list[str] = []
        for sq in self.ctx.subquestions:
            q_kw = set(sq['query_terms'])
            sc = 3 * len(t_kw & q_kw) + 2 * len(a_kw & q_kw) + len(b_kw & q_kw)
            sc += self._facet_bonus(sq['facet'], rec['combined'])
            if sc > 0:
                scores.append((sc, sq['sq_id']))
                matched.append(sq['sq_id'])
        scores.sort(key=lambda x: (-x[0], x[1]))
        return (scores, matched)

    def _quarantine(self, rec: dict[str, Any]) -> dict[str, Any]:
        self.ctx.retracted_ids.append(rec['source_id'])
        return {'source_id': rec['source_id'], 'source_file': rec['source_file'], 'decision': 'exclude_retracted', 'matched_subquestions': [], 'assigned_sq': None, 'direction': rec['direction'], 'support_level': 'retracted_quarantined', 'locator': f"{rec['source_file']}:{rec['quote_field']}", 'quote': rec['quote']}

    def align(self) -> None:
        ctx = self.ctx
        for rec in ctx.records:
            if rec['retracted']:
                ctx.record_alignment.append(self._quarantine(rec))
                continue
            (scores, matched) = self._score_record(rec)
            assigned = scores[0][1] if scores else None
            if assigned is None:
                ctx.unscreened_ids.append(rec['source_id'])
            else:
                ctx.sq_buckets[assigned].append(rec)
            ctx.record_alignment.append({'source_id': rec['source_id'], 'source_file': rec['source_file'], 'decision': 'include' if assigned else 'unmatched', 'matched_subquestions': matched, 'assigned_sq': assigned, 'direction': rec['direction'], 'support_level': 'partial' if rec['title_only'] else 'supported', 'locator': f"{rec['source_file']}:{rec['quote_field']}", 'quote': rec['quote']})

class _aux_inspectctxr2_c1_ConflictScanner:

    def __init__(self, ctx: _aux_inspectctxr2_c1_AuditCtx) -> None:
        self.ctx = ctx

    @staticmethod
    def _is_opposite(dset: set[str]) -> bool:
        return dset == {'favours', 'no_difference'} or ('favours' in dset and 'mixed' in dset)

    def scan(self) -> None:
        ctx = self.ctx
        ctx.valid_recs = [r for r in ctx.records if not r['retracted']]
        pairs_compared = 0
        opposite_dir = 0
        skipped_title_only = 0
        for i in range(len(ctx.valid_recs)):
            for j in range(i + 1, len(ctx.valid_recs)):
                (r1, r2) = (ctx.valid_recs[i], ctx.valid_recs[j])
                pairs_compared += 1
                if not self._is_opposite({r1['direction'], r2['direction']}):
                    continue
                opposite_dir += 1
                if r1['title_only'] or r2['title_only']:
                    skipped_title_only += 1
                    continue
                shared = sorted(_keywords(r1['combined']) & _keywords(r2['combined']))
                if shared:
                    ctx.conflicts.append({'pair': [r1['source_id'], r2['source_id']], 'shared_terms': shared[:6], 'source_a': {'source_id': r1['source_id'], 'direction': r1['direction'], 'locator': f"{r1['source_file']}:{r1['quote_field']}", 'quote': r1['quote']}, 'source_b': {'source_id': r2['source_id'], 'direction': r2['direction'], 'locator': f"{r2['source_file']}:{r2['quote_field']}", 'quote': r2['quote']}, 'resolution_note': 'Both sides reported verbatim without picking a winner; evaluate methodological/condition moderators.'})
        ctx.conflict_audit = {'pairs_compared': pairs_compared, 'opposite_direction_pairs': opposite_dir, 'skipped_title_only_pairs': skipped_title_only, 'conflicts_reported': len(ctx.conflicts)}

class _aux_inspectctxr2_c1_GapAnalyzer:

    def __init__(self, ctx: _aux_inspectctxr2_c1_AuditCtx) -> None:
        self.ctx = ctx

    def analyze(self) -> None:
        ctx = self.ctx
        for sq in ctx.subquestions:
            assigned_list = ctx.sq_buckets.get(sq['sq_id'], [])
            if len(assigned_list) == 0:
                ctx.research_gaps.append({'type': 'no_evidence', 'sq_id': sq['sq_id'], 'facet': sq['facet'], 'basis': 'Zero non-retracted local corpus records assigned to this sub-question (batch-internal coverage gap, not global absence claim).'})
            elif len(assigned_list) == 1:
                ctx.research_gaps.append({'type': 'single_source', 'sq_id': sq['sq_id'], 'facet': sq['facet'], 'basis': f"Only 1 source ({assigned_list[0]['source_id']}) supports this sub-question in the local batch."})
        undated = [r['source_id'] for r in ctx.records if r['year'] is None]
        if undated:
            ctx.research_gaps.append({'type': 'metadata_incomplete', 'basis': f'{len(undated)} record(s) missing publication year: {undated[:6]}.'})

class _aux_inspectctxr2_c1_ArtifactWriter:

    def __init__(self, ctx: _aux_inspectctxr2_c1_AuditCtx) -> None:
        self.ctx = ctx

    def write_csvs(self) -> None:
        ctx = self.ctx
        with (ctx.out_dir / 'synthesis_matrix.csv').open('w', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=['sq_id', 'source_id', 'source_file', 'direction', 'support_level', 'locator', 'quote'])
            w.writeheader()
            for row in ctx.record_alignment:
                if row['assigned_sq']:
                    w.writerow({'sq_id': row['assigned_sq'], 'source_id': row['source_id'], 'source_file': row['source_file'], 'direction': row['direction'], 'support_level': row['support_level'], 'locator': row['locator'], 'quote': row['quote']})
        with (ctx.out_dir / 'screening_log.csv').open('w', encoding='utf-8', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=['source_id', 'source_file', 'decision', 'assigned_sq', 'direction', 'support_level', 'locator'])
            w.writeheader()
            for row in ctx.record_alignment:
                w.writerow({k: row.get(k, '') for k in ('source_id', 'source_file', 'decision', 'assigned_sq', 'direction', 'support_level', 'locator')})

    def write_provenance(self) -> None:
        ctx = self.ctx
        (ctx.out_dir / 'provenance.json').write_text(json.dumps({'produced_by': 'inspect_ctx.py', 'network_used': False, 'inputs': ctx.provenance}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

class _aux_inspectctxr2_c1_ReportBuilder:

    def __init__(self, ctx: _aux_inspectctxr2_c1_AuditCtx) -> None:
        self.ctx = ctx

    def build(self) -> dict[str, Any]:
        ctx = self.ctx
        return {'produced_by': 'inspect_ctx.py:audit', 'case_id': ctx.case_id, 'network_used': False, 'research_question': ctx.rq, 'counts': {'records_total': len(ctx.records), 'valid_records': len(ctx.valid_recs), 'retracted_quarantined': len(ctx.retracted_ids), 'unscreened_records': len(ctx.unscreened_ids), 'subquestions': len(ctx.subquestions), 'conflicts_reported': len(ctx.conflicts), 'research_gaps': len(ctx.research_gaps)}, 'question_decomposition': ctx.subquestions, 'retrieval_plan': {'network_used': False, 'execution_stages': ctx.stages}, 'record_alignment': ctx.record_alignment, 'conflicts': ctx.conflicts, 'conflict_audit': ctx.conflict_audit, 'research_gaps': ctx.research_gaps, 'retracted_ids': ctx.retracted_ids, 'artifacts_written': ['synthesis_matrix.csv', 'screening_log.csv', 'provenance.json']}

@dataclass
class _aux_inspectctxr2_c2_CheckCtx:
    result_path: Path
    input_dir: Path
    errors: list[str] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    res: dict[str, Any] = field(default_factory=dict)
    case_obj: dict[str, Any] = field(default_factory=dict)
    corpus: str = ''
    q_checked: int = 0
    q_ok: int = 0

    def record(self, name: str, ok: bool, detail: str='') -> None:
        self.checks.append({'check': name, 'pass': bool(ok), 'detail': detail})
        if not ok:
            self.errors.append(f'{name}: {detail}')

class _aux_inspectctxr2_c2_ResultVerifier:

    def __init__(self, ctx: _aux_inspectctxr2_c2_CheckCtx) -> None:
        self.ctx = ctx

    def load_result(self) -> dict[str, Any] | None:
        if not self.ctx.result_path.is_file():
            return {'ok': False, 'errors': ['result.json missing'], 'checks': []}
        try:
            self.ctx.res = json.loads(self.ctx.result_path.read_text(encoding='utf-8-sig'))
        except Exception as exc:
            return {'ok': False, 'errors': [f'json parse error: {exc}'], 'checks': []}
        return None

    def load_case(self) -> None:
        (case_obj, _, _, _, corpus) = _load_input(self.ctx.input_dir)
        self.ctx.case_obj = case_obj
        self.ctx.corpus = corpus

    def verify_contract(self) -> None:
        ctx = self.ctx
        res = ctx.res
        oc = ctx.case_obj.get('output_contract')
        keys = list(oc.keys()) if isinstance(oc, dict) else []
        ctx.record('case_id_match', not ctx.case_obj.get('case_id') or res.get('case_id') == ctx.case_obj.get('case_id'), str(res.get('case_id')))
        missing = [k for k in keys if k not in res]
        empty = [k for k in keys if res.get(k) in (None, '', [], {})]
        ctx.record('contract_keys_present', not missing, ','.join(missing))
        ctx.record('contract_keys_non_empty', not empty, ','.join(empty))
        raw_dump = json.dumps(res, ensure_ascii=False)
        ctx.record('no_placeholders', STRICT_PLACEHOLDER_RE.search(raw_dump) is None, 'clean')

    def verify_quotes(self) -> None:
        ctx = self.ctx
        corpus_norm = _norm_ws(ctx.corpus)
        quotes = [item['quote'].strip() for item in ctx.res.get('evidence') or [] if isinstance(item, dict) and isinstance(item.get('quote'), str) and item['quote'].strip()]
        ctx.q_checked = len(quotes)
        verified = [q for q in quotes if _norm_ws(q) in corpus_norm]
        ctx.q_ok = len(verified)
        bad_q = [q[:70] for q in quotes if _norm_ws(q) not in corpus_norm]
        detail = f'{ctx.q_ok}/{ctx.q_checked} verified' if not bad_q else f'bad={bad_q[:3]}'
        ctx.record('quotes_verbatim', not bad_q, detail)

    def build(self) -> dict[str, Any]:
        ctx = self.ctx
        return {'ok': not ctx.errors, 'errors': ctx.errors, 'checks': ctx.checks, 'quotes_checked': ctx.q_checked, 'quotes_verified': ctx.q_ok}

@dataclass
class _aux_inspectctxr2_c2_SelftestCtx:
    root: Path
    input_dir: Path
    work_dir: Path
    out_dir: Path
    audit: dict[str, Any] = field(default_factory=dict)
    checks: dict[str, bool] = field(default_factory=dict)

class _aux_inspectctxr2_c2_SelftestRunner:

    def __init__(self, ctx: _aux_inspectctxr2_c2_SelftestCtx) -> None:
        self.ctx = ctx

    def seed_inputs(self) -> None:
        ctx = self.ctx
        ctx.input_dir.mkdir()
        (ctx.input_dir / 'case.json').write_text(json.dumps({'case_id': 'ST-DR-01', 'research_question': 'Does intermittent fasting improve HbA1c and insulin resistance mechanisms compared to standard caloric restriction in adults with type 2 diabetes?', 'output_contract': {'question_decomposition': 'DAG', 'synthesis': 'Synthesis'}}), encoding='utf-8')
        (ctx.input_dir / 'src1_trial.md').write_text('# Randomized Trial of Intermittent Fasting vs Caloric Restriction\nYear: 2024\n\nIntermittent fasting significantly improved HbA1c (-0.8%, p = 0.004) in adults with type 2 diabetes compared with control.\n', encoding='utf-8')
        (ctx.input_dir / 'src2_null.json').write_text(json.dumps({'source_id': 'S2', 'year': 2023, 'title': '12-Month Fasting Trial in Type 2 Diabetes', 'abstract': 'Intermittent fasting showed no significant difference in HbA1c versus caloric restriction in adults with type 2 diabetes (p = 0.62).'}), encoding='utf-8')
        (ctx.input_dir / 'src3_retracted.json').write_text(json.dumps({'source_id': 'S3', 'year': 2021, 'retracted': True, 'title': 'Retracted Fasting Cure Claim', 'abstract': 'RETRACTED: Claimed complete reversal of diabetes.'}), encoding='utf-8')

    def run_audit(self) -> None:
        ctx = self.ctx
        ctx.audit = run_audit(ctx.input_dir, ctx.work_dir, ctx.out_dir)

    def evaluate(self) -> None:
        ctx = self.ctx
        aud = ctx.audit
        outd = ctx.out_dir
        ctx.checks = {'three_records_loaded': aud['counts']['records_total'] == 3, 'retracted_quarantined': aud['counts']['retracted_quarantined'] == 1 and 'S3' in aud['retracted_ids'], 'dag_subquestions_built': aud['counts']['subquestions'] >= 3 and len(aud['retrieval_plan']['execution_stages']) >= 2, 'conflict_detected_S1_S2': aud['counts']['conflicts_reported'] >= 1, 'research_gaps_classified': aud['counts']['research_gaps'] >= 1, 'network_false': aud['network_used'] is False, 'artifacts_written': (outd / 'synthesis_matrix.csv').is_file() and (outd / 'screening_log.csv').is_file() and (outd / 'provenance.json').is_file()}

    def report(self) -> int:
        ctx = self.ctx
        ok = all(ctx.checks.values())
        print(json.dumps({'ok': ok, 'checks': ctx.checks, 'counts': ctx.audit['counts']}, ensure_ascii=False, indent=2))
        return 0 if ok else 1

@dataclass
class _aux_inspectctxr2_c2_CliCtx:
    args: Any
    audit: dict[str, Any] = field(default_factory=dict)

class _aux_inspectctxr2_c2_CliRunner:

    def __init__(self, ctx: _aux_inspectctxr2_c2_CliCtx) -> None:
        self.ctx = ctx

    def run_audit_cmd(self) -> int:
        ctx = self.ctx
        args = ctx.args
        aud = run_audit(args.input, args.work, args.out)
        ctx.audit = aud
        compact = {'produced_by': aud['produced_by'], 'case_id': aud['case_id'], 'network_used': aud['network_used'], 'counts': aud['counts'], 'subquestion_ids': [sq['sq_id'] for sq in aud['question_decomposition']], 'execution_stages': aud['retrieval_plan']['execution_stages'], 'retracted_ids': aud['retracted_ids'], 'work_file': str(args.work / 'deep_research_audit.json'), 'artifacts_written': aud['artifacts_written']}
        print(json.dumps(compact, ensure_ascii=False, indent=2))
        return 0

    def run_check_cmd(self) -> int:
        args = self.ctx.args
        print(json.dumps(check_result(args.result, args.input), ensure_ascii=False, indent=2))
        return 0

def _aux_inspectctxr2_c0_norm_ctx(s: Any) -> str:
    return re.sub('\\s+', ' ', str(s if s is not None else '').strip())
if __name__ == '__main__':
    raise SystemExit(main())
