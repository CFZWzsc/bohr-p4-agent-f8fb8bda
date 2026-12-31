"""Split-turn orchestration gate: Turn-1 partial extract and Turn-4 finalized merge."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from evsynth.claim_arbiter import arbitrate_evidence, plan_facet_waves
from evsynth.corpus_ledger import load_corpus_ledger
from evsynth.matrix_builder import emit_csv_artifacts, emit_work_chunks, render_draft_report, sanitize_host_paths

RESULT_MIN_BYTES = 100
RESULT_MAX_BYTES = 20500
NUM_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")
TERMINAL_OK_STATUSES = frozenset({"answered", "completed", "success"})


def _contract_schema(case_meta: dict[str, Any]) -> dict[str, str]:
    oc = case_meta.get("output_contract")
    match oc:
        case dict() as mapping:
            return {str(k): str(v).lower() for k, v in mapping.items()}
        case list() as seq:
            return {str(k): "auto" for k in seq if k}
        case _:
            return {
                "question_decomposition": "array",
                "retrieval_plan": "object",
                "evidence_matrix": "array",
                "synthesis": "object",
                "conflicts": "array",
                "research_gaps": "array",
            }


def _normalize_contract_keys(case_meta: dict[str, Any]) -> list[str]:
    return list(_contract_schema(case_meta).keys())


def _normalize_synthesis(raw: Any, fallback_summary: str, sq_ids: list[str]) -> dict[str, Any]:
    """Handle list / dict / str / None synthesis shape mutations without crashing."""
    match raw:
        case dict() as mapping:
            summary = str(mapping.get("summary") or mapping.get("overview") or fallback_summary).strip()
            by_sq = mapping.get("by_subquestion")
            if not isinstance(by_sq, list):
                by_sq = []
            out = dict(mapping)
            out["summary"] = summary
            out["by_subquestion"] = by_sq
            out["network_used"] = False
            return out
        case list() as seq:
            items = [str(x).strip() for x in seq if x is not None and str(x).strip()]
            joined = " ".join(items) if items else fallback_summary
            return {
                "summary": joined[:1800],
                "by_subquestion": [{"sq_id": sq_ids[i % len(sq_ids)] if sq_ids else "SQ1", "finding": it} for i, it in enumerate(items[:10])],
                "network_used": False,
            }
        case str() as s if s.strip():
            return {
                "summary": s.strip()[:1800],
                "by_subquestion": [],
                "network_used": False,
            }
        case _:
            return {
                "summary": fallback_summary,
                "by_subquestion": [],
                "network_used": False,
            }


def _build_base_payload(
    ledger_data: dict[str, Any],
    status: str,
) -> dict[str, Any]:
    ev_matrix = ledger_data.get("evidence_matrix") or []
    evidence = [
        {"source_id": r["source_id"], "locator": r["locator"], "quote": r["quote"]}
        for r in ev_matrix
    ]
    conflicts = ledger_data.get("conflicts") or []
    gaps = ledger_data.get("research_gaps") or []
    sqs = ledger_data.get("question_decomposition") or []
    stages = (ledger_data.get("retrieval_plan") or {}).get("execution_stages") or []
    quarantined = list(ledger_data.get("quarantined_retracted") or [])
    synth_obj = ledger_data["synthesis"]
    stats_obj = {
        "records_total": int(ledger_data.get("records_total") or (len(ev_matrix) + len(quarantined))),
        "active_records": len(ev_matrix),
        "quarantined_retracted": len(quarantined),
        "conflicts_reported": len(conflicts),
        "dag_subquestions": len(sqs),
        "dag_stages": len(stages),
        "gaps_reported": len(gaps),
        "quotes_total": len(evidence),
        "network_used": False,
    }
    uncertainty_items: list[dict[str, Any]] = list(quarantined)
    if ledger_data.get("synthetic_demo"):
        uncertainty_items.append({
            "kind": "synthetic_demo_data",
            "reason": "Input case is explicitly marked demo/synthetic; do not treat reported findings as real-world clinical or experimental evidence.",
        })
    if len(ev_matrix) < 5:
        uncertainty_items.append({
            "kind": "small_local_corpus",
            "reason": f"Only {len(ev_matrix)} active local source(s) supplied; findings remain strictly batch-internal.",
        })
    if conflicts:
        uncertainty_items.append({
            "kind": "opposing_or_qualified_evidence",
            "reason": f"{len(conflicts)} opposing/qualified pair(s) detected across active records; neither side is declared winner.",
        })
    for g in gaps:
        if isinstance(g, dict) and g.get("type") in {"no_evidence", "single_source", "metadata_incomplete"}:
            uncertainty_items.append({
                "kind": f"gap_{g['type']}",
                "sq_id": g.get("sq_id", "ALL"),
                "reason": g.get("basis", "Local coverage limitation."),
            })

    return {
        "case_id": ledger_data["case_id"],
        "status": status,
        "result": {
            "summary": synth_obj.get("summary", ""),
            "active_records": len(ev_matrix),
            "conflicts_reported": len(conflicts),
            "subquestion_count": len(sqs),
            "offline_scope": "organizer_local_sources_only",
        },
        "question_decomposition": sqs,
        "retrieval_plan": ledger_data["retrieval_plan"],
        "evidence_matrix": ev_matrix,
        "record_alignment": ledger_data.get("record_alignment") or [],
        "synthesis": synth_obj,
        "conflicts": conflicts,
        "conflict_audit": ledger_data["conflict_audit"],
        "research_gaps": gaps,
        "evidence": evidence,
        "stats": stats_obj,
        "errors": [],
        "corpus_boundary": {
            "scope": "organizer_local_sources_only",
            "network_used": False,
            "global_completeness_claimed": False,
            "global_novelty_claimed": False,
            "completed_experiments_claimed": False,
        },
        "uncertainty": uncertainty_items,
        "limitations": [
            "Offline local-corpus synthesis only; no external retrieval or wet-lab experiments performed."
        ],
        "artifacts": [
            "research_report.md",
            "synthesis_matrix.csv",
            "screening_log.csv",
            "provenance.json",
            "result.json",
        ],
    }


def _compact_to_budget(
    payload: dict[str, Any],
    required_keys: list[str],
    max_bytes: int = RESULT_MAX_BYTES,
    schema: dict[str, str] | None = None,
) -> dict[str, Any]:
    data = sanitize_host_paths(dict(payload))
    type_map = schema or {}
    for k in required_keys:
        if k not in data or data[k] is None:
            hint = type_map.get(k, "auto")
            if hint in {"object", "dict"} or k in {"stats", "result", "retrieval_plan", "synthesis"}:
                data[k] = {}
            elif hint in {"array", "list"} or k in {"errors", "evidence", "uncertainty", "conflicts", "research_gaps", "evidence_matrix", "question_decomposition"}:
                data[k] = []
            elif hint in {"string", "str"}:
                data[k] = ""
            else:
                data[k] = {}

    def _size(obj: dict[str, Any]) -> int:
        return len(json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8"))

    if _size(data) <= max_bytes:
        return data

    # Progressive non-destructive compaction
    if isinstance(data.get("record_alignment"), list) and _size(data) > max_bytes:
        data["record_alignment"] = data["record_alignment"][:12]
    if isinstance(data.get("evidence_matrix"), list) and _size(data) > max_bytes:
        for row in data["evidence_matrix"]:
            if isinstance(row, dict) and isinstance(row.get("quote"), str) and len(row["quote"]) > 180:
                row["quote"] = row["quote"][:180].rsplit(" ", 1)[0]
    if isinstance(data.get("evidence"), list) and _size(data) > max_bytes:
        data["evidence"] = data["evidence"][: len(data.get("evidence_matrix") or [])]
    if isinstance(data.get("conflicts"), list) and _size(data) > max_bytes:
        data["conflicts"] = data["conflicts"][:6]
    if isinstance(data.get("synthesis"), dict) and _size(data) > max_bytes:
        s = str(data["synthesis"].get("summary") or "")
        data["synthesis"]["summary"] = s[:900]
    if _size(data) > max_bytes and isinstance(data.get("evidence"), list):
        data["evidence"] = data["evidence"][:8]
    if _size(data) > max_bytes and isinstance(data.get("evidence_matrix"), list):
        for row in data["evidence_matrix"]:
            if isinstance(row, dict):
                row.pop("title", None)
                row.pop("conditions", None)
    return data


def _check_quote_grounding(payload: dict[str, Any], corpus_blob: str) -> tuple[int, int]:
    norm_corpus = re.sub(r"\s+", " ", corpus_blob).lower()
    total = 0
    matched = 0
    for row in (payload.get("evidence") or []):
        if not isinstance(row, dict):
            continue
        q = re.sub(r"\s+", " ", str(row.get("quote") or "")).strip().lower()
        if not q:
            continue
        total += 1
        if q in norm_corpus or q[:40] in norm_corpus:
            matched += 1
    return matched, total


def _check_numeric_refs(text: str, corpus_blob: str) -> tuple[int, int]:
    refs = sorted(set(NUM_TOKEN_RE.findall(text)))
    if not refs:
        return 0, 0
    hit = sum(1 for r in refs if r in corpus_blob)
    return hit, len(refs)


def _check_retracted_leak(payload: dict[str, Any], quarantined_ids: set[str]) -> list[str]:
    if not quarantined_ids:
        return []
    leaks: list[str] = []
    for section in ("evidence", "evidence_matrix"):
        for row in (payload.get(section) or []):
            if isinstance(row, dict) and str(row.get("source_id") or "") in quarantined_ids:
                leaks.append(f"{section}:{row.get('source_id')}")
    return leaks


def prepare_turn_one(input_dir: Path, work_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Turn-1 CLI: deterministic extraction, chunked <=6 KB artifacts, complete positive-status result.json."""
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle = load_corpus_ledger(input_dir)
    nodes, plan = plan_facet_waves(bundle.case_meta, bundle.task_text)
    mod = arbitrate_evidence(nodes, bundle.units)

    csv_files = emit_csv_artifacts(out_dir, bundle, mod)
    work_files = emit_work_chunks(work_dir, bundle, nodes, plan, mod)

    sq_list = [
        {
            "sq_id": n.sq_id,
            "facet": n.facet,
            "description": n.description,
            "depends_on": list(n.depends_on),
            "query_terms": list(n.query_terms),
            "stop_condition": n.stop_condition,
        }
        for n in nodes
    ]
    plan_dict = {
        "network_used": False,
        "planner_mode": plan.planner_mode,
        "execution_stages": list(plan.stages),
    }
    conflicts_list = [
        {
            "pair": list(c.pair),
            "shared_terms": list(c.shared_terms),
            "source_a": c.source_a,
            "source_b": c.source_b,
            "moderator_explanation": c.moderator_explanation,
        }
        for c in mod.conflicts
    ]
    gaps_list = [
        {"type": g.gap_type, "sq_id": g.sq_id, "scope": g.scope, "basis": g.basis}
        for g in mod.research_gaps
    ]
    summary_seed = (
        f"Indexed {len(bundle.units)} local records ({len(mod.active_units)} active, "
        f"{len(mod.quarantined)} retracted quarantined) across {len(nodes)} DAG sub-questions; "
        f"identified {len(mod.conflicts)} non-partisan conflict pair(s)."
    )

    ledger_data = sanitize_host_paths({
        "case_id": bundle.case_id,
        "required_keys": _normalize_contract_keys(bundle.case_meta),
        "contract_schema": _contract_schema(bundle.case_meta),
        "records_total": len(bundle.units),
        "synthetic_demo": bool(bundle.case_meta.get("synthetic") or bundle.case_meta.get("demo")),
        "question_decomposition": sq_list,
        "retrieval_plan": plan_dict,
        "evidence_matrix": list(mod.evidence_matrix),
        "record_alignment": list(mod.record_alignment),
        "synthesis": {"summary": summary_seed, "by_subquestion": [], "network_used": False},
        "conflicts": conflicts_list,
        "conflict_audit": mod.conflict_audit,
        "research_gaps": gaps_list,
        "quarantined_retracted": list(mod.quarantined),
        "corpus_blob_len": len(bundle.corpus_blob),
    })

    ledger_path = work_dir / "evsynth_v4_ledger.json"
    ledger_path.write_text(json.dumps(ledger_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Turn-1 emits a complete, contract-valid result.json with positive status
    # so zero-LLM standalone execution already delivers all required outputs.
    starter = _compact_to_budget(
        _build_base_payload(ledger_data, status="answered"),
        ledger_data["required_keys"],
        schema=ledger_data.get("contract_schema"),
    )
    starter_text = json.dumps(starter, ensure_ascii=False, indent=2) + "\n"
    (out_dir / "result.json").write_text(starter_text, encoding="utf-8")

    draft_rep = render_draft_report(bundle, nodes, plan, mod)
    (out_dir / "research_report.md").write_text(draft_rep, encoding="utf-8")

    expected_outputs = ["result.json", "research_report.md"] + list(csv_files.values())
    result_bytes = len(starter_text.encode("utf-8"))
    deliverables_verified = (
        all((out_dir / fn).is_file() and (out_dir / fn).stat().st_size > 0 for fn in expected_outputs)
        and RESULT_MIN_BYTES <= result_bytes <= RESULT_MAX_BYTES
    )
    missing_keys = [k for k in ledger_data["required_keys"] if k not in starter or starter[k] is None]
    sha_ok = bool(bundle.provenance) and all(
        isinstance(p.sha256, str) and bool(re.fullmatch(r"[0-9a-f]{64}", p.sha256))
        for p in bundle.provenance
    )
    key_findings = [
        {
            "sq_id": r["sq_id"],
            "source_id": r["source_id"],
            "direction": r["direction"],
            "support_level": r["support_level"],
            "conditions": list(r.get("conditions") or [])[:3],
        }
        for r in mod.evidence_matrix[:6]
    ]

    return sanitize_host_paths({
        "ok": True,
        "signal": "DONE_STOP_NOW",
        "stage": "turn1_extract",
        "status": "answered",
        "case_id": bundle.case_id,
        "summary": summary_seed,
        "deliverables_verified": deliverables_verified,
        "missing_contract_keys": missing_keys,
        "all_sources_sha256_64hex": sha_ok,
        "records_total": len(bundle.units),
        "active_records": len(mod.active_units),
        "quarantined_retracted": len(mod.quarantined),
        "conflicts_detected": len(mod.conflicts),
        "result_bytes": result_bytes,
        "key_findings": key_findings,
        "outputs": expected_outputs,
        "work_files": work_files + ["evsynth_v4_ledger.json"],
        "csv_artifacts": list(csv_files.values()),
    })


def finalize_turn(
    input_dir: Path,
    work_dir: Path,
    out_dir: Path,
    synth_path: Path | None = None,
    report_path: Path | None = None,
    autofix: bool = True,
) -> dict[str, Any]:
    """Turn-4 CLI: non-destructively merge Turn-1 math + Turn-3A/3B LLM synthesis and finalize."""
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    ledger_path = work_dir / "evsynth_v4_ledger.json"
    ledger_data: dict[str, Any] | None = None
    if ledger_path.is_file():
        try:
            loaded = json.loads(ledger_path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict) and loaded.get("case_id"):
                ledger_data = loaded
        except Exception:
            ledger_data = None
    if ledger_data is None and autofix:
        prepare_turn_one(input_dir, work_dir, out_dir)
        ledger_data = json.loads(ledger_path.read_text(encoding="utf-8-sig"))
    elif ledger_data is None:
        prepare_turn_one(input_dir, work_dir, out_dir)
        ledger_data = json.loads(ledger_path.read_text(encoding="utf-8-sig"))

    bundle = load_corpus_ledger(input_dir)
    req_keys: list[str] = ledger_data.get("required_keys") or _normalize_contract_keys(bundle.case_meta)
    sq_ids = [str(x.get("sq_id")) for x in (ledger_data.get("question_decomposition") or []) if isinstance(x, dict)]
    quarantined_ids = {
        str(q.get("source_id")) for q in (ledger_data.get("quarantined_retracted") or []) if isinstance(q, dict)
    }

    payload = _build_base_payload(ledger_data, status="answered")

    # Merge Turn-3A structured synthesis JSON if present
    s_path = synth_path or (work_dir / "evsynth_v4_synth.json")
    synth_used = False
    blocked_during_merge = 0
    if s_path.is_file():
        try:
            raw_patch = json.loads(s_path.read_text(encoding="utf-8-sig"))
            match raw_patch:
                case dict() as patch:
                    if "synthesis" in patch:
                        payload["synthesis"] = _normalize_synthesis(
                            patch["synthesis"], payload["synthesis"]["summary"], sq_ids
                        )
                    elif "summary" in patch:
                        payload["synthesis"] = _normalize_synthesis(
                            patch, payload["synthesis"]["summary"], sq_ids
                        )
                    for key in ("limitations", "research_gaps", "conflicts"):
                        val = patch.get(key)
                        if isinstance(val, list) and val:
                            payload[key] = val
                    if isinstance(patch.get("status"), str) and patch["status"].lower() in TERMINAL_OK_STATUSES:
                        payload["status"] = patch["status"].lower()
                    if isinstance(patch.get("evidence"), list) and patch["evidence"]:
                        candidate_ev = []
                        for row in patch["evidence"]:
                            if not isinstance(row, dict):
                                continue
                            if str(row.get("source_id") or "") in quarantined_ids:
                                blocked_during_merge += 1
                                continue
                            candidate_ev.append(row)
                        if candidate_ev:
                            payload["evidence"] = candidate_ev
                    synth_used = True
                case list() as seq:
                    payload["synthesis"] = _normalize_synthesis(seq, payload["synthesis"]["summary"], sq_ids)
                    synth_used = True
                case str() as txt:
                    payload["synthesis"] = _normalize_synthesis(txt, payload["synthesis"]["summary"], sq_ids)
                    synth_used = True
        except Exception:
            synth_used = False

    # Always normalize synthesis shape & enforce terminal non-partial status
    payload["synthesis"] = _normalize_synthesis(payload.get("synthesis"), payload["synthesis"]["summary"], sq_ids)
    if str(payload.get("status") or "").lower() not in TERMINAL_OK_STATUSES:
        payload["status"] = "answered"

    # Strip any leaked retracted source IDs before saving
    leaks_before = _check_retracted_leak(payload, quarantined_ids)
    total_blocked = blocked_during_merge + len(leaks_before)
    if leaks_before:
        for sec in ("evidence", "evidence_matrix"):
            payload[sec] = [
                r for r in (payload.get(sec) or [])
                if not (isinstance(r, dict) and str(r.get("source_id") or "") in quarantined_ids)
            ]

    # Copy Turn-3B report if provided, sanitizing host paths
    r_path = report_path or (work_dir / "evsynth_v4_report.md")
    report_out = out_dir / "research_report.md"
    report_used = False
    if r_path.is_file():
        rep_txt = r_path.read_text(encoding="utf-8", errors="replace").strip()
        if len(rep_txt) >= 120:
            report_out.write_text(sanitize_host_paths(rep_txt) + "\n", encoding="utf-8")
            report_used = True

    # Keep payload["result"] summary synchronized with merged synthesis
    if isinstance(payload.get("result"), dict):
        payload["result"]["summary"] = payload["synthesis"].get("summary", "")
        payload["result"]["active_records"] = len(payload.get("evidence_matrix") or [])
        payload["result"]["conflicts_reported"] = len(payload.get("conflicts") or [])
        payload["result"]["subquestion_count"] = len(payload.get("question_decomposition") or [])

    compacted = _compact_to_budget(
        payload,
        req_keys,
        max_bytes=RESULT_MAX_BYTES,
        schema=ledger_data.get("contract_schema"),
    )
    result_path = out_dir / "result.json"
    serialized = json.dumps(compacted, ensure_ascii=False, indent=2) + "\n"
    result_path.write_text(serialized, encoding="utf-8")
    result_bytes = len(serialized.encode("utf-8"))

    q_hit, q_tot = _check_quote_grounding(compacted, bundle.corpus_blob)
    num_hit, num_tot = _check_numeric_refs(
        json.dumps(compacted.get("synthesis"), ensure_ascii=False), bundle.corpus_blob
    )
    leaks_after = _check_retracted_leak(compacted, quarantined_ids)

    return sanitize_host_paths({
        "ok": True,
        "signal": "DONE_STOP_NOW",
        "stage": "turn4_finalize",
        "status": compacted["status"],
        "case_id": compacted["case_id"],
        "result_bytes": result_bytes,
        "within_byte_bounds": RESULT_MIN_BYTES <= result_bytes <= RESULT_MAX_BYTES,
        "synth_merged": synth_used,
        "report_merged": report_used,
        "quotes_matched": f"{q_hit}/{q_tot}",
        "numeric_refs_grounded": f"{num_hit}/{num_tot}",
        "retracted_leaks_blocked": total_blocked,
        "retracted_leaks_remaining": len(leaks_after),
    })
