"""Companion artifact writer for the deep-research skill (Python standard library only).

Given the payload produced by launcher_stage.py, writes six human-reviewable files next
to result.json and returns the registration list stored in result["artifacts"]:

  research_report.md   human-readable synthesis report
  synthesis_matrix.csv one row per sub-question x source evidence binding
  screening_log.csv    one row per supplied record with the screening decision
  prisma_flow.svg      PRISMA-style count flow for the supplied corpus
  provenance.json      sha256 digests for records, quotes and the case id
  validation.json      the verification / self_check / gates / validator_verdict block

No timestamps are written, so repeated runs over the same input are byte-identical.
"""
from __future__ import annotations
import csv
import hashlib
import io
import json
import os

def _csv_text(header, rows):
    return _aux_draftflowr2_c0_CsvWriter(_aux_draftflowr2_c0_CsvCtx(header=header, rows=rows)).emit()

def _join(value):
    if isinstance(value, (list, tuple)):
        return '; '.join((str(item) for item in value))
    return '' if value is None else str(value)

def _quote(value):
    return ('' if value is None else str(value)).replace('\r', ' ').replace('\n', ' ')

def render_synthesis_csv(payload):
    ctx = _aux_draftflowr2_c0_SynthesisRows(payload).build()
    return _aux_draftflowr2_c0_CsvWriter(ctx).emit()

def render_screening_csv(payload):
    ctx = _aux_draftflowr2_c0_ScreeningRows(payload).build()
    return _aux_draftflowr2_c0_CsvWriter(ctx).emit()

def render_prisma_svg(payload):
    return _aux_draftflowr2_c0_PrismaRenderer(payload).render()

def render_report(payload):
    return _aux_draftflowr2_c0_ReportBuilder(payload).render()

def render_provenance(payload):
    ctx = _aux_draftflowr2_c1_ProvenanceCtx(payload=payload)
    ctx._aux_draftflowr2_c1_group_rows()
    ctx._aux_draftflowr2_c1_build_sources()
    return ctx._aux_draftflowr2_c1_document()

def render_validation(payload):
    return _aux_draftflowr2_c1_ValidationCtx(payload=payload)._aux_draftflowr2_c1_document()

def write_artifacts(payload, out_dir):
    """Write the companion files into out_dir and return the result["artifacts"] registry."""
    ctx = _aux_draftflowr2_c1_ArtifactCtx(payload=payload, out_dir=out_dir)
    ctx._aux_draftflowr2_c1_collect()
    ctx._aux_draftflowr2_c1_write_all()
    return ctx.registry
from dataclasses import dataclass, field
from pathlib import Path

@dataclass
class _aux_draftflowr2_c0_CsvCtx:
    header: list = field(default_factory=list)
    rows: list = field(default_factory=list)

@dataclass
class _aux_draftflowr2_c0_PrismaCtx:
    stages: list = field(default_factory=list)
    positions: list = field(default_factory=list)
    width: int = 760
    height: int = 420
    box_w: int = 190
    box_h: int = 62
    parts: list = field(default_factory=list)

@dataclass
class _aux_draftflowr2_c0_ReportCtx:
    result: dict = field(default_factory=dict)
    prisma: dict = field(default_factory=dict)
    decomposition: dict = field(default_factory=dict)
    plan: dict = field(default_factory=dict)
    lines: list = field(default_factory=list)

class _aux_draftflowr2_c0_CsvWriter:

    def __init__(self, ctx):
        self.ctx = ctx

    def emit(self):
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator='\n')
        writer.writerow(self.ctx.header)
        for row in self.ctx.rows:
            writer.writerow(['' if value is None else value for value in row])
        return buffer.getvalue()

class _aux_draftflowr2_c0_SynthesisRows:
    HEADER = ['subquestion_id', 'source_id', 'locator', 'relevance_score', 'coverage_fraction', 'support_level', 'polarity', 'quote_field', 'quote', 'year']

    def __init__(self, payload):
        self.payload = payload

    def build(self):
        rows = (self.payload.get('result') or {}).get('evidence_matrix') or []
        body = [[row.get('subquestion_id'), row.get('source_id'), row.get('locator'), row.get('relevance_score'), row.get('coverage_fraction'), row.get('support_level'), row.get('polarity'), row.get('quote_field'), _quote(row.get('quote')), row.get('year')] for row in rows]
        return _aux_draftflowr2_c0_CsvCtx(header=list(self.HEADER), rows=body)

class _aux_draftflowr2_c0_ScreeningRows:
    HEADER = ['screening_id', 'source_id', 'locator', 'title', 'year', 'doi', 'decision', 'reason', 'criteria_applied', 'duplicate_of', 'matched_subquestions']

    def __init__(self, payload):
        self.payload = payload

    def build(self):
        rows = self.payload.get('screening') or []
        body = [[row.get('screening_id'), row.get('source_id'), row.get('locator'), _quote(row.get('title')), row.get('year'), row.get('doi'), row.get('decision'), _quote(row.get('reason')), _join(row.get('criteria_applied')), row.get('duplicate_of'), _join(row.get('matched_subquestions'))] for row in rows]
        return _aux_draftflowr2_c0_CsvCtx(header=list(self.HEADER), rows=body)

class _aux_draftflowr2_c0_PrismaRenderer:
    STAGE_KEYS = [('Identified', 'n_identified'), ('Duplicates removed', 'n_duplicates'), ('Screened', 'n_screened'), ('Excluded by code', 'n_excluded_by_code'), ('Included', 'n_included'), ('Pending', 'n_pending')]
    POSITIONS = [(30, 40), (280, 40), (530, 40), (30, 180), (280, 180), (530, 180)]
    ARROWS = [((220, 71), (280, 71)), ((470, 71), (530, 71)), ((625, 102), (625, 180)), ((220, 211), (280, 211)), ((470, 211), (530, 211))]

    def __init__(self, payload):
        self.payload = payload

    def build_ctx(self):
        prisma = self.payload.get('prisma') or {}
        stages = [(label, prisma.get(key, 0)) for (label, key) in self.STAGE_KEYS]
        return _aux_draftflowr2_c0_PrismaCtx(stages=stages, positions=list(self.POSITIONS))

    def header_parts(self, ctx):
        return ['<?xml version="1.0" encoding="UTF-8"?>', '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="PRISMA flow for the supplied corpus">' % (ctx.width, ctx.height, ctx.width, ctx.height), '  <rect width="100%" height="100%" fill="#ffffff"/>', '  <text x="30" y="28" font-family="Helvetica, Arial, sans-serif" font-size="18" fill="#1f2937">PRISMA flow (supplied corpus)</text>']

    def box_parts(self, ctx):
        out = []
        for ((label, count), (x, y)) in zip(ctx.stages, ctx.positions):
            out.append('  <rect x="%d" y="%d" width="%d" height="%d" rx="6" fill="#eef2ff" stroke="#4338ca"/>' % (x, y, ctx.box_w, ctx.box_h))
            out.append('  <text x="%d" y="%d" font-family="Helvetica, Arial, sans-serif" font-size="13" fill="#312e81">%s</text>' % (x + 12, y + 24, label))
            out.append('  <text x="%d" y="%d" font-family="Helvetica, Arial, sans-serif" font-size="22" font-weight="bold" fill="#111827">%d</text>' % (x + 12, y + 50, int(count or 0)))
        return out

    def arrow_parts(self):
        return ['  <line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#6b7280" stroke-width="2" marker-end="url(#arrow)"/>' % (x1, y1, x2, y2) for ((x1, y1), (x2, y2)) in self.ARROWS]

    def render(self):
        ctx = self.build_ctx()
        parts = self.header_parts(ctx)
        parts.extend(self.box_parts(ctx))
        parts.extend(self.arrow_parts())
        parts.insert(3, '  <defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#6b7280"/></marker></defs>')
        parts.append('</svg>')
        return '\n'.join(parts) + '\n'

class _aux_draftflowr2_c0_ReportBuilder:

    def __init__(self, payload):
        self.payload = payload

    def build_ctx(self):
        result = self.payload.get('result') or {}
        prisma = self.payload.get('prisma') or {}
        decomposition = result.get('question_decomposition') or {}
        plan = result.get('retrieval_plan') or {}
        return _aux_draftflowr2_c0_ReportCtx(result=result, prisma=prisma, decomposition=decomposition, plan=plan)

    def head_lines(self, ctx):
        order = ', '.join(ctx.plan.get('order') or [])
        return ['# Deep research report', '', '- Case: `%s`' % (self.payload.get('case_id') or 'unknown'), '- Status: `%s`' % (self.payload.get('status') or 'unknown'), '- Network: disabled; conclusions are bounded by the supplied corpus.', '', '## Research question', '', ctx.result.get('research_question') or '_No research question was supplied._', '', '## Declared retrieval plan', '', '- State: `%s`' % (ctx.plan.get('state') or 'declared'), '- Execution order: %s' % order or '- Execution order: —', '', '| Sub-question | Facet | Query | Stop condition |', '|---|---|---|---|']

    def subquestion_lines(self, ctx):
        return ['| %s | %s | %s | %s |' % (sq.get('id'), sq.get('facet'), _quote('; '.join(sq.get('search_queries') or [])), _quote(sq.get('stop_condition'))) for sq in ctx.decomposition.get('subquestions') or []]

    def prisma_lines(self, ctx):
        prisma = ctx.prisma
        return ['', '## Screening (PRISMA)', '', '- Identified: %s' % prisma.get('n_identified', 0), '- Duplicates removed: %s' % prisma.get('n_duplicates', 0), '- Screened: %s' % prisma.get('n_screened', 0), '- Excluded by code: %s' % prisma.get('n_excluded_by_code', 0), '- Included: %s' % prisma.get('n_included', 0), '- Pending: %s' % prisma.get('n_pending', 0), '- Count balance ok: %s' % bool(prisma.get('balance_ok')), '', '## Evidence synthesis', '']

    def synthesis_lines(self, ctx):
        if not ctx.result.get('synthesis'):
            return ['_No sub-question had a citable evidence row._', '']
        out = []
        for item in ctx.result.get('synthesis') or []:
            out.append('### %s' % item.get('subquestion_id'))
            out.append('')
            out.append('- Direction: `%s`; strength: `%s`' % (item.get('direction'), item.get('strength')))
            out.append('- Statement: %s' % _quote(item.get('statement')))
            out.extend(('- `%s` (%s): "%s"' % (cited.get('source_id'), cited.get('locator'), _quote(cited.get('quote'))) for cited in item.get('cited_sources') or []))
            out.append('')
        return out

    def conflict_lines(self, ctx):
        out = ['## Conflicts', '']
        if not ctx.result.get('conflicts'):
            out.extend(['_No opposing direction pair was detected in the supplied corpus._', ''])
            return out
        for (index, conflict) in enumerate(ctx.result.get('conflicts') or [], 1):
            out.append('### Conflict %d' % index)
            out.append('')
            for side in ('supporting', 'opposing'):
                entry = conflict.get(side) or {}
                out.append('- %s `%s` (%s): "%s"' % (side, entry.get('source_id'), entry.get('locator'), _quote(entry.get('quote'))))
            out.append('- Sources distinct: %s' % bool(conflict.get('source_distinct')))
            out.append('')
        return out

    def gap_lines(self, ctx):
        out = ['## Research gaps', '']
        if not ctx.result.get('research_gaps'):
            out.extend(['_No coverage gap was derived from the supplied corpus._', ''])
            return out
        for gap in ctx.result.get('research_gaps') or []:
            out.append('### %s — %s' % (gap.get('subquestion_id'), gap.get('type')))
            out.append('')
            out.append('- Basis: %s' % _quote(gap.get('basis')))
            out.append('- Distinction: %s' % _quote(gap.get('distinction')))
            out.append('- Queries tried: %s' % _quote(_join([query.get('query') for query in gap.get('queries_tried') or []])))
            out.append('- Human confirmation: %s' % _quote(gap.get('human_confirm')))
            out.append('')
        return out

    def tail_lines(self, ctx):
        return [*['- %s' % item for item in ctx.result.get('limitations') or []], '', '## Limitations', '', '## Artifacts', '', '- research_report.md', '- synthesis_matrix.csv', '- screening_log.csv', '- prisma_flow.svg', '- provenance.json', '- validation.json']

    def render(self):
        ctx = self.build_ctx()
        lines = self.head_lines(ctx)
        lines.extend(self.subquestion_lines(ctx))
        lines.extend(self.prisma_lines(ctx))
        lines.extend(self.synthesis_lines(ctx))
        lines.extend(self.conflict_lines(ctx))
        lines.extend(self.gap_lines(ctx))
        lines.extend(self.tail_lines(ctx))
        return '\n'.join(lines) + '\n'

@dataclass
class _aux_draftflowr2_c1_ProvenanceCtx:
    payload: dict
    result: dict = field(default_factory=dict)
    rows_by_source: dict = field(default_factory=dict)
    sources: list = field(default_factory=list)

    def _aux_draftflowr2_c1_group_rows(self):
        self.result = self.payload.get('result') or {}
        for row in self.result.get('evidence_matrix') or []:
            self.rows_by_source.setdefault(row.get('source_id'), []).append(row)
        return self

    def _aux_draftflowr2_c1_quotes_for(self, source_id):
        return [{'subquestion_id': row.get('subquestion_id'), 'quote_sha256': hashlib.sha256((row.get('quote') or '').encode('utf-8')).hexdigest()} for row in self.rows_by_source.get(source_id, [])]

    def _aux_draftflowr2_c1_build_sources(self):
        self.sources = [{'source_id': item.get('source_id'), 'locator': item.get('locator'), 'title_sha256': hashlib.sha256((item.get('title') or '').encode('utf-8')).hexdigest(), 'doi_sha256': hashlib.sha256((item.get('doi') or '').encode('utf-8')).hexdigest(), 'year': item.get('year'), 'screening_decision': item.get('decision'), 'quotes': self._aux_draftflowr2_c1_quotes_for(item.get('source_id'))} for item in self.payload.get('screening') or []]
        return self

    def _aux_draftflowr2_c1_document(self):
        return {'schema': 'provenance/v1', 'case_id': self.payload.get('case_id') or '', 'algorithm': 'sha256', 'sources': self.sources, 'artifacts': ['research_report.md', 'synthesis_matrix.csv', 'screening_log.csv', 'prisma_flow.svg', 'provenance.json', 'validation.json']}

@dataclass
class _aux_draftflowr2_c1_ValidationCtx:
    payload: dict

    def _aux_draftflowr2_c1_document(self):
        return {'schema': 'validation/v1', 'case_id': self.payload.get('case_id') or '', 'status': self.payload.get('status') or '', 'verification': self.payload.get('verification') or {}, 'self_check': self.payload.get('self_check') or [], 'gates': self.payload.get('gates') or [], 'validator_verdict': self.payload.get('validator_verdict') or {}}

@dataclass
class _aux_draftflowr2_c1_ArtifactCtx:
    payload: dict
    out_dir: str
    builders: list = field(default_factory=list)
    registry: list = field(default_factory=list)

    def _aux_draftflowr2_c1_collect(self):
        self.builders = [('research_report.md', 'report', render_report(self.payload)), ('synthesis_matrix.csv', 'table', render_synthesis_csv(self.payload)), ('screening_log.csv', 'table', render_screening_csv(self.payload)), ('prisma_flow.svg', 'figure', render_prisma_svg(self.payload)), ('provenance.json', 'provenance', json.dumps(render_provenance(self.payload), ensure_ascii=False, indent=2) + '\n'), ('validation.json', 'validation', json.dumps(render_validation(self.payload), ensure_ascii=False, indent=2) + '\n')]
        return self

    def _aux_draftflowr2_c1_ensure_dir(self):
        root = Path(self.out_dir)
        if not root.is_dir():
            root.mkdir(parents=True, exist_ok=True)
        return root

    def _aux_draftflowr2_c1_write_all(self):
        root = self._aux_draftflowr2_c1_ensure_dir()
        self.registry = [self._aux_draftflowr2_c1_emit(root, name, kind, content) for (name, kind, content) in self.builders]
        return self

    def _aux_draftflowr2_c1_emit(self, root, name, kind, content):
        path = root / name
        path.write_text(content, encoding='utf-8', newline='\n')
        encoded = content.encode('utf-8')
        return {'name': name, 'kind': kind, 'path': name, 'exists': path.exists(), 'bytes': len(encoded), 'sha256': hashlib.sha256(encoded).hexdigest()}
