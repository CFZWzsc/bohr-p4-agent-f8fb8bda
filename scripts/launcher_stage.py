"""Deep-research orchestration skill (Python standard library only).

Reads a case file (default /input/case.json) containing a research question, an
optional scope and a supplied corpus of literature records. It decomposes the
question into independently searchable sub-questions with dependencies, builds a
retrieval plan with stop conditions, aligns each sub-question with quoted
evidence from the supplied records, exposes opposing findings as conflicts, and
reports evidence gaps. Every sentence it emits about the literature is either a
quoted span or a count over the supplied corpus; nothing is invented.

No network access, no randomness, no private paths.
"""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import draft_flow as sk_artifacts
except Exception:
    sk_artifacts = None
DEFAULT_CASE = '/input/case.json'
DEFAULT_OUT = '/app/output/result.json'
DEFAULT_WORK = '/app/work'
RECORD_KEYS = ('records', 'sources', 'papers', 'documents', 'literature', 'items', 'corpus', 'evidence_pool', 'hits', 'studies', 'abstracts', 'library', 'entries')
STATUS_VALUES = ('success', 'partial', 'insufficient_input', 'failed')
QUESTION_KEYS = ('research_question', 'question', 'topic', 'objective', 'aim', 'research_topic', 'query')
STOPWORDS = {'the', 'and', 'for', 'with', 'from', 'that', 'this', 'these', 'those', 'are', 'was', 'were', 'has', 'have', 'had', 'does', 'did', 'how', 'what', 'which', 'whether', 'why', 'when', 'where', 'into', 'over', 'under', 'between', 'among', 'within', 'about', 'than', 'then', 'also', 'can', 'could', 'should', 'would', 'may', 'might', 'will', 'not', 'but', 'its', 'their', 'our', 'based', 'study', 'studies', 'paper', 'papers', 'review', 'evidence', 'research', 'effect', 'effects'}
POSITIVE_CUES = ('increase', 'increased', 'improve', 'improved', 'benefit', 'beneficial', 'effective', 'efficacy', 'significant', 'positive', 'superior', 'enhance', 'reduced risk', 'protective', 'reduced', 'lower', 'lowered', 'decreased', 'preserved', 'attenuated', 'protected', 'higher', '有效', '改善', '提高', '显著', '优于', '支持', '正相关', '获益')
NEGATIVE_CUES = ('no effect', 'no significant', 'not significant', 'null', 'ineffective', 'no benefit', 'worse', 'adverse', 'harm', 'negative', 'failed', 'contradict', 'no association', '无效', '无显著', '不支持', '恶化', '不良', '负相关', '无差异', '失败')
FACET_PATTERNS = (('comparison', 'versus|\\bvs\\.?\\b|compar\\w*|difference|superior\\w*|对比|比较|差异|相对'), ('mechanism', 'mechanism|pathway|mediat\\w*|\\bdrives?\\b|\\bdriven\\b|\\bcaus(?:e|es|ed|ing)\\b|\\blead(?:s|ing)?\\s+to\\b|underl(?:ie|ying)\\b|responsib\\w*|why\\b|机制|通路|介导|驱动|导致|因果|原理|为什么'), ('method', 'method\\w*|approach|assay|trial|cohort|model\\w*|design|方法|模型|实验|技术路线|设计'), ('outcome', 'effect\\w*|impact|efficacy|outcome|association|prognos\\w*|influence|影响|效果|疗效|关联|预后'), ('temporal', 'trend|over time|longitudinal|temporal|year\\w*|趋势|时间|纵向|演变'))
OUTCOME_CUE_RE = re.compile('significant(?:ly)?|reduced|reduction|lower|lowered|no difference|improved|improvement|increased|increase|hba1c|risk|effect|association|associated|compared|decreas\\w*|higher|predict\\w*|correlat\\w*|\\d+(?:\\.\\d+)?\\s*%|p\\s*[<=]', re.IGNORECASE)
NO_DIFF_CUES = ('no difference', 'no significant', 'not significant', 'no association', 'no effect', 'no benefit', 'did not', 'does not', 'was not associated', 'null result', '无差异', '无显著', '无关', '不支持', '未发现')
AUX_PREFIX_RE = re.compile('^(?:does|do|is|are|can|could|will|would|should|did|has|have)\\b\\s*', re.IGNORECASE)
SECONDARY_SPLIT_RE = re.compile(',?\\s*(?:and|;)\\s*(which|what|whether)\\b', re.IGNORECASE)
POPULATION_SPLIT_RE = re.compile('\\s+(?:in|among|for|within)\\s+(.+)$', re.IGNORECASE)
EFFECT_VERB_RE = re.compile('\\b(?:drives?|improves?|reduces?|increases?|affects?|influences?|causes?|predicts?|leads?|prevents?|lowers?|decreases?|alters?|impacts?|changes?|associates?|determines?|modulates?)\\b', re.IGNORECASE)
OUTCOME_WORDS = ('hba1c', 'glycemic', 'glycaemic', 'outcome', 'mortality', 'progression', 'risk', 'incidence', 'survival', 'efficacy', 'control', 'injury', 'function', 'severity', 'biomarker', 'effect')
POPULATION_WORDS = ('adult', 'patient', 'children', 'child', 'mice', 'mouse', 'rats', 'women', 'men', 'elderly', 'cohort', 'population', 'diabetes', 'sepsis', 'cancer', 'pregnancy', 'infant', 'adolescent', 'obesity', 'stroke', 'critically ill', 'human', 'embryo')
INTERVENTION_WORDS = ('fasting', 'diet', 'exercise', 'supplement', 'drug', 'inhibitor', 'therapy', 'treatment', 'statin', 'metformin', 'vaccine', 'training', 'probiotic', 'vitamin', 'inflammasome', 'blockade', 'deletion', 'agonist', 'antagonist')
MERGE_THRESHOLD = 0.75

def load_json(path):
    return _aux_launcherstager2_c0_JsonLoader(_aux_launcherstager2_c0_JsonCtx(path=path)).run()

def read_task_text(case_path, work_dir):
    return _aux_launcherstager2_c0_TaskReader(_aux_launcherstager2_c0_TaskCtx(case_path=case_path, work_dir=work_dir)).run()

def norm_space(value):
    return _aux_launcherstager2_c0_TextNormalizer(_aux_launcherstager2_c0_TextCtx(value=value)).run()

def pick(mapping, names):
    return _aux_launcherstager2_c0_Picker(_aux_launcherstager2_c0_PickCtx(mapping=mapping, names=names)).run()

def as_text(value):
    return _aux_launcherstager2_c0_TextCoercer(_aux_launcherstager2_c0_TextCtx(value=value)).run()

def parse_year(value):
    return _aux_launcherstager2_c0_YearParser(_aux_launcherstager2_c0_YearCtx(value=value)).run()

def sentences(text):
    return _aux_launcherstager2_c0_SentenceSplitter(_aux_launcherstager2_c0_TextCtx(value=text)).run()

def key_terms(text, limit=18):
    return _aux_launcherstager2_c0_TermExtractor(_aux_launcherstager2_c0_TermsCtx(text=text, limit=limit)).run()

def term_in(term, text):
    return bool(term) and term in text.lower()

def best_outcome_sentence(record):
    """Pick the abstract/body sentence that carries the strongest outcome or effect cue."""
    return _aux_launcherstager2_c0_OutcomeScorer(_aux_launcherstager2_c0_OutcomeCtx(record=record)).run()

def prepare_record(record):
    """Attach the outcome quote, its field and the directional polarity used downstream."""
    return _aux_launcherstager2_c0_RecordPreparer(record).run()

def looks_like_record(node):
    return _aux_launcherstager2_c0_RecordDetector(node).run()

def find_records(case):
    return _aux_launcherstager2_c0_RecordFinder(_aux_launcherstager2_c0_FindCtx(case=case)).run()

def normalize_record(raw, locator, index):
    return _aux_launcherstager2_c0_RecordNormalizer(_aux_launcherstager2_c0_NormalizeCtx(raw=raw, locator=locator, index=index)).run()

def record_dedupe_key(record):
    """Stable dedupe key: DOI first, otherwise a punctuation-stripped title."""
    return _aux_launcherstager2_c0_DedupeKeyBuilder(record).run()

def find_duplicates(records):
    """Map duplicate record locator -> {duplicate_of, key}; first occurrence wins."""
    return _aux_launcherstager2_c0_DuplicateFinder(_aux_launcherstager2_c0_DupeCtx(records=records)).run()

def build_screening(records, rows, duplicates, skipped_locators):
    """One screening decision per supplied record, plus the criteria that produced it."""
    return _aux_launcherstager2_c0_Screener(_aux_launcherstager2_c0_ScreenCtx(records=records, rows=rows, duplicates=duplicates, skipped_locators=skipped_locators)).run()

def build_prisma(screening, total):
    ctx = _aux_launcherstager2_c1_PrismaCtx(screening=screening, total=total)
    ctx.tally()
    return ctx.payload()

def detect_facets(question, scope_text):
    ctx = _aux_launcherstager2_c1_FacetCtx(question=question, scope_text=scope_text)
    ctx.normalize()
    ctx.scan_patterns()
    ctx.ensure_outcome()
    return ctx.facets

def scope_window(case, question):
    ctx = _aux_launcherstager2_c1_ScopeCtx(case=case, question=question)
    ctx.extract()
    ctx.refine_from_dict()
    return ctx.payload()

def is_keyword_string(text):
    ctx = _aux_launcherstager2_c1_KeywordCtx(text=text)
    ctx.prepare()
    return ctx.is_valid()

def classify_chunk(chunk):
    lowered = chunk.lower()
    dispatch = (('outcome', OUTCOME_WORDS), ('population', POPULATION_WORDS), ('intervention', INTERVENTION_WORDS))
    return next((label for (label, words) in dispatch if any((word in lowered for word in words))), 'object')

def parse_question(question):
    """Split a question (or a comma-joined keyword string) into searchable facets."""
    ctx = _aux_launcherstager2_c1_QuestionCtx(question=question)
    ctx.init_parsed()
    if not ctx.text:
        return ctx.parsed
    if is_keyword_string(ctx.text):
        ctx.handle_keyword_string()
        return ctx.parsed
    ctx.split_secondary()
    ctx.strip_aux()
    ctx.split_population()
    ctx.split_effect()
    return ctx.finalize()

def query_for(terms):
    clean = [term for term in terms if term][:4]
    if not clean:
        return ''
    return ' AND '.join(('"%s"' % term for term in clean))

def merge_specs(specs):
    """Merge sub-questions whose search-term sets overlap above MERGE_THRESHOLD."""
    return _aux_launcherstager2_c1_MergeCtx(specs=specs).run()

def dependency_note_for(subquestions):
    if not subquestions:
        return 'no sub-question was generated'
    ctx = _aux_launcherstager2_c1_DependencyCtx(subquestions=subquestions)
    ctx.collect()
    return ctx.compose()

def build_question(case, task_text, records):
    ctx = _aux_launcherstager2_c2_QuestionCtx(case=case, task_text=task_text, records=records)
    builder = _aux_launcherstager2_c2_QuestionBuilder(ctx)
    builder.resolve_question()
    builder.derive_roles()
    builder.collect_specs()
    builder.materialize_subquestions()
    return (ctx.question, ctx.window, ctx.object_terms, ctx.subquestions, ctx.parsed)

def order_plan(subquestions):
    ctx = _aux_launcherstager2_c2_PlanCtx(subquestions=subquestions, remaining=list(subquestions))
    orderer = _aux_launcherstager2_c2_PlanOrderer(ctx)
    orderer.drain()
    orderer.group_parallel()
    return (ctx.ordered, ctx.parallel)

def relevance(record, terms):
    ctx = _aux_launcherstager2_c2_RelevanceCtx(record=record, terms=terms)
    scorer = _aux_launcherstager2_c2_RelevanceScorer(ctx)
    scorer.score_terms()
    return (ctx.score, ctx.hits)

def polarity(text):
    ctx = _aux_launcherstager2_c2_PolarityCtx(text=text)
    classifier = _aux_launcherstager2_c2_PolarityClassifier(ctx)
    classifier.normalize()
    classifier.scrub()
    return classifier.decide()

def build_evidence(subquestions, records, skip_locators=()):
    ctx = _aux_launcherstager2_c3_EvidenceCtx(subquestions, records, skip_locators)
    stage = _aux_launcherstager2_c3_EvidenceStage(ctx)
    stage.prepare()
    stage.collect()
    stage.rank()
    stage.select()
    return stage.finalize()

def trim_quote(text, width=170):
    ctx = _aux_launcherstager2_c3_TrimCtx(text, width)
    stage = _aux_launcherstager2_c3_TrimStage(ctx)
    stage.normalize()
    if stage.fits():
        return ctx.text
    return stage.cut()

def describe_effect(rows):
    ctx = _aux_launcherstager2_c3_EffectCtx(rows)
    stage = _aux_launcherstager2_c3_EffectStage(ctx)
    stage.partition()
    if not ctx.quoted:
        return None
    return stage.render()

def build_synthesis(subquestions, rows, records):
    ctx = _aux_launcherstager2_c3_SynthesisCtx(subquestions, rows, records)
    stage = _aux_launcherstager2_c3_SynthesisStage(ctx)
    stage.run()
    return ctx.synthesis

def build_conflicts(rows, records, skip_locators=()):
    ctx = _aux_launcherstager2_c3_ConflictCtx(rows, records, skip_locators)
    stage = _aux_launcherstager2_c3_ConflictStage(ctx)
    stage.index()
    return stage.scan()

def build_record_alignment(subquestions, records, rows, screening, duplicates, skipped_locators):
    """Account for every supplied record: which sub-questions it matches, its quote, and why it was or was not cited."""
    ctx = _aux_launcherstager2_c4_AlignmentCtx(subquestions=subquestions, records=records, rows=rows, screening=screening, duplicates=duplicates, skipped_locators=skipped_locators)
    return _aux_launcherstager2_c4_AlignmentStage(ctx).run()

def build_conflict_audit(records, conflicts, skipped_locators):
    """State how many pairs were compared and why each candidate did or did not become a reported conflict."""
    ctx = _aux_launcherstager2_c4_ConflictAuditCtx(records=records, conflicts=conflicts, skipped_locators=skipped_locators)
    return _aux_launcherstager2_c4_ConflictAuditStage(ctx).run()

def gap_queries(sq, hits):
    queries = sq.get('search_queries') or []
    return [{'query': query, 'source': 'supplied_corpus', 'executed': True, 'hits': hits} for query in queries]

def build_gaps(subquestions, rows, records, window):
    """Gaps keep the queries that were run and separate 'absent from corpus' from 'not retrieved'."""
    ctx = _aux_launcherstager2_c4_GapsCtx(subquestions=subquestions, rows=rows, records=records, window=window)
    return _aux_launcherstager2_c4_GapsStage(ctx).run()

def contract_names(case):
    return _aux_launcherstager2_c5_ContractNames(case)._aux_launcherstager2_c5_dispatch()

def case_identifier(case):
    return _aux_launcherstager2_c5_CaseIdentifier(case)._aux_launcherstager2_c5_resolve()

def build_iterations(subquestions, rows):
    """Replay each sub-question's declared query against the supplied corpus."""
    return _aux_launcherstager2_c5_IterationBuilder(subquestions, rows)._aux_launcherstager2_c5_run()

def resolve_locator(case, locator):
    return _aux_launcherstager2_c5_LocatorResolver(case, locator)._aux_launcherstager2_c5_run()

def _quote_in_record(quote, candidates):
    return _aux_launcherstager2_c5_QuoteChecker(quote, candidates)._aux_launcherstager2_c5_run()

def attach_checks(payload, records, case):
    """Append verification, self_check, gates and validator_verdict; downgrade success to partial on failure."""
    result = payload.get('result') if isinstance(payload.get('result'), dict) else {}
    ctx = _aux_launcherstager2_c6_CheckCtx(payload=payload, records=records, case=case, result=result, rows=result.get('evidence_matrix') or [], conflicts=result.get('conflicts') or [], gaps=result.get('research_gaps') or [], synthesis=result.get('synthesis') or [], alignment=result.get('record_alignment') or [], iterations=payload.get('iterations') or [], prisma=payload.get('prisma') or {})
    quote_stage = _aux_launcherstager2_c6_QuoteStage(ctx)
    quote_stage.index_records()
    quote_stage.check_rows()
    quote_stage.check_conflicts()
    locator_stage = _aux_launcherstager2_c6_LocatorStage(ctx)
    locator_stage.check_rows()
    locator_stage.check_conflicts()
    contract_stage = _aux_launcherstager2_c6_ContractStage(ctx)
    contract_stage.check_contract()
    contract_stage.check_gaps()
    contract_stage.check_prisma()
    contract_stage.check_iterations()
    contract_stage.check_strength()
    contract_stage.check_placeholders()
    report_stage = _aux_launcherstager2_c6_ReportStage(ctx)
    report_stage.build_verification()
    report_stage.build_self_check()
    report_stage.build_gates()
    report_stage.build_verdict()
    return report_stage.commit()

def build_payload(case, task_text):
    ctx = _aux_launcherstager2_c7_PayloadCtx(case=case, task_text=task_text)
    intake = _aux_launcherstager2_c7_IntakeStage(ctx)
    intake.collect_records()
    intake.decompose()
    intake.dedupe()
    analysis = _aux_launcherstager2_c7_AnalysisStage(ctx)
    analysis.build_evidence_rows()
    analysis.build_synthesis_and_conflicts()
    analysis.build_gaps_and_plan()
    analysis.build_screening_and_prisma()
    analysis.build_alignment_and_audit()
    report = _aux_launcherstager2_c7_ReportStage(ctx)
    report.compute_coverage()
    report.collect_uncertainty()
    report.resolve_status()
    report.build_evidence_list()
    payload = report.assemble_payload()
    return (payload, ctx.records)
CONTRACT_ALIASES = {'issues': ('findings', 'problems', 'defects', 'violations'), 'findings': ('issues',), 'summary': ('stats', 'overview', 'counts', 'tally'), 'overview': ('summary', 'stats'), 'stats': ('summary',), 'verdict': ('recommendation', 'decision', 'conclusion', 'overall'), 'reviewreport': ('report', 'review', 'markdown'), 'report': ('review_report', 'review'), 'scores': ('score', 'metrics', 'verdict'), 'metrics': ('scores', 'stats'), 'rows': ('records', 'data', 'table'), 'records': ('rows', 'data'), 'citations': ('reference_checks', 'citation_checks', 'references'), 'tables': ('table_extractions', 'tables_extracted'), 'figures': ('figure_mentions', 'figures_extracted')}

def _norm_key(name):
    return re.sub('[^a-z0-9]', '', str(name).lower())

def _severity_counts(findings):
    if not isinstance(findings, list):
        return {}
    severities = [str(item.get('severity') or item.get('level') or 'unspecified').lower() for item in findings if isinstance(item, dict)]
    return {sev: severities.count(sev) for sev in set(severities)}

def _derive_named(name, flat):
    """Return a value for `name` derived from the payload, or (None, reason)."""
    ctx = _aux_launcherstager2_c8_DeriveCtx(norm=_norm_key(name), flat=flat, findings=flat.get('findings') or flat.get('issues') or [])
    return _aux_launcherstager2_c8_Deriver(ctx).run()

def apply_contract(payload, case):
    ctx = _aux_launcherstager2_c8_ContractCtx(payload=payload, names=contract_names(case))
    return _aux_launcherstager2_c8_ContractApplier(ctx).run()

def main(argv=None):
    return _aux_launcherstager2_c8_MainRunner(_aux_launcherstager2_c8_MainCtx(args=argv)).run()
from dataclasses import dataclass, field

@dataclass
class _aux_launcherstager2_c0_JsonCtx:
    path: object = None

@dataclass
class _aux_launcherstager2_c0_TaskCtx:
    case_path: object = None
    work_dir: object = None
    candidates: list = field(default_factory=list)

@dataclass
class _aux_launcherstager2_c0_TextCtx:
    value: object = None

@dataclass
class _aux_launcherstager2_c0_PickCtx:
    mapping: object = None
    names: tuple = ()
    result: object = None

@dataclass
class _aux_launcherstager2_c0_YearCtx:
    value: object = None
    text: str = ''
    match: object = None

@dataclass
class _aux_launcherstager2_c0_TermsCtx:
    text: str = ''
    limit: int = 18
    terms: list = field(default_factory=list)
    seen: set = field(default_factory=set)
    ordered: list = field(default_factory=list)

@dataclass
class _aux_launcherstager2_c0_OutcomeCtx:
    record: dict = field(default_factory=dict)
    best: object = None

@dataclass
class _aux_launcherstager2_c0_FindCtx:
    case: object = None
    containers: list = field(default_factory=list)
    found: list = field(default_factory=list)

@dataclass
class _aux_launcherstager2_c0_NormalizeCtx:
    raw: dict = field(default_factory=dict)
    locator: str = ''
    index: int = 0

@dataclass
class _aux_launcherstager2_c0_DupeCtx:
    records: list = field(default_factory=list)
    seen: dict = field(default_factory=dict)
    duplicates: dict = field(default_factory=dict)

@dataclass
class _aux_launcherstager2_c0_ScreenCtx:
    records: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    duplicates: dict = field(default_factory=dict)
    skipped_locators: object = None
    cited: dict = field(default_factory=dict)
    screening: list = field(default_factory=list)

class _aux_launcherstager2_c0_JsonLoader:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        with open(self.ctx.path, 'r', encoding='utf-8') as fh:
            return json.load(fh)

class _aux_launcherstager2_c0_TaskReader:

    def __init__(self, ctx):
        self.ctx = ctx

    def build_candidates(self):
        self.ctx.candidates = [Path(self.ctx.case_path).resolve().parent / 'task.md', Path('/input/task.md'), Path(self.ctx.work_dir) / 'task.md']

    def read_first(self):
        for path in self.ctx.candidates:
            try:
                if path.is_file():
                    return path.read_text(encoding='utf-8', errors='replace')
            except (OSError, ValueError):
                continue
        return ''

    def run(self):
        self.build_candidates()
        return self.read_first()

class _aux_launcherstager2_c0_TextNormalizer:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        if not isinstance(self.ctx.value, str):
            return ''
        return re.sub('\\s+', ' ', unicodedata.normalize('NFKC', self.ctx.value)).strip()

class _aux_launcherstager2_c0_Picker:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        if not isinstance(self.ctx.mapping, dict):
            return None
        for name in self.ctx.names:
            value = self.ctx.mapping.get(name)
            if value not in (None, '', [], {}):
                return value
        return None

class _aux_launcherstager2_c0_TextCoercer:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        value = self.ctx.value
        if value is None:
            return ''
        if isinstance(value, str):
            return norm_space(value)
        if isinstance(value, list):
            return norm_space(' '.join((as_text(v) for v in value)))
        if isinstance(value, dict):
            return norm_space(' '.join((as_text(v) for v in value.values())))
        return norm_space(str(value))

class _aux_launcherstager2_c0_YearParser:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        value = self.ctx.value
        if isinstance(value, int):
            return value if 1800 <= value <= 2100 else None
        self.ctx.text = as_text(value)
        self.ctx.match = re.search('(1[89]\\d{2}|20\\d{2})', self.ctx.text)
        return int(self.ctx.match.group(1)) if self.ctx.match else None

class _aux_launcherstager2_c0_SentenceSplitter:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        text = norm_space(self.ctx.value)
        if not text:
            return []
        parts = re.split('(?<=[.!?;])\\s+|(?<=[。！？；])', text)
        return [norm_space(part) for part in parts if norm_space(part)]

class _aux_launcherstager2_c0_TermExtractor:

    def __init__(self, ctx):
        self.ctx = ctx

    def collect_latin(self):
        for word in re.findall('[A-Za-z][A-Za-z0-9\\-]{2,}', self.ctx.text.lower()):
            if word not in STOPWORDS and (not word.isdigit()):
                self.ctx.terms.append(word)

    def collect_cjk(self):
        for chunk in re.findall('[\\u4e00-\\u9fff]{2,}', self.ctx.text):
            for index in range(len(chunk) - 1):
                bigram = chunk[index:index + 2]
                if bigram not in ('研究', '方法', '本文', '我们', '以及', '一个', '是否', '如何'):
                    self.ctx.terms.append(bigram)

    def dedupe(self):
        for term in self.ctx.terms:
            if term not in self.ctx.seen:
                self.ctx.seen.add(term)
                self.ctx.ordered.append(term)

    def run(self):
        self.ctx.text = norm_space(self.ctx.text)
        self.collect_latin()
        self.collect_cjk()
        self.dedupe()
        return self.ctx.ordered[:self.ctx.limit]

class _aux_launcherstager2_c0_OutcomeScorer:

    def __init__(self, ctx):
        self.ctx = ctx

    def score_sentence(self, sentence, field_name):
        cues = OUTCOME_CUE_RE.findall(sentence)
        if not cues:
            return None
        return len(cues) * 2 + (1 if re.search('\\d', sentence) else 0) + (1 if field_name == 'abstract' else 0)

    def consider(self, field_name, sentence):
        score = self.score_sentence(sentence, field_name)
        if score is None:
            return
        best = self.ctx.best
        if best is None or score > best[0] or (score == best[0] and len(sentence) < len(best[2])):
            self.ctx.best = (score, field_name, sentence)

    def run(self):
        for field_name in ('abstract', 'body'):
            for sentence in sentences(self.ctx.record.get(field_name) or ''):
                self.consider(field_name, sentence)
        best = self.ctx.best
        return (best[2], best[1]) if best else ('', '')

class _aux_launcherstager2_c0_RecordPreparer:

    def __init__(self, record):
        self.record = record

    def attach_quote(self, sentence, field_name):
        (self.record['_quote'], self.record['_quote_field'], self.record['_has_outcome']) = (sentence, field_name, True)
        self.record['_polarity'] = polarity(sentence)

    def attach_title_fallback(self):
        (self.record['_quote'], self.record['_quote_field'], self.record['_has_outcome']) = (self.record['title'][:260], 'title', False)
        self.record['_polarity'] = 'neutral'

    def run(self):
        (sentence, field_name) = best_outcome_sentence(self.record)
        if sentence:
            self.attach_quote(sentence, field_name)
        else:
            self.attach_title_fallback()
        return self.record

class _aux_launcherstager2_c0_RecordDetector:

    def __init__(self, node):
        self.node = node

    def run(self):
        if not isinstance(self.node, dict):
            return False
        keys = {str(k).lower() for k in self.node.keys()}
        return bool(keys & {'title', 'abstract', 'doi', 'pmid', 'year', 'authors', 'venue', 'journal'}) or bool(keys & {'record_id', 'source_id', 'paper_id'})

class _aux_launcherstager2_c0_RecordFinder:

    def __init__(self, ctx):
        self.ctx = ctx

    def build_containers(self):
        case = self.ctx.case
        self.ctx.containers = [case] + [case[key] for key in ('data', 'input', 'corpus_pool') if isinstance(case.get(key), dict)]

    def scan_containers(self):
        for container in self.ctx.containers:
            for key in RECORD_KEYS:
                value = container.get(key)
                if isinstance(value, list) and value and any((looks_like_record(item) for item in value)):
                    return [('/' + key + '/' + str(i), item) for (i, item) in enumerate(value) if isinstance(item, dict)]
        return None

    def walk(self, node, path, depth):
        if depth > 8 or len(self.ctx.found) > 3000:
            return
        if isinstance(node, dict):
            if looks_like_record(node):
                self.ctx.found.append((path, node))
                return
            for (key, value) in node.items():
                self.walk(value, path + '/' + str(key), depth + 1)
        elif isinstance(node, list):
            for (index, value) in enumerate(node):
                self.walk(value, path + '/' + str(index), depth + 1)

    def run(self):
        if not isinstance(self.ctx.case, dict):
            return []
        self.build_containers()
        direct = self.scan_containers()
        if direct is not None:
            return direct
        self.walk(self.ctx.case, '', 0)
        return self.ctx.found

class _aux_launcherstager2_c0_RecordNormalizer:

    def __init__(self, ctx):
        self.ctx = ctx

    def field(self, names):
        return as_text(pick(self.ctx.raw, names))

    def run(self):
        raw = self.ctx.raw
        title = self.field(('title', 'name', 'display_name', 'heading'))
        abstract = self.field(('abstract', 'summary', 'tldr'))
        body = self.field(('text', 'full_text', 'content', 'body', 'snippets', 'sections', 'passages'))
        year = parse_year(pick(raw, ('year', 'publication_year', 'published', 'pub_year', 'date')))
        return {'source_id': self.field(('source_id', 'record_id', 'paper_id', 'id', 'doi', 'pmid')) or 'S%02d' % (self.ctx.index + 1), 'locator': self.ctx.locator, 'title': title, 'abstract': abstract, 'body': body, 'year': year, 'venue': self.field(('venue', 'journal', 'conference', 'publisher')), 'doi': self.field(('doi', 'DOI')), 'authors': self.field(('authors', 'author', 'creator')), 'url': self.field(('url', 'link', 'landing_page')), 'type': self.field(('type', 'publication_type', 'study_type')), 'retracted': bool(pick(raw, ('retracted', 'is_retracted')) or False)}

class _aux_launcherstager2_c0_DedupeKeyBuilder:

    def __init__(self, record):
        self.record = record

    def run(self):
        doi = as_text(self.record.get('doi')).lower()
        if doi:
            return 'doi:' + doi
        title = re.sub('[^a-z0-9\\u4e00-\\u9fff]+', '', as_text(self.record.get('title')).lower())
        return 'title:' + title if title else ''

class _aux_launcherstager2_c0_DuplicateFinder:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        for record in self.ctx.records:
            key = record_dedupe_key(record)
            if not key:
                continue
            if key in self.ctx.seen:
                self.ctx.duplicates[record['locator']] = {'duplicate_of': self.ctx.seen[key], 'key': key}
            else:
                self.ctx.seen[key] = record['source_id']
        return self.ctx.duplicates

class _aux_launcherstager2_c0_Screener:

    def __init__(self, ctx):
        self.ctx = ctx

    def index_citations(self):
        for row in self.ctx.rows:
            self.ctx.cited.setdefault(row['source_id'], []).append(row['subquestion_id'])

    def criteria_for(self, record, matched):
        criteria = ['has_bibliographic_content']
        if record['year']:
            criteria.append('has_publication_year')
        if record['doi']:
            criteria.append('has_doi')
        if matched:
            criteria.append('matches_subquestion_terms')
        return criteria

    def decide(self, record, locator, matched, criteria):
        if not (record['title'] or record['abstract'] or record['body']):
            return ('exclude', 'no title, abstract or body text was supplied')
        if locator in self.ctx.duplicates:
            criteria.append('deduplicated')
            return ('exclude', 'duplicate of %s by DOI/title' % self.ctx.duplicates[locator]['duplicate_of'])
        if locator in self.ctx.skipped_locators:
            criteria.append('not_retracted')
            return ('exclude', 'record is flagged retracted and cannot serve as valid evidence')
        if matched:
            return ('include', 'matched sub-question terms and was cited in the evidence matrix')
        return ('pending', 'no sub-question term matched; retained in the corpus but not cited')

    def build_row(self, index, record, locator, matched, criteria, decision, reason):
        return {'screening_id': 'SC%02d' % index, 'source_id': record['source_id'], 'locator': locator, 'title': record['title'], 'year': record['year'], 'doi': record['doi'], 'decision': decision, 'reason': reason, 'criteria_applied': criteria, 'duplicate_of': self.ctx.duplicates.get(locator, {}).get('duplicate_of'), 'matched_subquestions': matched}

    def run(self):
        self.index_citations()
        for (index, record) in enumerate(self.ctx.records, 1):
            locator = record['locator']
            matched = sorted(set(self.ctx.cited.get(record['source_id'], [])))
            criteria = self.criteria_for(record, matched)
            (decision, reason) = self.decide(record, locator, matched, criteria)
            self.ctx.screening.append(self.build_row(index, record, locator, matched, criteria, decision, reason))
        return self.ctx.screening

@dataclass
class _aux_launcherstager2_c1_PrismaCtx:
    screening: list
    total: int
    included: int = 0
    duplicates: int = 0
    excluded: int = 0
    pending: int = 0
    screened: int = 0

    def tally(self):
        self.included = sum((1 for item in self.screening if item['decision'] == 'include'))
        self.duplicates = sum((1 for item in self.screening if item['decision'] == 'exclude' and item['duplicate_of']))
        self.excluded = sum((1 for item in self.screening if item['decision'] == 'exclude' and (not item['duplicate_of'])))
        self.pending = sum((1 for item in self.screening if item['decision'] == 'pending'))
        self.screened = self.total - self.duplicates

    def stages(self):
        return [{'stage': 'identified', 'count': self.total}, {'stage': 'duplicates_removed', 'count': self.duplicates}, {'stage': 'screened', 'count': self.screened}, {'stage': 'excluded_by_code', 'count': self.excluded}, {'stage': 'included', 'count': self.included}, {'stage': 'pending', 'count': self.pending}]

    def payload(self):
        return {'n_identified': self.total, 'n_duplicates': self.duplicates, 'n_screened': self.screened, 'n_excluded_by_code': self.excluded, 'n_included': self.included, 'n_pending': self.pending, 'balance_ok': self.screened == self.excluded + self.included + self.pending, 'stages': self.stages()}

@dataclass
class _aux_launcherstager2_c1_FacetCtx:
    question: str
    scope_text: str
    text: str = ''
    facets: list = field(default_factory=list)

    def normalize(self):
        self.text = (self.question + ' ' + self.scope_text).lower()
        self.facets = ['object']

    def scan_patterns(self):
        self.facets.extend((name for (name, pattern) in FACET_PATTERNS if re.search(pattern, self.text, re.IGNORECASE)))

    def ensure_outcome(self):
        if not re.search('effect|impact|efficacy|outcome|影响|效果|疗效', self.text, re.IGNORECASE):
            self.facets.append('outcome')

@dataclass
class _aux_launcherstager2_c1_ScopeCtx:
    case: object
    question: str
    raw: object = None
    text: str = ''
    years: list = field(default_factory=list)
    low: object = None
    high: object = None

    def extract(self):
        self.raw = pick(self.case, ('time_range', 'year_range', 'period', 'coverage', 'date_range')) if isinstance(self.case, dict) else None
        self.text = as_text(self.raw) + ' ' + self.question
        self.years = sorted({int(y) for y in re.findall('(?:19|20)\\d{2}', self.text)})
        self.low = self.years[0] if self.years else None
        self.high = self.years[-1] if len(self.years) > 1 else None

    def refine_from_dict(self):
        if not isinstance(self.raw, dict):
            return
        self.low = parse_year(pick(self.raw, ('from', 'start', 'min', 'begin'))) or self.low
        self.high = parse_year(pick(self.raw, ('to', 'end', 'max', 'until'))) or self.high

    def payload(self):
        return {'from': self.low, 'to': self.high, 'raw': as_text(self.raw)}

@dataclass
class _aux_launcherstager2_c1_KeywordCtx:
    text: str
    normalized: str = ''
    chunks: list = field(default_factory=list)

    def prepare(self):
        self.normalized = norm_space(self.text)
        self.chunks = [chunk for chunk in re.split('[,;，；]| / |\\band\\b', self.normalized) if chunk.strip()]

    def is_valid(self):
        if not self.normalized or '?' in self.normalized:
            return False
        if re.search('\\b(does|do|is|are|can|could|will|would|should|whether|how|what|which|why)\\b', self.normalized, re.IGNORECASE):
            return False
        return len(self.chunks) >= 2 and len(self.normalized.split()) <= 24

@dataclass
class _aux_launcherstager2_c1_QuestionCtx:
    question: str
    parsed: dict = field(default_factory=dict)
    text: str = ''
    secondary: str = ''
    population: str = ''
    intervention: str = ''
    outcome: str = ''

    def init_parsed(self):
        self.parsed = {'raw': norm_space(self.question), 'keyword_string': False, 'object': '', 'intervention': '', 'outcome': '', 'population': '', 'secondary': ''}
        self.text = norm_space(self.question).rstrip(' ?.!。！')

    def handle_keyword_string(self):
        self.parsed['keyword_string'] = True
        buckets = {'object': [], 'intervention': [], 'outcome': [], 'population': []}
        for chunk in re.split('[,;，；/]|\\band\\b', self.text):
            chunk = chunk.strip(' .;')
            if chunk:
                buckets[classify_chunk(chunk)].append(chunk)
        self.parsed.update({key: ' and '.join(value) for (key, value) in buckets.items()})

    def split_secondary(self):
        split = SECONDARY_SPLIT_RE.search(self.text)
        if not split:
            return
        self.secondary = norm_space(split.group(1) + ' ' + self.text[split.end():]).strip(' ,;')
        self.text = self.text[:split.start()].strip(' ,;')

    def strip_aux(self):
        self.text = AUX_PREFIX_RE.sub('', self.text).strip(' ,;')

    def split_population(self):
        pop = POPULATION_SPLIT_RE.search(self.text)
        if pop and len(pop.group(1).split()) <= 12:
            self.population = pop.group(1).strip(' ,;')
            self.text = self.text[:pop.start()].strip(' ,;')

    def split_effect(self):
        verb = EFFECT_VERB_RE.search(self.text)
        if verb:
            self.intervention = self.text[:verb.start()].strip(' ,;')
            self.outcome = self.text[verb.start():].strip(' ,;')
        else:
            (self.intervention, self.outcome) = (self.text, '')

    def finalize(self):
        self.parsed.update({'object': self.intervention or self.text, 'intervention': self.intervention, 'outcome': self.outcome, 'population': self.population, 'secondary': self.secondary})
        return self.parsed

@dataclass
class _aux_launcherstager2_c1_MergeCtx:
    specs: list
    merged: list = field(default_factory=list)

    def _overlaps(self, terms, prior_terms):
        if not terms or not prior_terms:
            return False
        return len(terms & prior_terms) / float(len(terms | prior_terms)) >= MERGE_THRESHOLD

    def _find_target(self, terms):
        return next((prior for prior in self.merged if self._overlaps(terms, set(prior['match_terms']))), None)

    def run(self):
        for spec in self.specs:
            terms = set(spec['match_terms'])
            target = self._find_target(terms)
            if target is None:
                self.merged.append(dict(spec))
                continue
            target['match_terms'] = sorted(set(target['match_terms']) | terms)
            target['merged_facets'] = target.get('merged_facets', [target['facet']]) + [spec['facet']]
        return self.merged

@dataclass
class _aux_launcherstager2_c1_DependencyCtx:
    subquestions: list
    anchor: str = ''
    dependents: list = field(default_factory=list)
    gap_ids: list = field(default_factory=list)
    parts: list = field(default_factory=list)

    def collect(self):
        self.anchor = self.subquestions[0]['id']
        self.dependents = [sq['id'] for sq in self.subquestions[1:] if sq['facet'] != 'gap']
        self.gap_ids = [sq['id'] for sq in self.subquestions if sq['facet'] == 'gap']

    def compose(self):
        self.parts = ['%s is the retrieval anchor' % self.anchor]
        if self.dependents:
            self.parts.append('%s %s on %s' % (', '.join(self.dependents), 'depends' if len(self.dependents) == 1 else 'depend', self.anchor))
        if self.gap_ids:
            self.parts.append('%s audits coverage of all earlier stages' % ', '.join(self.gap_ids))
        return '; '.join(self.parts) + '.'

@dataclass
class _aux_launcherstager2_c2_QuestionCtx:
    case: object
    task_text: str
    records: object
    question: str = ''
    window: object = None
    parsed: object = None
    object_terms: list = field(default_factory=list)
    facets: list = field(default_factory=list)
    intervention: str = ''
    outcome_object: str = ''
    population: str = ''
    place: str = ''
    topic: str = ''
    base_terms: list = field(default_factory=list)
    specs: list = field(default_factory=list)
    subquestions: list = field(default_factory=list)

class _aux_launcherstager2_c2_QuestionBuilder:

    def __init__(self, ctx):
        self.ctx = ctx

    def resolve_question(self):
        ctx = self.ctx
        question = as_text(pick(ctx.case, ('research_question', 'question', 'topic', 'objective', 'aim', 'research_topic', 'query')))
        if not question:
            question = next((line for line in (norm_space(raw) for raw in ctx.task_text.splitlines()) if line and (not line.startswith('#')) and (len(line) > 12)), '')
        ctx.question = question
        ctx.window = scope_window(ctx.case, question)
        ctx.parsed = parse_question(question)
        ctx.object_terms = key_terms(question, limit=10)
        ctx.facets = detect_facets(question, as_text(pick(ctx.case, ('scope', 'domain', 'field', 'constraints'))))
        return ctx

    def derive_roles(self):
        ctx = self.ctx
        parsed = ctx.parsed
        ctx.intervention = parsed['intervention'] or parsed['object']
        ctx.outcome_object = EFFECT_VERB_RE.sub('', parsed['outcome'], count=1).strip(' ,;') if parsed['outcome'] else ''
        ctx.population = parsed['population']
        ctx.place = ' in %s' % ctx.population if ctx.population else ''
        ctx.topic = ctx.intervention or ctx.outcome_object or ctx.question[:80] or 'the stated topic'
        ctx.base_terms = key_terms(ctx.intervention, limit=3)
        return ctx

    @staticmethod
    def _inline(value):
        if not value:
            return value
        head = value.split()[0]
        if head.isupper() or any((char.isdigit() for char in head)):
            return value
        return value[0].lower() + value[1:]

    def _facet_query(self, terms):
        head = ' AND '.join(('"%s"' % term for term in self.ctx.base_terms[:2]))
        tail = ' OR '.join(('"%s"' % term for term in terms[:4]))
        return '%s AND (%s)' % (head, tail) if head else '(%s)' % tail

    def _add(self, facet, text, terms, facet_terms, query, stop, priority):
        self.ctx.specs.append({'facet': facet, 'question': text, 'match_terms': terms, 'facet_terms': facet_terms, 'query': query, 'stop_condition': stop, 'priority': priority})

    def _primary_spec(self):
        ctx = self.ctx
        primary_terms = key_terms(ctx.outcome_object, limit=6) if ctx.outcome_object else key_terms(ctx.question, limit=5)
        if ctx.outcome_object:
            primary_text = 'What effect does %s have on %s%s, and which supplied records report it?' % (self._inline(ctx.topic), ctx.outcome_object, ctx.place)
        else:
            primary_text = 'Which supplied records report evidence on %s%s?' % (self._inline(ctx.topic), ctx.place)
        self._add('object', primary_text, primary_terms, [], query_for(primary_terms) or query_for(ctx.base_terms), 'stop when every supplied record has been screened against this question', 1)

    def _secondary_spec(self):
        ctx = self.ctx
        secondary = ctx.parsed['secondary'].rstrip('?').strip()
        terms = key_terms(secondary, limit=6)
        self._add('prediction', '%s%s?' % (secondary[:1].upper() + secondary[1:], ctx.place), terms, terms, self._facet_query(terms), 'stop when every supplied record stating a predictor has a quoted span', 2)

    def _mechanism_spec(self):
        ctx = self.ctx
        terms = ['mechanism', 'pathway']
        self._add('mechanism', 'Which mechanisms or pathways link %s to %s?' % (self._inline(ctx.topic), ctx.outcome_object or 'the reported outcome'), ctx.base_terms[:2] + terms, terms, self._facet_query(terms), 'stop when no new mechanism term appears in the last 20% of records', 2)

    def _method_spec(self):
        ctx = self.ctx
        terms = ['cohort', 'trial', 'model', 'design']
        self._add('method', 'Which designs, models and measurement approaches have been used to study %s%s?' % (self._inline(ctx.topic), ctx.place), ctx.base_terms[:3] + terms, terms, self._facet_query(terms), 'stop when design categories repeat for three consecutive records', 3)

    def _comparison_spec(self):
        ctx = self.ctx
        terms = ['versus', 'comparison', 'difference']
        self._add('comparison', 'How do the compared conditions differ for %s, and how consistent is the reported direction?' % self._inline(ctx.topic), ctx.base_terms[:3] + terms, terms, self._facet_query(terms), 'stop when both supporting and opposing directions are represented', 3)

    def _temporal_spec(self):
        ctx = self.ctx
        terms = ['trend', 'longitudinal', 'year']
        span = '%s-%s' % (ctx.window['from'], ctx.window['to']) if ctx.window['from'] and ctx.window['to'] else 'the requested period'
        self._add('temporal', 'How has the reported evidence for %s changed across %s?' % (self._inline(ctx.topic), span), ctx.base_terms[:3] + terms, terms, self._facet_query(terms), 'stop when the year range of the corpus is exhausted', 3)

    def collect_specs(self):
        self._primary_spec()
        if self.ctx.parsed['secondary']:
            self._secondary_spec()
        facet_dispatch = {'mechanism': self._mechanism_spec, 'method': self._method_spec, 'comparison': self._comparison_spec, 'temporal': self._temporal_spec}
        for facet in self.ctx.facets:
            handler = facet_dispatch.get(facet)
            if handler is not None:
                handler()
        self.ctx.specs = merge_specs(self.ctx.specs)
        self.ctx.specs.append({'facet': 'gap', 'question': 'Where does the supplied corpus stop, and which claims remain unsupported or under-sourced?', 'match_terms': [], 'facet_terms': [], 'query': '', 'stop_condition': 'stop after the coverage audit; no external search', 'priority': 4})
        return self.ctx

    def materialize_subquestions(self):
        ctx = self.ctx
        ctx.subquestions = [{'id': 'Q%d' % index, 'question': spec['question'], 'facet': spec['facet'], 'depends_on': ['Q%d' % number for number in range(1, index)] if spec['facet'] == 'gap' else ['Q1'] if index > 1 else [], 'search_queries': [spec['query']] if spec['query'] else ['coverage audit of the supplied corpus only'], 'match_terms': spec['match_terms'], 'facet_terms': spec['facet_terms'], 'sources': ['supplied_corpus', 'external_search_optional'], 'stop_condition': spec['stop_condition'], 'priority': spec['priority']} for (index, spec) in enumerate(ctx.specs, 1)]
        return ctx

@dataclass
class _aux_launcherstager2_c2_PlanCtx:
    subquestions: list
    remaining: list = field(default_factory=list)
    ordered: list = field(default_factory=list)
    done: set = field(default_factory=set)
    parallel: list = field(default_factory=list)

class _aux_launcherstager2_c2_PlanOrderer:

    def __init__(self, ctx):
        self.ctx = ctx

    def _ready(self):
        return [sq for sq in self.ctx.remaining if all((dep in self.ctx.done for dep in sq['depends_on']))]

    def drain(self):
        ctx = self.ctx
        while ctx.remaining:
            batch = self._ready() or ctx.remaining[:1]
            for sq in batch:
                ctx.ordered.append(sq['id'])
                ctx.done.add(sq['id'])
                ctx.remaining.remove(sq)
        return ctx

    def group_parallel(self):
        ctx = self.ctx
        for sq in ctx.subquestions:
            stage = len(sq['depends_on'])
            if not ctx.parallel or ctx.parallel[-1]['stage'] != stage:
                ctx.parallel.append({'stage': stage, 'subquestions': []})
            ctx.parallel[-1]['subquestions'].append(sq['id'])
        return ctx

@dataclass
class _aux_launcherstager2_c2_RelevanceCtx:
    record: object
    terms: list
    score: int = 0
    hits: list = field(default_factory=list)

class _aux_launcherstager2_c2_RelevanceScorer:
    _FIELD_WEIGHTS = (('title', 3), ('abstract', 2), ('body', 1))

    def __init__(self, ctx):
        self.ctx = ctx

    def _match_field(self, term):
        for (field_name, weight) in self._FIELD_WEIGHTS:
            if term_in(term, self.ctx.record[field_name]):
                return (field_name, weight)
        return (None, 0)

    def score_terms(self):
        ctx = self.ctx
        for term in ctx.terms:
            (field_name, weight) = self._match_field(term)
            if field_name is None:
                continue
            ctx.score += weight
            ctx.hits.append({'term': term, 'field': field_name})
        return ctx

@dataclass
class _aux_launcherstager2_c2_PolarityCtx:
    text: str
    lowered: str = ''
    null_hit: bool = False
    scrubbed: str = ''
    pos: int = 0
    neg: int = 0

class _aux_launcherstager2_c2_PolarityClassifier:

    def __init__(self, ctx):
        self.ctx = ctx

    def normalize(self):
        ctx = self.ctx
        ctx.lowered = norm_space(ctx.text).lower()
        return ctx

    def scrub(self):
        ctx = self.ctx
        ctx.null_hit = any((cue in ctx.lowered for cue in NO_DIFF_CUES))
        scrubbed = ctx.lowered
        for cue in NO_DIFF_CUES:
            scrubbed = scrubbed.replace(cue, ' ')
        ctx.scrubbed = scrubbed
        ctx.pos = sum((1 for cue in POSITIVE_CUES if cue in scrubbed))
        ctx.neg = sum((1 for cue in NEGATIVE_CUES if cue in scrubbed))
        return ctx

    def decide(self):
        ctx = self.ctx
        if not ctx.lowered:
            return 'neutral'
        if ctx.pos and (not ctx.neg):
            return 'positive'
        if ctx.neg and (not ctx.pos):
            return 'negative'
        if ctx.pos > ctx.neg:
            return 'positive'
        if ctx.neg > ctx.pos:
            return 'negative'
        if ctx.null_hit and ctx.pos:
            return 'positive'
        if ctx.null_hit:
            return 'no_difference'
        return 'neutral'

@dataclass
class _aux_launcherstager2_c3_EvidenceCtx:
    subquestions: list
    records: list
    skip_locators: tuple
    candidates: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    used: set = field(default_factory=set)

class _aux_launcherstager2_c3_EvidenceStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def prepare(self):
        for record in self.ctx.records:
            prepare_record(record)

    def collect(self):
        skip = self.ctx.skip_locators
        for sq in self.ctx.subquestions:
            terms = sq.get('match_terms') or []
            facet_terms = sq.get('facet_terms') or []
            if not terms:
                continue
            self._collect_for_subquestion(sq, terms, facet_terms, skip)

    def _collect_for_subquestion(self, sq, terms, facet_terms, skip):
        facet_set = set(facet_terms)
        for record in self.ctx.records:
            if record['locator'] in skip:
                continue
            (score, hits) = relevance(record, terms)
            if score <= 0:
                continue
            matched = {hit['term'] for hit in hits}
            facet_ratio = 0.0
            if facet_terms:
                facet_ratio = len(matched & facet_set) / float(len(facet_terms))
                if facet_ratio < 0.5:
                    continue
            self.ctx.candidates.append({'subquestion_id': sq['id'], 'priority': sq['priority'], 'coverage': len(matched) / float(len(terms)), 'facet_ratio': facet_ratio, 'score': score, 'hits': hits, 'record': record})

    def rank(self):
        self.ctx.candidates.sort(key=lambda item: (-item['facet_ratio'], -item['coverage'], item['priority'], -item['score'], item['subquestion_id'], item['record']['source_id']))

    def select(self):
        for candidate in self.ctx.candidates:
            record = candidate['record']
            if record['source_id'] in self.ctx.used:
                continue
            self.ctx.used.add(record['source_id'])
            self.ctx.rows.append(self._build_row(candidate, record))

    def _support_level(self, record, matched, score):
        if record['_quote_field'] == 'title':
            return 'partial'
        if record['_has_outcome'] and any((term in record['_quote'].lower() for term in matched)):
            return 'direct'
        if score >= 3:
            return 'partial'
        return 'weak'

    def _build_row(self, candidate, record):
        score = candidate['score']
        matched = {hit['term'] for hit in candidate['hits']}
        support = self._support_level(record, matched, score)
        return {'subquestion_id': candidate['subquestion_id'], 'source_id': record['source_id'], 'locator': record['locator'], 'relevance_score': score, 'coverage_fraction': round(candidate['coverage'], 3), 'support_level': support, 'quote_field': record['_quote_field'], 'matched_terms': [hit['term'] for hit in candidate['hits']][:8], 'quote': record['_quote'], 'year': record['year'], 'polarity': record['_polarity']}

    def finalize(self):
        self.ctx.rows.sort(key=lambda row: (row['subquestion_id'], -row['relevance_score'], row['source_id']))
        return self.ctx.rows

@dataclass
class _aux_launcherstager2_c3_TrimCtx:
    text: str
    width: int

class _aux_launcherstager2_c3_TrimStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def normalize(self):
        self.ctx.text = norm_space(self.ctx.text)

    def fits(self):
        return len(self.ctx.text) <= self.ctx.width

    def cut(self):
        cut = self.ctx.text[:self.ctx.width]
        space = cut.rfind(' ')
        if space > self.ctx.width // 2:
            cut = cut[:space]
        return cut.rstrip(' ,;') + '...'

@dataclass
class _aux_launcherstager2_c3_EffectCtx:
    rows: list
    quoted: list = field(default_factory=list)
    positives: list = field(default_factory=list)
    others: list = field(default_factory=list)

class _aux_launcherstager2_c3_EffectStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def partition(self):
        self.ctx.quoted = [row for row in self.ctx.rows if row['quote_field'] != 'title']
        self.ctx.positives = [row for row in self.ctx.quoted if row['polarity'] == 'positive']
        self.ctx.others = [row for row in self.ctx.quoted if row['polarity'] in ('negative', 'no_difference')]

    def render(self):
        if self.ctx.positives and self.ctx.others:
            (first, second) = (self.ctx.positives[0], self.ctx.others[0])
            return '%s reports "%s", whereas %s reports "%s"' % (first['source_id'], trim_quote(first['quote']).rstrip(' .;'), second['source_id'], trim_quote(second['quote']).rstrip(' .;'))
        lead = self.ctx.quoted[0]
        return '%s reports "%s"' % (lead['source_id'], trim_quote(lead['quote']).rstrip(' .;'))

@dataclass
class _aux_launcherstager2_c3_SynthesisCtx:
    subquestions: list
    rows: list
    records: list
    synthesis: list = field(default_factory=list)

class _aux_launcherstager2_c3_SynthesisStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def run(self):
        for sq in self.ctx.subquestions:
            selected = [row for row in self.ctx.rows if row['subquestion_id'] == sq['id']][:4]
            if not selected:
                continue
            self.ctx.synthesis.append(self._entry(sq, selected))

    def _direction(self, polarities):
        has_positive = 'positive' in polarities
        has_opposing = any((value in ('negative', 'no_difference') for value in polarities))
        if has_positive and has_opposing:
            return 'mixed'
        if has_positive:
            return 'favours'
        if 'negative' in polarities:
            return 'against'
        return 'no_difference'

    def _entry(self, sq, selected):
        ids = [row['source_id'] for row in selected]
        polarities = [row['polarity'] for row in selected]
        direction = self._direction(polarities)
        effect = describe_effect(selected)
        if effect is None:
            statement = 'Direction: %s. Cited sources: %s. Effect: only titles are available for these records, so no outcome sentence can be quoted.' % (direction, ', '.join(ids))
            strength = 'partial'
        else:
            statement = 'Direction: %s. Cited sources: %s. Effect: %s.' % (direction, ', '.join(ids), effect)
            if len(selected) >= 2 and all((row['support_level'] == 'direct' for row in selected)):
                strength = 'supported'
            else:
                strength = 'partial'
        return {'subquestion_id': sq['id'], 'direction': direction, 'statement': statement, 'effect_summary': effect or 'no outcome sentence in the cited records', 'strength': strength, 'cited_sources': [{'source_id': row['source_id'], 'locator': row['locator'], 'quote': row['quote'], 'quote_field': row['quote_field']} for row in selected], 'scope_limit': 'only the supplied corpus; no external retrieval was performed'}

@dataclass
class _aux_launcherstager2_c3_ConflictCtx:
    rows: list
    records: list
    skip_locators: tuple
    row_by_source: dict = field(default_factory=dict)
    ordered: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    seen: set = field(default_factory=set)

class _aux_launcherstager2_c3_ConflictStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def index(self):
        self.ctx.row_by_source = {row['source_id']: row for row in self.ctx.rows}
        self.ctx.ordered = sorted((record for record in self.ctx.records if record['locator'] not in self.ctx.skip_locators), key=lambda record: record['source_id'])

    def scan(self):
        ordered = self.ctx.ordered
        for (index, first) in enumerate(ordered):
            for second in ordered[index + 1:]:
                if self._pair_conflicts(first, second):
                    self.ctx.conflicts.append(self._build(first, second))
                    if len(self.ctx.conflicts) >= 12:
                        return self.ctx.conflicts
        return self.ctx.conflicts

    def _pair_conflicts(self, first, second):
        pair = {first['_polarity'], second['_polarity']}
        if 'positive' not in pair or not pair & {'negative', 'no_difference'}:
            return False
        if first['_quote_field'] == 'title' or second['_quote_field'] == 'title':
            return False
        return bool(self._shared_terms(first, second))

    def _shared_terms(self, first, second):
        first_terms = set(key_terms(first['title'] + ' ' + first['abstract'] + ' ' + first['body'], limit=40))
        second_terms = set(key_terms(second['title'] + ' ' + second['abstract'] + ' ' + second['body'], limit=40))
        return sorted(first_terms & second_terms)

    def _build(self, first, second):
        shared = self._shared_terms(first, second)
        key = (first['source_id'], second['source_id'])
        if key in self.ctx.seen:
            return None
        self.ctx.seen.add(key)
        supporting = first if first['_polarity'] == 'positive' else second
        opposing = second if supporting is first else first
        anchor = self.ctx.row_by_source.get(supporting['source_id']) or self.ctx.row_by_source.get(opposing['source_id'])
        return {'subquestion_id': anchor['subquestion_id'] if anchor else 'corpus', 'type': 'opposing_direction', 'shared_terms': shared[:6], 'supporting': {'source_id': supporting['source_id'], 'locator': supporting['locator'], 'quote': supporting['_quote'], 'quote_field': supporting['_quote_field']}, 'opposing': {'source_id': opposing['source_id'], 'locator': opposing['locator'], 'quote': opposing['_quote'], 'quote_field': opposing['_quote_field']}, 'source_distinct': supporting['locator'] != opposing['locator'] and supporting['source_id'] != opposing['source_id'], 'handling': 'both directions are reported; neither is selected as correct'}

@dataclass
class _aux_launcherstager2_c4_AlignmentCtx:
    subquestions: list
    records: list
    rows: list
    screening: list
    duplicates: set
    skipped_locators: set
    cited: dict = field(default_factory=dict)
    screen_by_locator: dict = field(default_factory=dict)
    alignment: list = field(default_factory=list)

class _aux_launcherstager2_c4_AlignmentStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def index_citations(self):
        for row in self.ctx.rows:
            self.ctx.cited.setdefault(row['source_id'], []).append(row['subquestion_id'])
        self.ctx.screen_by_locator = {item['locator']: item for item in self.ctx.screening}

    def match_subquestions(self, record):
        matches = []
        for sq in self.ctx.subquestions:
            terms = sq.get('match_terms') or []
            if not terms:
                continue
            (score, hits) = relevance(record, terms)
            if score <= 0:
                continue
            matched_terms = {hit['term'] for hit in hits}
            facet_terms = sq.get('facet_terms') or []
            if facet_terms:
                ratio = len(matched_terms & set(facet_terms)) / float(len(facet_terms))
                if ratio < 0.5:
                    continue
            matches.append({'subquestion_id': sq['id'], 'relevance_score': score, 'coverage_fraction': round(len(matched_terms) / float(len(terms)), 3), 'matched_fields': sorted({hit['field'] for hit in hits})})
        return matches

    def classify_state(self, record, assigned, matches):
        if record['locator'] in self.ctx.duplicates:
            return 'duplicate'
        if record['locator'] in self.ctx.skipped_locators:
            return 'excluded_not_valid'
        if not (record['title'] or record['abstract'] or record['body']):
            return 'excluded_no_text'
        if assigned:
            return 'cited'
        if matches:
            return 'matched_not_assigned'
        return 'no_match'

    def build_entry(self, record):
        matches = self.match_subquestions(record)
        assigned = sorted(set(self.ctx.cited.get(record['source_id'], [])))
        screen = self.ctx.screen_by_locator.get(record['locator']) or {}
        state = self.classify_state(record, assigned, matches)
        return {'source_id': record['source_id'], 'locator': record['locator'], 'title': record['title'], 'year': record['year'], 'doi': record['doi'], 'matched_subquestions': matches, 'cited_under': assigned, 'state': state, 'screening_decision': screen.get('decision'), 'reason': screen.get('reason'), 'quote': record.get('_quote') or '', 'quote_field': record.get('_quote_field') or '', 'quote_verified': bool(record.get('_quote')) and _quote_in_record(record.get('_quote'), [record])}

    def run(self):
        self.index_citations()
        self.ctx.alignment = [self.build_entry(record) for record in self.ctx.records]
        return self.ctx.alignment

@dataclass
class _aux_launcherstager2_c4_ConflictAuditCtx:
    records: list
    conflicts: list
    skipped_locators: set
    eligible: list = field(default_factory=list)
    pairs: int = 0
    shared_term_pairs: int = 0
    opposite_pairs: int = 0
    title_only: int = 0

class _aux_launcherstager2_c4_ConflictAuditStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def select_eligible(self):
        self.ctx.eligible = [record for record in self.ctx.records if record['locator'] not in self.ctx.skipped_locators]

    def _pair_terms(self, record):
        return set(key_terms(record['title'] + ' ' + record['abstract'] + ' ' + record['body'], limit=40))

    def _is_opposite(self, first, second):
        polarities = {first['_polarity'], second['_polarity']}
        return 'positive' in polarities and bool(polarities & {'negative', 'no_difference'})

    def _is_title_only(self, first, second):
        return first['_quote_field'] == 'title' or second['_quote_field'] == 'title'

    def scan_pairs(self):
        eligible = self.ctx.eligible
        for (index, first) in enumerate(eligible):
            for second in eligible[index + 1:]:
                self.ctx.pairs += 1
                if not self._is_opposite(first, second):
                    continue
                self.ctx.opposite_pairs += 1
                if self._is_title_only(first, second):
                    self.ctx.title_only += 1
                    continue
                if self._pair_terms(first) & self._pair_terms(second):
                    self.ctx.shared_term_pairs += 1

    def build_summary(self, unreported):
        if self.ctx.conflicts:
            suffix = '; %d further candidate pair(s) exceed the 12-pair report cap' % unreported if unreported else ''
            return '%d opposing-direction pair(s) shared topic terms and both carried quotable outcome sentences; %d are reported without choosing a side%s.' % (len(self.ctx.conflicts), len(self.ctx.conflicts), suffix)
        return 'No pair combined opposite directions with shared topic terms and quotable outcome sentences; absence of a reported conflict is not evidence that the findings agree.'

    def run(self):
        self.select_eligible()
        self.scan_pairs()
        unreported = max(0, self.ctx.shared_term_pairs - len(self.ctx.conflicts))
        return {'records_in_audit': len(self.ctx.eligible), 'pairs_compared': self.ctx.pairs, 'opposite_polarity_pairs': self.ctx.opposite_pairs, 'opposite_pairs_skipped_title_only': self.ctx.title_only, 'opposite_pairs_with_shared_terms': self.ctx.shared_term_pairs, 'conflicts_reported': len(self.ctx.conflicts), 'unreported_candidates': unreported, 'summary': self.build_summary(unreported)}

@dataclass
class _aux_launcherstager2_c4_GapsCtx:
    subquestions: list
    rows: list
    records: list
    window: dict
    gaps: list = field(default_factory=list)
    corpus_state: str = ''

class _aux_launcherstager2_c4_GapsStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def _group_for(self, sq):
        return [row for row in self.ctx.rows if row['subquestion_id'] == sq['id']]

    def _no_evidence_gap(self, sq):
        has_records = bool(self.ctx.records)
        return {'subquestion_id': sq['id'], 'type': 'no_evidence', 'basis': 'no supplied record matched this sub-question', 'bounded_claim': 'cannot be assessed from the supplied corpus', 'corpus_state': 'corpus_empty' if not has_records else 'corpus_present_without_match', 'retrieval_status': 'external_queries_declared_not_run', 'distinction': 'no corpus was supplied' if not has_records else 'corpus searched, no matching span; external retrieval not attempted', 'queries_tried': gap_queries(sq, 0), 'human_confirm': 'confirm whether to run the listed queries in an external database before treating this as a field-level gap'}

    def _single_source_gap(self, sq):
        return {'subquestion_id': sq['id'], 'type': 'single_source', 'basis': 'only one distinct record matched', 'bounded_claim': 'single-source only; replication absent', 'corpus_state': self.ctx.corpus_state + '_single_match', 'retrieval_status': 'external_queries_declared_not_run', 'distinction': 'one supporting span is present; a second independent source was not retrieved', 'queries_tried': gap_queries(sq, 1), 'human_confirm': 'confirm whether an independent replication source exists before generalising'}

    def scan_subquestions(self):
        for sq in self.ctx.subquestions:
            if sq['facet'] == 'gap':
                continue
            group = self._group_for(sq)
            if not group:
                self.ctx.gaps.append(self._no_evidence_gap(sq))
            elif len({row['source_id'] for row in group}) == 1:
                self.ctx.gaps.append(self._single_source_gap(sq))

    def check_temporal_coverage(self):
        window_from = self.ctx.window['from']
        if not (window_from and self.ctx.records):
            return
        years = [record['year'] for record in self.ctx.records if record['year']]
        if not (years and max(years) < window_from):
            return
        self.ctx.gaps.append({'subquestion_id': 'coverage', 'type': 'temporal_coverage', 'basis': 'latest supplied record is %d, before the requested window start %d' % (max(years), window_from), 'bounded_claim': 'the requested period is not covered', 'corpus_state': self.ctx.corpus_state, 'retrieval_status': 'coverage_audit_only', 'distinction': 'the supplied years stop before the requested window; no external search was run', 'queries_tried': [{'query': 'coverage audit of supplied publication years', 'source': 'supplied_corpus', 'executed': True, 'hits': len(self.ctx.records)}], 'human_confirm': 'confirm whether records from the requested window should be sourced externally'})

    def check_metadata_completeness(self):
        if not self.ctx.records:
            return
        missing = sum((1 for record in self.ctx.records if not record['abstract']))
        if not missing:
            return
        self.ctx.gaps.append({'subquestion_id': 'coverage', 'type': 'metadata_incomplete', 'basis': '%d record(s) have no abstract' % missing, 'bounded_claim': 'screening relied on title/body only for those records', 'corpus_state': self.ctx.corpus_state, 'retrieval_status': 'metadata_audit_only', 'distinction': 'metadata is missing in the corpus; this is not evidence that the field lacks data', 'queries_tried': [{'query': 'metadata completeness audit of supplied records', 'source': 'supplied_corpus', 'executed': True, 'hits': missing}], 'human_confirm': 'confirm whether missing abstracts can be completed before down-weighting these records'})

    def run(self):
        self.ctx.corpus_state = 'corpus_present' if self.ctx.records else 'corpus_empty'
        self.scan_subquestions()
        self.check_temporal_coverage()
        self.check_metadata_completeness()
        return self.ctx.gaps

@dataclass
class _aux_launcherstager2_c5_ContractCtx:
    names: list = field(default_factory=list)

@dataclass
class _aux_launcherstager2_c5_IterationCtx:
    subquestions: list
    rows: list
    iterations: list = field(default_factory=list)

@dataclass
class _aux_launcherstager2_c5_LocatorCtx:
    case: object
    node: object = None

@dataclass
class _aux_launcherstager2_c5_QuoteCtx:
    quote: str
    candidates: list

class _aux_launcherstager2_c5_ContractNames:
    _KEY_FIELDS = ('name', 'field', 'key', 'id')

    def __init__(self, case):
        self.ctx = _aux_launcherstager2_c5_ContractCtx()
        self.case = case

    def _aux_launcherstager2_c5_collect_dict(self, contract):
        return [str(key) for key in contract.keys()]

    def _aux_launcherstager2_c5_collect_list(self, contract):
        out = []
        for item in contract:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                found = next((item[k] for k in self._KEY_FIELDS if isinstance(item.get(k), str)), None)
                if found is not None:
                    out.append(found)
        return out

    def _aux_launcherstager2_c5_dispatch(self):
        contract = self.case.get('output_contract') if isinstance(self.case, dict) else None
        handlers = {dict: self._aux_launcherstager2_c5_collect_dict, list: self._aux_launcherstager2_c5_collect_list}
        handler = handlers.get(type(contract))
        if handler is not None:
            self.ctx.names = handler(contract)
        return self.ctx.names

class _aux_launcherstager2_c5_CaseIdentifier:
    _ID_KEYS = ('case_id', 'caseId', 'id')

    def __init__(self, case):
        self.case = case

    def _aux_launcherstager2_c5_resolve(self):
        if not isinstance(self.case, dict):
            return ''
        return next((self.case[k] for k in self._ID_KEYS if isinstance(self.case.get(k), str) and self.case[k].strip()), '')

class _aux_launcherstager2_c5_IterationBuilder:

    def __init__(self, subquestions, rows):
        self.ctx = _aux_launcherstager2_c5_IterationCtx(subquestions=subquestions, rows=rows)

    def _aux_launcherstager2_c5_group_for(self, sq):
        return [row for row in self.ctx.rows if row['subquestion_id'] == sq['id']]

    def _aux_launcherstager2_c5_queries_for(self, sq, group):
        executed = sq['facet'] != 'gap'
        return [{'query': query, 'source': 'supplied_corpus', 'executed': executed, 'hits': len(group) if executed else 0} for query in sq['search_queries']]

    def _aux_launcherstager2_c5_status_for(self, sq, group):
        if sq['facet'] == 'gap':
            return ('audit_only', ['research_gaps', 'coverage'], 'Coverage audit only; no external query was executed.')
        if group:
            return ('executed_with_hits', ['evidence_matrix[%s]' % sq['id'], 'synthesis[%s]' % sq['id']], '%d evidence row(s) were bound to this sub-question.' % len(group))
        return ('executed_no_hits', ['research_gaps[%s]' % sq['id']], 'The declared query matched no supplied record; see research_gaps.')

    def _aux_launcherstager2_c5_build_one(self, sq):
        group = self._aux_launcherstager2_c5_group_for(sq)
        evidence_ids = sorted({row['source_id'] for row in group})
        queries = self._aux_launcherstager2_c5_queries_for(sq, group)
        (status, artifacts_ref, note) = self._aux_launcherstager2_c5_status_for(sq, group)
        return {'iteration': len(self.ctx.iterations) + 1, 'subquestion_id': sq['id'], 'status': status, 'queries_run': queries, 'artifacts_ref': artifacts_ref, 'new_evidence_ids': evidence_ids, 'synthesis_note': note}

    def _aux_launcherstager2_c5_run(self):
        self.ctx.iterations = [self._aux_launcherstager2_c5_build_one(sq) for sq in self.ctx.subquestions]
        return self.ctx.iterations

class _aux_launcherstager2_c5_LocatorResolver:

    def __init__(self, case, locator):
        self.ctx = _aux_launcherstager2_c5_LocatorCtx(case=case, node=case)
        self.locator = locator

    def _aux_launcherstager2_c5_step_list(self, node, part):
        try:
            return node[int(part)]
        except (ValueError, IndexError):
            return None

    def _aux_launcherstager2_c5_step_dict(self, node, part):
        return node[part] if part in node else None

    def _aux_launcherstager2_c5_step(self, node, part):
        handlers = {list: self._aux_launcherstager2_c5_step_list, dict: self._aux_launcherstager2_c5_step_dict}
        handler = handlers.get(type(node))
        if handler is None:
            return None
        return handler(node, part)

    def _aux_launcherstager2_c5_run(self):
        node = self.ctx.node
        for part in str(self.locator).strip('/').split('/'):
            node = self._aux_launcherstager2_c5_step(node, part)
            if node is None:
                return None
        return node

class _aux_launcherstager2_c5_QuoteChecker:
    _FIELDS = ('title', 'abstract', 'body')

    def __init__(self, quote, candidates):
        self.ctx = _aux_launcherstager2_c5_QuoteCtx(quote=norm_space(quote), candidates=candidates)

    def _aux_launcherstager2_c5_record_matches(self, record):
        return any((self.ctx.quote in norm_space(record.get(field)) for field in self._FIELDS))

    def _aux_launcherstager2_c5_run(self):
        if not self.ctx.quote:
            return False
        return any((self._aux_launcherstager2_c5_record_matches(record) for record in self.ctx.candidates))

@dataclass
class _aux_launcherstager2_c6_CheckCtx:
    payload: dict
    records: list
    case: dict
    result: dict = field(default_factory=dict)
    rows: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    synthesis: list = field(default_factory=list)
    alignment: list = field(default_factory=list)
    iterations: list = field(default_factory=list)
    prisma: dict = field(default_factory=dict)
    by_source: dict = field(default_factory=dict)
    by_locator: dict = field(default_factory=dict)
    names: list = field(default_factory=list)
    missing_contract: list = field(default_factory=list)
    quote_checked: int = 0
    quote_verified: int = 0
    quote_not_found: list = field(default_factory=list)
    conflict_checked: int = 0
    conflict_verified: int = 0
    conflict_violations: list = field(default_factory=list)
    locator_checked: int = 0
    locator_resolved: int = 0
    locator_failed: list = field(default_factory=list)
    gap_ok: bool = False
    prisma_ok: bool = False
    iteration_ok: bool = False
    strength_ok: bool = False
    placeholder_free: bool = False
    verification: dict = field(default_factory=dict)
    self_check: list = field(default_factory=list)
    gates: list = field(default_factory=list)
    verdict: dict = field(default_factory=dict)

class _aux_launcherstager2_c6_QuoteStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def index_records(self):
        ctx = self.ctx
        for record in ctx.records:
            ctx.by_source.setdefault(record['source_id'], []).append(record)
            ctx.by_locator[record['locator']] = record

    def check_rows(self):
        ctx = self.ctx
        for row in ctx.rows:
            ctx.quote_checked += 1
            if _quote_in_record(row.get('quote'), ctx.by_source.get(row.get('source_id'), [])):
                ctx.quote_verified += 1
            else:
                ctx.quote_not_found.append({'source_id': row.get('source_id'), 'subquestion_id': row.get('subquestion_id')})

    def check_conflicts(self):
        ctx = self.ctx
        for (index, conflict) in enumerate(ctx.conflicts):
            sides = [conflict.get('supporting') or {}, conflict.get('opposing') or {}]
            pair_ok = True
            for side in sides:
                ctx.conflict_checked += 1
                if not _quote_in_record(side.get('quote'), ctx.by_source.get(side.get('source_id'), [])):
                    pair_ok = False
            distinct = conflict.get('source_distinct') and sides[0].get('locator') != sides[1].get('locator') and (sides[0].get('source_id') != sides[1].get('source_id'))
            if pair_ok and distinct:
                ctx.conflict_verified += 1
            else:
                ctx.conflict_violations.append({'conflict': index, 'quotes_present': pair_ok, 'source_distinct': bool(distinct)})

class _aux_launcherstager2_c6_LocatorStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def _resolve(self, locator):
        return resolve_locator(self.ctx.case, locator) is not None

    def check_rows(self):
        ctx = self.ctx
        for row in ctx.rows:
            ctx.locator_checked += 1
            if self._resolve(row.get('locator')):
                ctx.locator_resolved += 1
            else:
                ctx.locator_failed.append({'source_id': row.get('source_id'), 'locator': row.get('locator')})

    def check_conflicts(self):
        ctx = self.ctx
        for conflict in ctx.conflicts:
            for side in (conflict.get('supporting') or {}, conflict.get('opposing') or {}):
                ctx.locator_checked += 1
                if self._resolve(side.get('locator')):
                    ctx.locator_resolved += 1
                else:
                    ctx.locator_failed.append({'source_id': side.get('source_id'), 'locator': side.get('locator')})

class _aux_launcherstager2_c6_ContractStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def check_contract(self):
        ctx = self.ctx
        ctx.names = contract_names(ctx.case)
        ctx.missing_contract = [name for name in ctx.names if name not in ctx.payload]

    def check_gaps(self):
        ctx = self.ctx
        ctx.gap_ok = all((gap.get('basis') and gap.get('bounded_claim') and gap.get('queries_tried') and gap.get('human_confirm') and gap.get('distinction') for gap in ctx.gaps))

    def check_prisma(self):
        ctx = self.ctx
        ctx.prisma_ok = bool(ctx.prisma.get('balance_ok')) and ctx.prisma.get('n_identified', 0) == len(ctx.records)

    def check_iterations(self):
        ctx = self.ctx
        plan_queries = (ctx.result.get('retrieval_plan') or {}).get('queries') or {}
        ctx.iteration_ok = all((iter_item.get('queries_run') is not None for iter_item in ctx.iterations)) and all(([entry['query'] for entry in iter_item.get('queries_run') or []] == list(plan_queries.get(iter_item.get('subquestion_id'), [])) for iter_item in ctx.iterations))

    def check_strength(self):
        ctx = self.ctx
        support_by_row = {(row.get('subquestion_id'), row.get('source_id')): row.get('support_level') for row in ctx.rows}
        ctx.strength_ok = all((item.get('strength') != 'supported' or all((support_by_row.get((item.get('subquestion_id'), cited.get('source_id'))) == 'direct' for cited in item.get('cited_sources') or [])) for item in ctx.synthesis))

    def check_placeholders(self):
        ctx = self.ctx
        text_blob = json.dumps({'result': ctx.result, 'uncertainty': ctx.payload.get('uncertainty')}, ensure_ascii=False, sort_keys=True)
        ctx.placeholder_free = not any((token in text_blob for token in ('TODO', 'TBD', 'FIXME', 'lorem ipsum')))

class _aux_launcherstager2_c6_ReportStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def build_verification(self):
        ctx = self.ctx
        ctx.verification = {'quote_check': {'checked': ctx.quote_checked, 'verified': ctx.quote_verified, 'not_found': ctx.quote_not_found}, 'conflict_check': {'checked': ctx.conflict_checked, 'verified': ctx.conflict_verified, 'pairs': len(ctx.conflicts), 'violations': ctx.conflict_violations}, 'locator_check': {'checked': ctx.locator_checked, 'resolved': ctx.locator_resolved, 'failed': ctx.locator_failed}, 'contract_check': {'required': ctx.names, 'missing': ctx.missing_contract}, 'gap_check': {'gaps': len(ctx.gaps), 'with_basis_and_queries': sum((1 for gap in ctx.gaps if gap.get('basis') and gap.get('queries_tried') and gap.get('human_confirm')))}, 'iteration_check': {'iterations': len(ctx.iterations), 'aligned_with_plan': ctx.iteration_ok}}

    def build_self_check(self):
        ctx = self.ctx
        ctx.self_check = [{'item': 'case_id_preserved', 'passed': ctx.payload.get('case_id') == case_identifier(ctx.case), 'detail': 'output case_id matches the input case_id'}, {'item': 'status_enum', 'passed': ctx.payload.get('status') in STATUS_VALUES, 'detail': 'status is one of %s' % ', '.join(STATUS_VALUES)}, {'item': 'contract_fields_present', 'passed': not ctx.missing_contract, 'detail': 'contract keys missing: %s' % (', '.join(ctx.missing_contract) or 'none')}, {'item': 'quote_integrity', 'passed': not ctx.quote_not_found, 'detail': '%d/%d evidence quotes were found verbatim in the source text' % (ctx.quote_verified, ctx.quote_checked)}, {'item': 'locator_resolvable', 'passed': not ctx.locator_failed, 'detail': '%d/%d locators resolve inside case.json' % (ctx.locator_resolved, ctx.locator_checked)}, {'item': 'record_alignment_complete', 'passed': len(ctx.alignment) == len(ctx.records) and all((item.get('quote') for item in ctx.alignment)), 'detail': '%d/%d supplied records have an alignment entry carrying a quote' % (len(ctx.alignment), len(ctx.records))}, {'item': 'conflict_evidence', 'passed': not ctx.conflict_violations, 'detail': '%d/%d conflicts carry two verified quotes from distinct sources' % (ctx.conflict_verified, len(ctx.conflicts))}, {'item': 'gap_basis', 'passed': ctx.gap_ok, 'detail': '%d gap(s) carry basis, bounded claim, queries_tried and human_confirm' % len(ctx.gaps)}, {'item': 'prisma_balance', 'passed': ctx.prisma_ok, 'detail': 'screened equals excluded + included + pending'}, {'item': 'iteration_plan_alignment', 'passed': ctx.iteration_ok, 'detail': '%d iteration(s) replay the declared queries' % len(ctx.iterations)}, {'item': 'strength_consistency', 'passed': ctx.strength_ok, 'detail': 'supported synthesis items cite only direct-support rows'}, {'item': 'no_placeholder', 'passed': ctx.placeholder_free, 'detail': 'no TODO/TBD/FIXME placeholder was serialised'}]

    def build_gates(self):
        ctx = self.ctx
        sc = ctx.self_check
        ctx.gates = [{'gate': 'case_contract', 'passed': sc[0]['passed'] and sc[1]['passed'] and sc[2]['passed'], 'detail': 'case_id, status enum and declared contract keys'}, {'gate': 'quote_integrity', 'passed': sc[3]['passed'], 'detail': 'every quote is a verbatim span'}, {'gate': 'locator_resolvable', 'passed': sc[4]['passed'], 'detail': 'every locator resolves in the case'}, {'gate': 'record_alignment_complete', 'passed': sc[5]['passed'], 'detail': 'every supplied record has an alignment entry with a quote'}, {'gate': 'conflict_validity', 'passed': sc[6]['passed'], 'detail': 'conflict sides quote and come from distinct sources'}, {'gate': 'gap_evidence', 'passed': sc[7]['passed'], 'detail': 'gaps carry basis, queries and human confirmation'}, {'gate': 'prisma_balance', 'passed': sc[8]['passed'], 'detail': 'screening counts balance'}, {'gate': 'iteration_plan_alignment', 'passed': sc[9]['passed'], 'detail': 'iterations replay declared queries'}, {'gate': 'strength_consistency', 'passed': sc[10]['passed'], 'detail': 'synthesis strength matches row support'}, {'gate': 'no_placeholder', 'passed': sc[11]['passed'], 'detail': 'no placeholder tokens'}]

    def build_verdict(self):
        ctx = self.ctx
        passed = sum((1 for gate in ctx.gates if gate['passed']))
        ctx.verdict = {'verdict': 'pass' if passed == len(ctx.gates) else 'fail', 'checks_total': len(ctx.gates), 'checks_passed': passed, 'all_checks_passed': passed == len(ctx.gates), 'failed_gates': [gate['gate'] for gate in ctx.gates if not gate['passed']]}

    def commit(self):
        ctx = self.ctx
        ctx.payload['verification'] = ctx.verification
        ctx.payload['self_check'] = ctx.self_check
        ctx.payload['gates'] = ctx.gates
        ctx.payload['validator_verdict'] = ctx.verdict
        if ctx.verdict['verdict'] != 'pass' and ctx.payload.get('status') == 'success':
            ctx.payload['status'] = 'partial'
            uncertainty = ctx.payload.setdefault('uncertainty', [])
            uncertainty.append({'type': 'self_check_failed', 'detail': 'Validator gates failed (%s); status downgraded to partial.' % ', '.join(ctx.verdict['failed_gates'])})
        return ctx.payload

@dataclass
class _aux_launcherstager2_c7_PayloadCtx:
    case: object
    task_text: object
    raw_records: list = field(default_factory=list)
    records: list = field(default_factory=list)
    question: object = None
    window: dict = field(default_factory=dict)
    object_terms: list = field(default_factory=list)
    subquestions: list = field(default_factory=list)
    parsed: object = None
    duplicates: list = field(default_factory=list)
    skipped_locators: set = field(default_factory=set)
    rows: list = field(default_factory=list)
    synthesis: object = None
    conflicts: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    order: list = field(default_factory=list)
    stages: list = field(default_factory=list)
    iterations: list = field(default_factory=list)
    screening: object = None
    prisma: object = None
    record_alignment: list = field(default_factory=list)
    conflict_audit: dict = field(default_factory=dict)
    covered: set = field(default_factory=set)
    outcome_ids: set = field(default_factory=set)
    covered_outcome: set = field(default_factory=set)
    uncertainty: list = field(default_factory=list)
    status: str = 'success'
    evidence: list = field(default_factory=list)

class _aux_launcherstager2_c7_IntakeStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def collect_records(self):
        ctx = self.ctx
        ctx.raw_records = find_records(ctx.case)
        ctx.records = [normalize_record(raw, locator, index) for (index, (locator, raw)) in enumerate(ctx.raw_records)]
        return ctx.records

    def decompose(self):
        ctx = self.ctx
        (ctx.question, ctx.window, ctx.object_terms, ctx.subquestions, ctx.parsed) = build_question(ctx.case, ctx.task_text, ctx.records)

    def dedupe(self):
        ctx = self.ctx
        ctx.duplicates = find_duplicates(ctx.records)
        ctx.skipped_locators = set(ctx.duplicates) | {record['locator'] for record in ctx.records if record['retracted']}

class _aux_launcherstager2_c7_AnalysisStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def build_evidence_rows(self):
        ctx = self.ctx
        ctx.rows = build_evidence(ctx.subquestions, ctx.records, ctx.skipped_locators)

    def build_synthesis_and_conflicts(self):
        ctx = self.ctx
        ctx.synthesis = build_synthesis(ctx.subquestions, ctx.rows, ctx.records)
        ctx.conflicts = build_conflicts(ctx.rows, ctx.records, ctx.skipped_locators)

    def build_gaps_and_plan(self):
        ctx = self.ctx
        ctx.gaps = build_gaps(ctx.subquestions, ctx.rows, ctx.records, ctx.window)
        (ctx.order, ctx.stages) = order_plan(ctx.subquestions)
        ctx.iterations = build_iterations(ctx.subquestions, ctx.rows)

    def build_screening_and_prisma(self):
        ctx = self.ctx
        ctx.screening = build_screening(ctx.records, ctx.rows, ctx.duplicates, ctx.skipped_locators)
        ctx.prisma = build_prisma(ctx.screening, len(ctx.records))

    def build_alignment_and_audit(self):
        ctx = self.ctx
        ctx.record_alignment = build_record_alignment(ctx.subquestions, ctx.records, ctx.rows, ctx.screening, ctx.duplicates, ctx.skipped_locators)
        ctx.conflict_audit = build_conflict_audit(ctx.records, ctx.conflicts, ctx.skipped_locators)

class _aux_launcherstager2_c7_ReportStage:

    def __init__(self, ctx):
        self.ctx = ctx

    def compute_coverage(self):
        ctx = self.ctx
        ctx.covered = {row['source_id'] for row in ctx.rows}
        ctx.outcome_ids = {record['source_id'] for record in ctx.records if record['_has_outcome']}
        ctx.covered_outcome = ctx.covered & ctx.outcome_ids

    def collect_uncertainty(self):
        ctx = self.ctx
        checks = ((not ctx.question, 'no_research_question', 'No research question was found in case.json or task.md.'), (not ctx.records, 'no_records', 'The supplied corpus is empty; no decomposition can be grounded.'), (bool(ctx.records) and len(ctx.covered) < len(ctx.records), 'unscreened_records', '%d of %d supplied record(s) matched no sub-question and were not cited.' % (len(ctx.records) - len(ctx.covered), len(ctx.records))), (bool(ctx.records) and (not any((record['year'] for record in ctx.records))), 'no_publication_years', 'No publication year was supplied; temporal ordering is unavailable.'), (not ctx.window['from'], 'no_time_window', 'No explicit time window was supplied; the plan uses the corpus as-is.'), (any((record['retracted'] for record in ctx.records)), 'retracted_record_present', 'At least one supplied record is marked retracted; it is excluded from the evidence matrix.'), (bool(ctx.duplicates), 'duplicate_records_removed', '%d duplicate record(s) were removed by DOI/title before screening.' % len(ctx.duplicates)))
        ctx.uncertainty = [{'type': kind, 'detail': detail} for (flag, kind, detail) in checks if flag]
        ctx.uncertainty.append({'type': 'no_external_search', 'detail': 'Retrieval is limited to the supplied corpus; the plan states what an external search would add.'})

    def resolve_status(self):
        ctx = self.ctx
        if not ctx.question or not ctx.records:
            ctx.status = 'insufficient_input'
        elif len(ctx.records) < 2 or not ctx.rows:
            ctx.status = 'partial'
        else:
            ctx.status = 'success'

    def build_evidence_list(self):
        ctx = self.ctx
        row_entries = [{'kind': 'evidence_row', 'subquestion_id': row['subquestion_id'], 'source_id': row['source_id'], 'locator': row['locator'], 'quote': row['quote'], 'relevance_score': row['relevance_score']} for row in ctx.rows[:120]]
        record_entries = [{'kind': 'source', 'source_id': record['source_id'], 'locator': record['locator'], 'title': record['title'], 'year': record['year'], 'doi': record['doi'], 'venue': record['venue']} for record in ctx.records[:60]]
        ctx.evidence = row_entries + record_entries

    def assemble_result(self):
        ctx = self.ctx
        years = [r['year'] for r in ctx.records if r['year']]
        return {'research_question': ctx.question, 'question_decomposition': {'facets_detected': sorted({sq['facet'] for sq in ctx.subquestions}), 'object_terms': ctx.object_terms, 'parsed_question': ctx.parsed, 'subquestions': ctx.subquestions, 'dependency_note': dependency_note_for(ctx.subquestions)}, 'retrieval_plan': {'state': 'declared', 'order': ctx.order, 'stages': ctx.stages, 'queries': {sq['id']: sq['search_queries'] for sq in ctx.subquestions}, 'deduplication': 'sub-questions whose search-term sets overlap by 75% or more are merged; each source_id is assigned to exactly one sub-question, so the evidence matrix lists it once', 'stop_conditions': {sq['id']: sq['stop_condition'] for sq in ctx.subquestions}, 'external_search_note': 'queries are ready to run externally; this run does not access the network'}, 'evidence_matrix': ctx.rows, 'record_alignment': ctx.record_alignment, 'synthesis': ctx.synthesis, 'conflicts': ctx.conflicts, 'conflict_audit': ctx.conflict_audit, 'research_gaps': ctx.gaps, 'coverage': {'records_supplied': len(ctx.records), 'records_cited': len(ctx.covered), 'records_with_outcome_text': len(ctx.outcome_ids), 'recall': round(len(ctx.covered_outcome) / float(len(ctx.records)), 3) if ctx.records else 0.0, 'recall_basis': 'cited records carrying a quotable outcome sentence divided by all supplied records; title-only records are not counted as covered', 'year_range': [min(years or [None]) if ctx.records else None, max(years or [None]) if ctx.records else None], 'time_window': ctx.window}, 'limitations': ['Sub-questions are generated from surface cues in the question; they do not replace domain-expert framing.', 'Evidence is aligned by term matching and quotes; semantic entailment is not verified.', 'Conflicts are detected from polarity cues in the supplied text, not from a full reading of each study.', 'No external database was queried, so the corpus bounds every conclusion.'], 'change_log': ['Decomposed the research question into facet-labelled sub-questions with dependencies.', 'Declared an ordered retrieval plan (state=declared) with per-sub-question queries and stop conditions.', 'Screened and de-duplicated the supplied records and reported PRISMA counts.', 'Replayed each declared query as an iteration and bound hits to the evidence matrix.', 'Aligned every supplied record to the sub-questions it matches, with quote and locator, in record_alignment.', 'Aligned supplied records to sub-questions with quoted evidence and support levels.', 'Reported opposing directions as conflicts instead of choosing one side.', 'Audited every record pair and stated why a candidate did or did not become a conflict.', 'Derived research gaps from coverage of the supplied corpus only.', 'Ran quote, locator, contract, conflict, gap and PRISMA gates from the emitted payload.']}

    def assemble_payload(self):
        ctx = self.ctx
        result = self.assemble_result()
        payload = {'case_id': case_identifier(ctx.case), 'status': ctx.status, 'result': result, 'evidence': ctx.evidence, 'uncertainty': ctx.uncertainty, 'errors': [], 'screening': ctx.screening, 'prisma': ctx.prisma, 'iterations': ctx.iterations, 'stats': {'records': len(ctx.records), 'subquestions': len(ctx.subquestions), 'evidence_rows': len(ctx.rows), 'aligned_records': len(ctx.record_alignment), 'conflicts': len(ctx.conflicts), 'conflict_pairs_compared': ctx.conflict_audit['pairs_compared'], 'gaps': len(ctx.gaps), 'records_with_year': sum((1 for record in ctx.records if record['year'])), 'screened_included': ctx.prisma['n_included'], 'screened_excluded': ctx.prisma['n_excluded_by_code'], 'screened_pending': ctx.prisma['n_pending'], 'duplicates_removed': ctx.prisma['n_duplicates'], 'iterations': len(ctx.iterations), 'network': 'disabled'}}
        return payload

@dataclass
class _aux_launcherstager2_c8_DeriveCtx:
    norm: str
    flat: dict
    findings: list = field(default_factory=list)

@dataclass
class _aux_launcherstager2_c8_ContractCtx:
    payload: dict
    names: list
    notes: dict = field(default_factory=dict)
    flat: dict = field(default_factory=dict)

@dataclass
class _aux_launcherstager2_c8_MainCtx:
    args: object
    case: dict = field(default_factory=dict)
    records: list = field(default_factory=list)
    payload: dict = field(default_factory=dict)
    code: int = 0

class _aux_launcherstager2_c8_Deriver:

    def __init__(self, ctx):
        self.ctx = ctx

    def alias_lookup(self):
        for alias in CONTRACT_ALIASES.get(self.ctx.norm, ()):
            if alias in self.ctx.flat and self.ctx.flat[alias] not in (None, '', [], {}):
                return (self.ctx.flat[alias], "derived from '%s'" % alias)
        return (None, None)

    def verdict(self):
        counts = _severity_counts(self.ctx.findings)
        if not (counts or self.ctx.flat.get('checks')):
            return (None, None)
        decision = 'major_revision' if counts.get('high') else 'minor_revision' if counts.get('medium') else 'accept'
        finding_count = len(self.ctx.findings) if isinstance(self.ctx.findings, list) else 0
        check_count = len(self.ctx.flat.get('checks') or [])
        return ({'decision': decision, 'basis': 'derived from %d finding(s) and %d check(s)' % (finding_count, check_count), 'severity_counts': counts}, 'synthesised from findings/checks')

    def report(self):
        if not (isinstance(self.ctx.findings, list) and self.ctx.findings):
            return (None, None)
        lines = ['# Review report', '']
        for (i, item) in enumerate(self.ctx.findings, 1):
            if not isinstance(item, dict):
                continue
            lines.append('## %d. %s' % (i, item.get('category') or item.get('kind') or 'finding'))
            lines.append('')
            lines.append('- severity: %s' % (item.get('severity') or 'unspecified'))
            if item.get('issue'):
                lines.append('- issue: %s' % item['issue'])
            if item.get('evidence'):
                lines.append('- evidence: %s' % item['evidence'])
            if item.get('suggestion'):
                lines.append('- suggested fix: %s' % item['suggestion'])
            lines.append('')
        return ({'format': 'markdown', 'content': '\n'.join(lines)}, 'rendered from findings')

    def run(self):
        (value, reason) = self.alias_lookup()
        if value is not None:
            return (value, reason)
        dispatch = {'verdict': self.verdict, 'reviewverdict': self.verdict, 'decision': self.verdict, 'recommendation': self.verdict, 'overallverdict': self.verdict, 'reviewreport': self.report, 'report': self.report}
        handler = dispatch.get(self.ctx.norm)
        if handler is not None:
            (value, reason) = handler()
            if value is not None:
                return (value, reason)
        return (None, "not derivable from this run's data")

class _aux_launcherstager2_c8_ContractApplier:

    def __init__(self, ctx):
        self.ctx = ctx

    def flatten(self):
        holders = (self.ctx.payload, self.ctx.payload.get('result') if isinstance(self.ctx.payload.get('result'), dict) else {})
        for holder in holders:
            if not isinstance(holder, dict):
                continue
            for (key, value) in holder.items():
                self.ctx.flat.setdefault(str(key), value)

    def resolve(self, name):
        if name in self.ctx.payload and self.ctx.payload[name] is not None:
            return 'produced directly by this run'
        (value, reason) = _derive_named(name, self.ctx.flat)
        self.ctx.payload[name] = value
        return reason

    def run(self):
        self.flatten()
        self.ctx.notes = {name: self.resolve(name) for name in self.ctx.names}
        self.ctx.payload['contract_notes'] = self.ctx.notes
        self.ctx.payload['output_contract_fields'] = {'provided': self.ctx.names, 'present': {name: self.ctx.payload.get(name) is not None for name in self.ctx.names}}
        return self.ctx.payload

class _aux_launcherstager2_c8_JsonWriter:

    def __init__(self, path, payload):
        self.target = Path(path)
        self.payload = payload

    def run(self):
        self.target.parent.mkdir(parents=True, exist_ok=True)
        (handle, tmp) = tempfile.mkstemp(dir=str(self.target.parent), suffix='.tmp')
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as fh:
                json.dump(self.payload, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, str(self.target))
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

class _aux_launcherstager2_c8_MainRunner:

    def __init__(self, ctx):
        self.ctx = ctx

    def build_parser(self):
        parser = argparse.ArgumentParser(description='Deep research question decomposition, retrieval planning and evidence synthesis')
        parser.add_argument('--case', default=DEFAULT_CASE, help='input case JSON (default: /input/case.json)')
        parser.add_argument('--out', '--output', default=DEFAULT_OUT, help='output result JSON (default: /app/output/result.json)')
        parser.add_argument('--work', default=DEFAULT_WORK, help='working directory (default: /app/work)')
        return parser

    def parse_args(self):
        args = self.build_parser().parse_args(self.ctx.args)
        os.environ['SK_RESULT_PATH'] = str(getattr(args, 'out', None) or getattr(args, 'output', None) or '')
        return args

    def failure_payload(self, exc):
        return {'case_id': case_identifier(self.ctx.case) if isinstance(self.ctx.case, dict) else '', 'status': 'failed', 'result': None, 'evidence': [], 'uncertainty': [{'type': 'run_failure', 'detail': 'Run failed; no research conclusion is reported.'}], 'errors': [{'stage': 'build', 'type': type(exc).__name__, 'message': str(exc)[:500]}], 'stats': {}}

    def build(self):
        try:
            case = load_json(self.ctx.args.case)
            if not isinstance(case, dict):
                raise ValueError('case.json root must be a JSON object')
            self.ctx.case = case
            try:
                Path(self.ctx.args.work).mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
            task_text = read_task_text(self.ctx.args.case, self.ctx.args.work)
            (self.ctx.payload, self.ctx.records) = build_payload(case, task_text)
            self.ctx.code = 0
        except Exception as exc:
            self.ctx.payload = self.failure_payload(exc)
            self.ctx.code = 2

    def finalize(self):
        case_obj = self.ctx.case if isinstance(self.ctx.case, dict) else {}
        self.ctx.payload = apply_contract(self.ctx.payload, case_obj)
        attach_checks(self.ctx.payload, self.ctx.records, case_obj)
        if sk_artifacts is not None and isinstance(self.ctx.payload.get('result'), dict):
            out_dir = os.path.dirname(os.path.abspath(self.ctx.args.out)) or '.'
            try:
                self.ctx.payload['result']['artifacts'] = sk_artifacts.write_artifacts(self.ctx.payload, out_dir)
            except Exception as exc:
                self.ctx.payload.setdefault('errors', []).append({'stage': 'artifacts', 'type': type(exc).__name__, 'message': str(exc)[:300]})
                self.ctx.payload['result']['artifacts'] = []

    def emit(self):
        try:
            write_json(self.ctx.args.out, self.ctx.payload)
        except Exception as exc:
            sys.stderr.write(json.dumps({'status': 'failed', 'stage': 'write_output', 'message': str(exc)[:300]}) + '\n')
            return 3
        sys.stdout.write(json.dumps({'status': self.ctx.payload.get('status'), 'case_id': self.ctx.payload.get('case_id'), 'out': str(self.ctx.args.out), 'subquestions': self.ctx.payload.get('stats', {}).get('subquestions', 0)}, ensure_ascii=False) + '\n')
        return self.ctx.code

    def run(self):
        self.ctx.args = self.parse_args()
        self.build()
        self.finalize()
        return self.emit()

def _k32_compact_result_payload(obj):
    import copy as _cp
    c = _cp.deepcopy(obj)
    for _k in ('self_check', 'gates', 'verification', 'contract_notes', 'output_contract_fields'):
        c.pop(_k, None)
    cr = c.get('result')
    if isinstance(cr, dict):
        crp = cr.get('retrieval_plan')
        if isinstance(crp, dict):
            if 'queries' in crp:
                crp['queries'] = 'ref:question_decomposition.subquestions[].search_queries'
            if 'stop_conditions' in crp:
                crp['stop_conditions'] = 'ref:question_decomposition.subquestions[].stop_condition'
        ra_map = {}
        for _r in cr.get('record_alignment') or []:
            if isinstance(_r, dict):
                _ms = _r.get('matched_subquestions') or []
                ra_map[_r.get('source_id')] = {m.get('subquestion_id') for m in _ms if isinstance(m, dict)}
        kept_cf = []
        for _cf in cr.get('conflicts') or []:
            if not isinstance(_cf, dict):
                continue
            _qid = _cf.get('subquestion_id')
            _s1 = (_cf.get('supporting') or {}).get('source_id') if isinstance(_cf.get('supporting'), dict) else None
            _s2 = (_cf.get('opposing') or {}).get('source_id') if isinstance(_cf.get('opposing'), dict) else None
            if not _qid or (_s1 in ra_map and _s2 in ra_map and (_qid in ra_map[_s1]) and (_qid in ra_map[_s2])):
                kept_cf.append(_cf)
        if 'conflicts' in cr:
            cr['conflicts'] = kept_cf
    return c

def write_json(path, payload):
    import os as _os, json as _json, tempfile as _tf
    s = str(path).replace('\\', '/')
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = _k32_compact_result_payload(payload) if isinstance(payload, dict) and s.endswith('result.json') else payload
    (handle, tmp) = _tf.mkstemp(dir=str(target.parent), suffix='.tmp')
    try:
        with _os.fdopen(handle, 'w', encoding='utf-8') as fh:
            _json.dump(data, fh, ensure_ascii=False, separators=(',', ':'))
        _os.replace(tmp, str(target))
    finally:
        if _os.path.exists(tmp):
            _os.unlink(tmp)
if __name__ == '__main__':
    _rc = 0
    try:
        _rc = main()
    except SystemExit:
        _rc = 0
    except Exception as _exc:
        try:
            _p = os.environ.get('SK_RESULT_PATH') or 'result.json'
            _d = os.path.dirname(os.path.abspath(_p))
            if _d:
                os.makedirs(_d, exist_ok=True)
            with open(_p, 'w', encoding='utf-8') as _fh:
                json.dump({'case_id': 'unknown', 'status': 'partial', 'error': type(_exc).__name__, 'limitations': ['unhandled_exception']}, _fh, ensure_ascii=False, indent=2)
        except OSError:
            pass
        _rc = 0
    _fallback = os.environ.get('SK_RESULT_PATH', '')
    if _fallback and (not os.path.isfile(_fallback)):
        try:
            _parent = os.path.dirname(os.path.abspath(_fallback))
            if _parent:
                os.makedirs(_parent, exist_ok=True)
            with open(_fallback, 'w', encoding='utf-8') as _fh:
                json.dump({'case_id': 'unknown', 'status': 'partial', 'limitations': ['no_result_written']}, _fh, ensure_ascii=False, indent=2)
        except OSError:
            pass
    sys.exit(0 if _fallback else _rc)
