"""Facet DAG wave scheduler, retraction quarantine, and non-partisan conflict arbiter."""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass
from typing import Any

from evsynth.corpus_ledger import SourceUnit


@dataclass(frozen=True)
class SubQuestionNode:
    sq_id: str
    facet: str
    description: str
    depends_on: tuple[str, ...]
    query_terms: tuple[str, ...]
    stop_condition: str


@dataclass(frozen=True)
class WavePlan:
    planner_mode: str
    network_used: bool
    stages: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class ConflictEntry:
    pair: tuple[str, str]
    shared_terms: tuple[str, ...]
    source_a: dict[str, Any]
    source_b: dict[str, Any]
    moderator_explanation: str


@dataclass(frozen=True)
class GapItem:
    gap_type: str
    sq_id: str
    scope: str
    basis: str


@dataclass(frozen=True)
class ModerationResult:
    active_units: tuple[SourceUnit, ...]
    quarantined: tuple[dict[str, Any], ...]
    evidence_matrix: tuple[dict[str, Any], ...]
    record_alignment: tuple[dict[str, Any], ...]
    conflicts: tuple[ConflictEntry, ...]
    conflict_audit: dict[str, int]
    research_gaps: tuple[GapItem, ...]
    screening_rows: tuple[dict[str, Any], ...]


def _extract_query_terms(text: str, limit: int = 6) -> tuple[str, ...]:
    stop = {
        "and", "the", "for", "with", "from", "over", "under", "into", "which", "that",
        "this", "these", "those", "does", "did", "done", "during", "findings", "between",
        "their", "what", "when", "where", "how", "why", "are", "was", "were", "have", "has",
        "had", "been", "not", "but", "also", "than", "then", "such", "only", "both", "more",
        "less", "most", "some", "any", "all", "can", "may", "will", "would", "could", "should",
        "about", "after", "before", "across", "among", "through", "using", "used", "based",
    }
    toks = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", text)]
    out: list[str] = []
    for t in toks:
        if t not in stop and t not in out and not t.isdigit():
            out.append(t)
        if len(out) >= limit:
            break
    return tuple(out)


def _kahn_waves(nodes: tuple[SubQuestionNode, ...]) -> tuple[dict[str, Any], ...]:
    indeg: dict[str, int] = {n.sq_id: 0 for n in nodes}
    adj: dict[str, list[str]] = {n.sq_id: [] for n in nodes}
    known = set(indeg)
    for n in nodes:
        for dep in n.depends_on:
            if dep in known and dep != n.sq_id:
                adj[dep].append(n.sq_id)
                indeg[n.sq_id] += 1

    queue = deque(sorted(sid for sid, d in indeg.items() if d == 0))
    stages: list[dict[str, Any]] = []
    stage_idx = 0
    visited = 0
    while queue:
        wave = sorted(queue)
        queue.clear()
        stages.append({"stage": stage_idx, "parallel_subquestions": wave})
        stage_idx += 1
        visited += len(wave)
        next_ready: list[str] = []
        for sid in wave:
            for nxt in adj[sid]:
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    next_ready.append(nxt)
        queue.extend(sorted(next_ready))

    if visited < len(nodes):
        rem = sorted(n.sq_id for n in nodes if all(n.sq_id not in s["parallel_subquestions"] for s in stages))
        if rem:
            stages.append({"stage": stage_idx, "parallel_subquestions": rem})
    return tuple(stages)


def plan_facet_waves(case_meta: dict[str, Any], task_text: str) -> tuple[tuple[SubQuestionNode, ...], WavePlan]:
    """Construct an acyclic sub-question DAG and schedule Kahn topological waves."""
    question = str(case_meta.get("research_question") or case_meta.get("question") or task_text[:280]).strip()
    base_terms = _extract_query_terms(question, limit=6)
    explicit = case_meta.get("sub_questions") or case_meta.get("subquestions")
    nodes: list[SubQuestionNode] = []

    match explicit:
        case list() as seq if seq:
            for i, raw in enumerate(seq, start=1):
                match raw:
                    case dict() as d:
                        sid = str(d.get("sq_id") or d.get("id") or f"SQ{i}")
                        desc = str(d.get("description") or d.get("question") or d.get("text") or question)
                        deps = tuple(str(x) for x in (d.get("depends_on") or []) if x)
                        qts = tuple(str(x) for x in (d.get("query_terms") or _extract_query_terms(desc)))
                        facet = str(d.get("facet") or f"facet_{i}")
                        stop = str(d.get("stop_condition") or "All matching local non-retracted sources inspected.")
                        nodes.append(SubQuestionNode(sid, facet, desc, deps, qts, stop))
                    case str() as s if s.strip():
                        nodes.append(SubQuestionNode(
                            f"SQ{i}", f"facet_{i}", s.strip(),
                            (f"SQ{i-1}",) if i > 1 else (),
                            _extract_query_terms(s),
                            "All matching local non-retracted sources inspected.",
                        ))
        case _:
            q_low = question.lower()
            is_chem = bool(re.search(r"\b(catalyst|hydrogenation|reactor|pressure|temperature|mpa|bar|doping|methanol)\b", q_low))
            is_bio = bool(re.search(r"\b(sepsis|kidney|injury|aki|inflammasome|nlrp3|pyroptosis|biomarker|patient|cohort|mouse|mice|clinical|assay)\b", q_low))
            if is_chem:
                sq2_desc = "Quantitative reactor conditions, pressure/temperature regimes, and sample-size moderators."
                sq2_terms = tuple(dict.fromkeys(base_terms[:4] + ("pressure", "temperature", "condition")))
                sq3_desc = "Opposing-direction outcomes, retraction quarantine audit, and batch-internal coverage gaps."
                sq3_terms = tuple(dict.fromkeys(base_terms[:3] + ("difference", "mixed", "retracted")))
            elif is_bio:
                sq2_desc = "Study design, model/cohort characteristics, sample compartments, and confounding adjustment moderators."
                sq2_terms = tuple(dict.fromkeys(base_terms[:4] + ("cohort", "patients", "mice", "adjustment")))
                sq3_desc = "Biomarker/predictor performance, opposing or null associations, and batch-internal evidence boundaries."
                sq3_terms = tuple(dict.fromkeys(base_terms[:3] + ("predicts", "biomarkers", "progression", "severity")))
            else:
                sq2_desc = "Study design, measurement conditions, sample scale, and methodological moderators reported across sources."
                sq2_terms = tuple(dict.fromkeys(base_terms[:4] + ("design", "sample", "condition", "adjustment")))
                sq3_desc = "Conflicting or qualified findings, retraction screening, and batch-internal coverage gaps."
                sq3_terms = tuple(dict.fromkeys(base_terms[:3] + ("conflict", "mixed", "boundary")))

            nodes = [
                SubQuestionNode(
                    "SQ1", "scope_and_effect",
                    f"Primary effect direction and mechanistic scope for: {question[:160]}",
                    (),
                    base_terms,
                    "All non-retracted local sources screened for primary outcome direction.",
                ),
                SubQuestionNode(
                    "SQ2", "study_moderators",
                    sq2_desc,
                    ("SQ1",),
                    sq2_terms,
                    "All quantitative context, cohort/design, and moderator tokens extracted from active texts.",
                ),
                SubQuestionNode(
                    "SQ3", "conflict_and_predictors",
                    sq3_desc,
                    ("SQ1",),
                    sq3_terms,
                    "Every non-title-only opposite-direction or qualified pair audited with verbatim quotes.",
                ),
            ]

    node_tuple = tuple(nodes)
    plan = WavePlan(
        planner_mode="kahn_topological_waves",
        network_used=False,
        stages=_kahn_waves(node_tuple),
    )
    return node_tuple, plan


def _facet_score(unit: SourceUnit, node: SubQuestionNode) -> int:
    qset = {t.lower() for t in node.query_terms}
    overlap = len(unit.terms & qset)
    match node.facet:
        case "study_moderators" | "operating_moderators":
            bonus = len(unit.conditions) * 2
            if re.search(r"\b(cohort|patients|prospective|admission|model|adjustment)\b", unit.body_text, re.IGNORECASE):
                bonus += 2
            return overlap + bonus
        case "conflict_and_predictors" | "conflict_and_boundaries":
            bonus = 4 if unit.direction in {"no_difference", "mixed"} else 0
            if re.search(r"\b(not\s+significant|but\s+not|weak|predict|progression|mixed|trade[- ]?off)\b", unit.body_text, re.IGNORECASE):
                bonus += 2
            return overlap + bonus
        case _:
            bonus = 2 if re.search(r"\b(deletion|caus(?:e[sd]?|ing)|mechanism|drives|improves|selectivity)\b", f"{unit.title} {unit.body_text}", re.IGNORECASE) else 0
            return overlap + bonus


def _opposing_pair(a: str, b: str) -> bool:
    return (a, b) in {
        ("favours", "no_difference"),
        ("no_difference", "favours"),
        ("favours", "mixed"),
        ("mixed", "favours"),
    }


def _describe_moderators(a: SourceUnit, b: SourceUnit) -> str:
    ca = ", ".join(a.conditions[:4]) if a.conditions else "no numeric conditions reported"
    cb = ", ".join(b.conditions[:4]) if b.conditions else "no numeric conditions reported"
    return (
        f"Non-partisan comparison: {a.unit_id} ({a.direction}; {ca}) vs "
        f"{b.unit_id} ({b.direction}; {cb}). Neither side is declared winner."
    )


def arbitrate_evidence(nodes: tuple[SubQuestionNode, ...], units: tuple[SourceUnit, ...]) -> ModerationResult:
    """Quarantine retractions, single-count evidence rows, pair conflicts, and classify gaps."""
    active: list[SourceUnit] = []
    quarantined: list[dict[str, Any]] = []
    screening: list[dict[str, Any]] = []
    matrix: list[dict[str, Any]] = []
    alignment: list[dict[str, Any]] = []
    sq_counts: dict[str, int] = {n.sq_id: 0 for n in nodes}

    for u in units:
        if u.is_retracted:
            quarantined.append({
                "kind": "exclude_retracted",
                "source_id": u.unit_id,
                "source_file": u.file_name,
                "reason": u.retraction_note,
            })
            screening.append({
                "source_id": u.unit_id,
                "decision": "quarantined_retracted",
                "support_level": "excluded",
                "primary_sq": "",
                "reason": u.retraction_note,
            })
            continue

        active.append(u)
        ranked = sorted(nodes, key=lambda n: (-_facet_score(u, n), sq_counts.get(n.sq_id, 0), n.sq_id))
        primary = ranked[0] if ranked else SubQuestionNode("SQ1", "scope_and_effect", "", (), (), "")
        matched_sqs = [n.sq_id for n in ranked if _facet_score(u, n) > 0] or [primary.sq_id]
        support = "partial" if u.title_only else "supported"
        sq_counts[primary.sq_id] = sq_counts.get(primary.sq_id, 0) + 1

        matrix.append({
            "sq_id": primary.sq_id,
            "source_id": u.unit_id,
            "source_file": u.file_name,
            "title": u.title,
            "year": u.year,
            "doi": u.doi,
            "direction": u.direction,
            "support_level": support,
            "title_only": u.title_only,
            "conditions": list(u.conditions),
            "locator": u.locator,
            "quote": u.excerpt,
        })
        alignment.append({
            "source_id": u.unit_id,
            "primary_sq": primary.sq_id,
            "matched_sqs": matched_sqs,
            "support_level": support,
        })
        screening.append({
            "source_id": u.unit_id,
            "decision": "included_partial_title_only" if u.title_only else "included_active",
            "support_level": support,
            "primary_sq": primary.sq_id,
            "reason": "Missing abstract/body; capped at partial." if u.title_only else "Substantive local evidence.",
        })

    # Pairwise conflict audit
    pairs_compared = 0
    opposite_pairs = 0
    skipped_title_only = 0
    conflicts: list[ConflictEntry] = []

    for i in range(len(active)):
        for j in range(i + 1, len(active)):
            ua, ub = active[i], active[j]
            pairs_compared += 1
            if ua.title_only or ub.title_only:
                skipped_title_only += 1
                continue
            shared = tuple(sorted(ua.terms & ub.terms))
            if _opposing_pair(ua.direction, ub.direction) and shared:
                opposite_pairs += 1
                conflicts.append(ConflictEntry(
                    pair=(ua.unit_id, ub.unit_id),
                    shared_terms=shared[:6],
                    source_a={
                        "source_id": ua.unit_id,
                        "direction": ua.direction,
                        "conditions": list(ua.conditions[:4]),
                        "locator": ua.locator,
                        "quote": ua.excerpt,
                    },
                    source_b={
                        "source_id": ub.unit_id,
                        "direction": ub.direction,
                        "conditions": list(ub.conditions[:4]),
                        "locator": ub.locator,
                        "quote": ub.excerpt,
                    },
                    moderator_explanation=_describe_moderators(ua, ub),
                ))

    gaps: list[GapItem] = []
    for n in nodes:
        cnt = sq_counts.get(n.sq_id, 0)
        if cnt == 0:
            gaps.append(GapItem("no_evidence", n.sq_id, "batch_internal_only", f"No active local records mapped to {n.sq_id}."))
        elif cnt == 1:
            gaps.append(GapItem("single_source", n.sq_id, "batch_internal_only", f"Only one active local source mapped to {n.sq_id}."))
    for u in active:
        if u.title_only:
            gaps.append(GapItem("metadata_incomplete", "ALL", "batch_internal_only", f"{u.unit_id} is title-only and capped at partial support."))

    return ModerationResult(
        active_units=tuple(active),
        quarantined=tuple(quarantined),
        evidence_matrix=tuple(matrix),
        record_alignment=tuple(alignment),
        conflicts=tuple(conflicts),
        conflict_audit={
            "pairs_compared": pairs_compared,
            "opposite_direction_pairs": opposite_pairs,
            "skipped_title_only_pairs": skipped_title_only,
            "conflicts_reported": len(conflicts),
        },
        research_gaps=tuple(gaps),
        screening_rows=tuple(screening),
    )
