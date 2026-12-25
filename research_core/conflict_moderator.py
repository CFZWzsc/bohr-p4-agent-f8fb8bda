"""Retracted-study quarantine, primary-facet single-counting, and non-partisan conflict moderation."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from . import AlignmentOutcome, ConflictEntry, FacetTask, SourceRecord

_POS_RX = re.compile(
    r"\b(?:significantly\s+(?:improved|increased|enhanced|reduced\s+error|outperformed|elevated)|"
    r"superior\s+to|higher\s+(?:selectivity|efficiency|yield|stability)|improved\s+by|outperformed)\b|显著提高|显著改善|优于",
    re.I,
)
_NEG_RX = re.compile(
    r"\b(?:no\s+significant\s+(?:difference|benefit|improvement)|no\s+benefit|did\s+not\s+(?:significantly\s+)?(?:improve|enhance|differ)|"
    r"null\s+effect|comparable\s+to\s+(?:bare|control|baseline)|failed\s+to\s+improve|degraded|inferior)\b|无显著差异|未见改善|未优于",
    re.I,
)
_MOD_COND_RX = re.compile(
    r"(\b\d+(?:\.\d+)?\s*(?:°C|K|MPa|bar|kPa|mA/cm2|mW/cm2|mS/cm|min|h|hours|days|weeks|months|cycles|wt%|mol%|mg/L|mmol/L|nm|µm|%)\b|"
    r"\bn\s*=\s*\d+\b|\bp\s*[<=>]\s*0?\.\d+\b|\b95%\s*CI\b|\blow\s+pressure\b|\bhigh\s+pressure\b|\broom\s+temperature\b|\bvisible\s+light\b|\bUV\b|\bplacebo\b|\bRCT\b|\bcohort\b)",
    re.I,
)
_TOKEN_RX = re.compile(r"[a-z][a-z0-9\-]{3,}|[\u4e00-\u9fff]{2,4}", re.I)
_COMMON_WORDS = {"study", "paper", "results", "method", "methods", "using", "showed", "compared", "baseline", "control", "experiment", "significant", "difference"}


def _snip(text: str, pat: re.Pattern[str] | None = None, limit: int = 180) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return ""
    if pat is not None and len(clean) > limit:
        m = pat.search(clean)
        if m:
            lo = max(0, m.start() - 45)
            if lo > 0:
                sp = clean.find(" ", lo)
                if sp != -1 and sp < m.start():
                    lo = sp + 1
            hi = min(len(clean), lo + limit)
            if hi < len(clean):
                sp_end = clean.rfind(" ", lo, hi)
                if sp_end > m.end():
                    hi = sp_end
            return clean[lo:hi].strip()
    if len(clean) <= limit:
        return clean
    sp_end = clean.rfind(" ", 0, limit)
    return (clean[:sp_end] if sp_end > limit // 2 else clean[:limit]).strip()


class EvidenceModerator:
    """Aligns corpus records to DAG facets, quarantines retractions, and pairs directional conflicts."""

    def analyze(self, tasks: list[FacetTask], records: list[SourceRecord]) -> dict[str, Any]:
        quarantined: list[dict[str, Any]] = []
        active_records: list[SourceRecord] = []
        for rec in records:
            if rec.retracted:
                quarantined.append({
                    "kind": "exclude_retracted",
                    "item": rec.source_id,
                    "origin_file": rec.origin_file,
                    "detail": rec.retraction_note,
                    "resolution": "Quarantined from active evidence_matrix and synthesis; never cited as supporting evidence.",
                })
            else:
                active_records.append(rec)

        alignments: list[AlignmentOutcome] = []
        record_alignment_map: list[dict[str, Any]] = []
        sq_primary_counts: Counter[str] = Counter()
        sq_all_hits: Counter[str] = Counter()
        rec_by_id: dict[str, SourceRecord] = {r.source_id: r for r in active_records}

        for rec in active_records:
            ti_low = rec.title.lower()
            body_low = (rec.abstract + "\n" + rec.full_text).lower()
            scores: dict[str, int] = {}
            for task in tasks:
                sc = 0
                for kw in task.keywords:
                    if kw in body_low:
                        sc += 2
                    elif kw in ti_low:
                        sc += 1
                scores[task.sq_id] = sc

            matched = [t.sq_id for t in tasks if scores[t.sq_id] > 0]
            if not matched and tasks:
                primary_sq = tasks[0].sq_id
                matched = [primary_sq]
            else:
                primary_sq = max(matched, key=lambda sid: (scores[sid], -int(re.sub(r"\D", "", sid) or "0")))

            for m_sq in matched:
                sq_all_hits[m_sq] += 1
            sq_primary_counts[primary_sq] += 1

            has_pos = bool(_POS_RX.search(rec.verbatim_pool))
            has_neg = bool(_NEG_RX.search(rec.verbatim_pool))
            if has_pos and has_neg:
                direction = "mixed"
            elif has_pos:
                direction = "favours"
            elif has_neg:
                direction = "no_difference"
            else:
                direction = "neutral_or_unclear"

            # Title-only records are strictly capped at partial support
            if rec.title_only:
                support = "partial"
                locator = f"{rec.origin_file}#title"
                quote = _snip(rec.title, limit=180)
            else:
                support = "supported" if scores.get(primary_sq, 0) >= 2 else "partial"
                locator = f"{rec.origin_file}#abstract" if rec.abstract else f"{rec.origin_file}#body"
                pat = _POS_RX if has_pos else (_NEG_RX if has_neg else None)
                quote = _snip(rec.verbatim_pool, pat=pat, limit=180)

            outcome = AlignmentOutcome(
                source_id=rec.source_id,
                origin_file=rec.origin_file,
                primary_sq=primary_sq,
                matched_sqs=matched,
                direction=direction,
                support_level=support,
                locator=locator,
                quote=quote,
                score_by_sq=scores,
            )
            alignments.append(outcome)
            record_alignment_map.append({
                "source_id": rec.source_id,
                "source_file": rec.origin_file,
                "primary_sq": primary_sq,
                "matched_sqs": matched,
                "title_only": rec.title_only,
                "direction": direction,
                "support_level": support,
                "locator": locator,
                "quote": quote,
            })

        # Pairwise non-partisan conflict audit (skipping retracted and title-only records)
        conflicts: list[ConflictEntry] = []
        pairs_compared = 0
        opposite_pairs = 0
        skipped_title_only = 0
        for i in range(len(alignments)):
            for j in range(i + 1, len(alignments)):
                a, b = alignments[i], alignments[j]
                ra, rb = rec_by_id[a.source_id], rec_by_id[b.source_id]
                if ra.title_only or rb.title_only:
                    skipped_title_only += 1
                    continue
                pairs_compared += 1
                is_opp = (
                    (a.direction == "favours" and b.direction in {"no_difference", "mixed"})
                    or (b.direction == "favours" and a.direction in {"no_difference", "mixed"})
                )
                if not is_opp:
                    continue
                opposite_pairs += 1
                ta = {w.lower() for w in _TOKEN_RX.findall(ra.title + " " + ra.abstract) if w.lower() not in _COMMON_WORDS}
                tb = {w.lower() for w in _TOKEN_RX.findall(rb.title + " " + rb.abstract) if w.lower() not in _COMMON_WORDS}
                shared = sorted(ta & tb)[:6]
                if not shared:
                    continue
                cond_a = _MOD_COND_RX.findall(ra.verbatim_pool)[:4]
                cond_b = _MOD_COND_RX.findall(rb.verbatim_pool)[:4]
                mod_note = (
                    f"Non-partisan conflict between {a.source_id} ({a.direction}; conditions={cond_a or ['unspecified']}) "
                    f"and {b.source_id} ({b.direction}; conditions={cond_b or ['unspecified']}) over shared terms {shared}; "
                    "retained side-by-side without selecting a winner."
                )
                conflicts.append(
                    ConflictEntry(
                        pair=[a.source_id, b.source_id],
                        shared_terms=shared,
                        source_a={"source_id": a.source_id, "direction": a.direction, "locator": a.locator, "quote": a.quote},
                        source_b={"source_id": b.source_id, "direction": b.direction, "locator": b.locator, "quote": b.quote},
                        moderator_note=mod_note,
                    )
                )

        conflicts.sort(key=lambda c: (-len(c.shared_terms), c.pair[0], c.pair[1]))
        conflicts = conflicts[:6]

        # Batch-internal research gap classification
        gaps: list[dict[str, Any]] = []
        for task in tasks:
            n_hits = sq_all_hits.get(task.sq_id, 0)
            if n_hits == 0:
                gaps.append({"type": "no_evidence", "sq_id": task.sq_id, "scope": "batch_internal_only", "basis": f"Zero non-retracted local records matched {task.facet}."})
            elif n_hits == 1:
                gaps.append({"type": "single_source", "sq_id": task.sq_id, "scope": "batch_internal_only", "basis": f"Only 1 non-retracted local record covered {task.facet}; replication absent in batch."})
        incomplete_meta = [r.source_id for r in active_records if r.year is None or r.title_only]
        if incomplete_meta:
            gaps.append({"type": "metadata_incomplete", "sq_id": "ALL", "scope": "batch_internal_only", "basis": f"Records with missing year or title-only metadata: {incomplete_meta[:8]}."})

        conflict_audit = {
            "pairs_compared": pairs_compared,
            "opposite_direction_pairs": opposite_pairs,
            "skipped_title_only_pairs": skipped_title_only,
            "conflicts_reported": len(conflicts),
        }
        return {
            "active_count": len(active_records),
            "quarantined_retracted": quarantined,
            "alignments": alignments,
            "record_alignment": record_alignment_map,
            "conflicts": conflicts,
            "conflict_audit": conflict_audit,
            "research_gaps": gaps,
        }
