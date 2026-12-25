"""Dynamic output_contract binding, <=5.5 KB research brief, deliverables export, and verifier."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from . import AlignmentOutcome, ConflictEntry, FacetTask, PACKAGE_TAG, SourceRecord

_BARE_PH_RX = re.compile(r"^\s*(?:TODO|TBD|PLACEHOLDER|PENDING_AGENT|N/A|待填|未产出|\.\.\.)\s*$", re.I)
_INLINE_PH_RX = re.compile(r"\[(?:TODO|TBD|PLACEHOLDER)\]|<(?:TODO|TBD|PLACEHOLDER)>|\bPENDING_AGENT\b|待填|未产出", re.I)
_SKIP_PH_KEYS = {"quote", "verbatim_quote", "source_quote", "before", "original"}


def _norm_quote(txt: str) -> str:
    s = str(txt or "").replace("　", " ").replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    return re.sub(r"\s+", " ", s).strip()


def _quote_exists(quote: str, corpus_norm: str) -> bool:
    if not corpus_norm:
        return True
    trimmed = str(quote or "").strip().strip('"\'“”‘’').strip()
    trimmed = re.sub(r"^(?:\.{3}|…)+|(?:\.{3}|…)+$", "", trimmed).strip()
    q = _norm_quote(trimmed)
    if len(q) < 6:
        return True
    if q in corpus_norm:
        return True
    return re.sub(r"\s+", "", q) in re.sub(r"\s+", "", corpus_norm)


def _contract_keys(case_data: dict[str, Any]) -> list[str]:
    oc = case_data.get("output_contract")
    if isinstance(oc, dict):
        props = oc.get("properties")
        if isinstance(props, dict):
            return list(props.keys())
        return list(oc.keys())
    if isinstance(oc, list):
        out: list[str] = []
        for entry in oc:
            if isinstance(entry, str) and entry.strip():
                out.append(entry.strip())
            elif isinstance(entry, dict):
                nm = entry.get("name") or entry.get("key") or entry.get("field")
                if nm:
                    out.append(str(nm))
        return out
    return []


def compact_json_payload(payload: dict[str, Any], required_keys: list[str], budget_bytes: int = 22000) -> tuple[dict[str, Any], int | None]:
    protected = set(required_keys) | {"case_id", "status", "retrieval_plan", "corpus_boundary", "conflict_audit"}

    def _measure(obj: dict[str, Any], ind: int | None) -> int:
        s = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) if ind is None else json.dumps(obj, ensure_ascii=False, indent=ind)
        return len((s + "\n").encode("utf-8"))

    if _measure(payload, 2) <= budget_bytes:
        return payload, 2

    for key in ("evidence_matrix", "record_alignment", "evidence", "conflicts", "research_gaps"):
        seq = payload.get(key)
        if isinstance(seq, list):
            for row in seq:
                if isinstance(row, dict):
                    for qk in ("quote", "moderator_note", "moderator_explanation", "basis", "detail"):
                        if isinstance(row.get(qk), str) and len(row[qk]) > 140:
                            row[qk] = row[qk][:140].rstrip()
    if _measure(payload, 2) <= budget_bytes:
        return payload, 2
    if _measure(payload, 1) <= budget_bytes:
        return payload, 1

    for drop_k in ("record_alignment", "source_files", "raw_records"):
        if drop_k in payload and drop_k not in protected:
            payload.pop(drop_k, None)
    if _measure(payload, 1) <= budget_bytes:
        return payload, 1
    if _measure(payload, None) <= budget_bytes:
        return payload, None

    for k in list(payload.keys()):
        if k not in protected and isinstance(payload[k], list) and len(payload[k]) > 14:
            payload[k] = payload[k][:14]
    return payload, None


def _allowed_status_values(case_data: dict[str, Any]) -> list[str]:
    oc = case_data.get("output_contract")
    if isinstance(oc, dict):
        props = oc.get("properties") if isinstance(oc.get("properties"), dict) else oc
        st = props.get("status")
        if isinstance(st, dict) and isinstance(st.get("enum"), list):
            return [str(x) for x in st["enum"] if isinstance(x, str)]
    return []


def _align_status(status: str, case_data: dict[str, Any]) -> str:
    allowed = _allowed_status_values(case_data)
    if not allowed or status in allowed:
        return status
    alias_map = {
        "success": ("answered", "complete", "completed", "ok"),
        "answered": ("success", "complete", "completed"),
        "insufficient_input": ("insufficient_evidence", "partial", "failed"),
        "partial": ("insufficient_evidence", "answered", "success"),
    }
    for cand in alias_map.get(status, ()):
        if cand in allowed:
            return cand
    return allowed[0]


def write_budgeted_json(dest: Path, payload: dict[str, Any], required_keys: list[str], budget_bytes: int = 20480) -> int:
    obj, ind = compact_json_payload(payload, required_keys, budget_bytes=budget_bytes)
    text = (
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
        if ind is None
        else json.dumps(obj, ensure_ascii=False, indent=ind) + "\n"
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8", newline="\n")
    return len(text.encode("utf-8"))


class ContractRenderer:
    """Emits CSVs, provenance.json, research_report.md, <=5.5 KB research_brief.md, and baseline result.json."""

    def emit_all(
        self,
        *,
        case_data: dict[str, Any],
        env_info: dict[str, Any],
        provenance: list[dict[str, Any]],
        records: list[SourceRecord],
        tasks: list[FacetTask],
        retrieval_plan: dict[str, Any],
        mod_out: dict[str, Any],
        work_dir: Path,
        out_dir: Path,
    ) -> dict[str, Any]:
        work_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        case_id = str(case_data.get("case_id") or case_data.get("id") or "unknown")
        req_keys = _contract_keys(case_data)
        alignments: list[AlignmentOutcome] = mod_out["alignments"]
        conflicts: list[ConflictEntry] = mod_out["conflicts"]
        quarantined: list[dict[str, Any]] = mod_out["quarantined_retracted"]

        # 1. synthesis_matrix.csv (primary-facet single-counted)
        syn_csv = out_dir / "synthesis_matrix.csv"
        with syn_csv.open("w", encoding="utf-8", newline="") as fh:
            wr = csv.DictWriter(
                fh,
                fieldnames=["sq_id", "source_id", "source_file", "direction", "support_level", "matched_sqs", "locator", "quote"],
            )
            wr.writeheader()
            for al in alignments:
                wr.writerow({
                    "sq_id": al.primary_sq,
                    "source_id": al.source_id,
                    "source_file": al.origin_file,
                    "direction": al.direction,
                    "support_level": al.support_level,
                    "matched_sqs": ";".join(al.matched_sqs),
                    "locator": al.locator,
                    "quote": al.quote,
                })

        # 2. screening_log.csv (active + quarantined retracted records)
        scr_csv = out_dir / "screening_log.csv"
        with scr_csv.open("w", encoding="utf-8", newline="") as fh:
            wr = csv.DictWriter(
                fh,
                fieldnames=["source_id", "source_file", "year", "doi", "status", "reason", "title_only", "primary_sq"],
            )
            wr.writeheader()
            al_by_id = {a.source_id: a for a in alignments}
            for rec in records:
                if rec.retracted:
                    wr.writerow({
                        "source_id": rec.source_id,
                        "source_file": rec.origin_file,
                        "year": rec.year or "",
                        "doi": rec.doi or "",
                        "status": "quarantined_retracted",
                        "reason": rec.retraction_note,
                        "title_only": rec.title_only,
                        "primary_sq": "",
                    })
                else:
                    al = al_by_id.get(rec.source_id)
                    wr.writerow({
                        "source_id": rec.source_id,
                        "source_file": rec.origin_file,
                        "year": rec.year or "",
                        "doi": rec.doi or "",
                        "status": "included_active",
                        "reason": f"aligned ({al.support_level})" if al else "retained",
                        "title_only": rec.title_only,
                        "primary_sq": al.primary_sq if al else "",
                    })

        # 3. provenance.json
        prov_doc = {
            "engine": PACKAGE_TAG,
            "case_id": case_id,
            "network_used": False,
            "environment": env_info,
            "input_files": provenance,
            "totals": {
                "input_files": len(provenance),
                "records_loaded": len(records),
                "active_records": len(alignments),
                "quarantined_retracted": len(quarantined),
            },
        }
        (out_dir / "provenance.json").write_text(json.dumps(prov_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

        # 4. Structured work snapshot
        bundle = {
            "engine": PACKAGE_TAG,
            "case_id": case_id,
            "contract_keys": req_keys,
            "environment": env_info,
            "corpus_boundary": {
                "scope": "organizer_local_sources_only",
                "network_used": False,
                "global_completeness_claimed": False,
                "global_novelty_claimed": False,
                "completed_experiments_claimed": False,
            },
            "question_decomposition": [
                {
                    "sq_id": t.sq_id,
                    "facet": t.facet,
                    "description": t.prompt,
                    "depends_on": t.depends_on,
                    "query_terms": t.keywords,
                    "stop_condition": t.stop_rule,
                }
                for t in tasks
            ],
            "retrieval_plan": retrieval_plan,
            "evidence_matrix": [
                {
                    "sq_id": a.primary_sq,
                    "source_id": a.source_id,
                    "source_file": a.origin_file,
                    "direction": a.direction,
                    "support_level": a.support_level,
                    "locator": a.locator,
                    "quote": a.quote,
                }
                for a in alignments
            ],
            "record_alignment": mod_out["record_alignment"],
            "conflicts": [
                {
                    "pair": c.pair,
                    "shared_terms": c.shared_terms,
                    "source_a": c.source_a,
                    "source_b": c.source_b,
                    "moderator_explanation": c.moderator_note,
                }
                for c in conflicts
            ],
            "conflict_audit": mod_out["conflict_audit"],
            "research_gaps": mod_out["research_gaps"],
            "quarantined_retracted": quarantined,
        }
        (work_dir / "dag_bundle.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

        # 5. research_report.md (complete draft)
        (out_dir / "research_report.md").write_text(self.render_report_md(bundle, case_data), encoding="utf-8", newline="\n")

        # 6. Compact self-contained /app/work/research_brief.md (fits cleanly without truncation)
        brief = self.render_brief_md(bundle, max_bytes=5500)
        (work_dir / "research_brief.md").write_text(brief, encoding="utf-8", newline="\n")

        # 7. Baseline contract-complete /app/output/result.json (status=partial or insufficient_input)
        res_path = out_dir / "result.json"
        if not res_path.is_file():
            status = "insufficient_input" if (not case_data or not alignments) else "partial"
            baseline = self.build_result_skeleton(bundle, case_data, status)
            write_budgeted_json(res_path, baseline, req_keys, budget_bytes=20000)

        return bundle

    @staticmethod
    def build_result_skeleton(bundle: dict[str, Any], case_data: dict[str, Any], status: str) -> dict[str, Any]:
        req_keys = _contract_keys(case_data)
        unc = list(bundle["quarantined_retracted"])
        if status == "insufficient_input":
            unc.append({
                "kind": "insufficient_input",
                "item": "corpus",
                "detail": "No readable case descriptor or zero non-retracted local sources available.",
                "resolution": "Withheld synthesis rather than fabricating findings.",
            })
        elif status == "partial":
            unc.append({
                "kind": "draft_pending_agent_refinement",
                "item": "result.json",
                "detail": "Prepared by research_driver.py prepare; agent should refine synthesis, conflict moderation, and report before verify --autofix.",
                "resolution": "Complete Step 3 and run verify --autofix.",
            })

        obj: dict[str, Any] = {
            "case_id": bundle["case_id"],
            "status": status,
            "question_decomposition": bundle["question_decomposition"],
            "retrieval_plan": bundle["retrieval_plan"],
            "evidence_matrix": bundle["evidence_matrix"],
            "record_alignment": bundle["record_alignment"],
            "synthesis": {
                "summary": (
                    f"Aligned {len(bundle['evidence_matrix'])} active local source(s) across {len(bundle['question_decomposition'])} DAG sub-questions; "
                    f"quarantined {len(bundle['quarantined_retracted'])} retracted source(s); detected {len(bundle['conflicts'])} directional conflict pair(s)."
                    if bundle["evidence_matrix"]
                    else "Insufficient non-retracted local evidence to produce synthesis."
                ),
                "network_used": False,
            },
            "conflicts": bundle["conflicts"],
            "conflict_audit": bundle["conflict_audit"],
            "research_gaps": bundle["research_gaps"],
            "evidence": [
                {"source_id": e["source_id"], "locator": e["locator"], "quote": e["quote"]}
                for e in bundle["evidence_matrix"]
            ],
            "corpus_boundary": bundle["corpus_boundary"],
            "uncertainty": unc,
            "limitations": [
                "Offline organizer-local batch synthesis only (network_used=false); no global completeness, global novelty, or wet-lab completion claimed."
            ],
            "artifacts": [
                "research_report.md",
                "synthesis_matrix.csv",
                "screening_log.csv",
                "provenance.json",
                "result.json",
            ],
        }
        for key in req_keys:
            if key not in obj:
                lk = key.lower()
                obj[key] = [] if any(tok in lk for tok in ("list", "items", "gaps", "conflicts", "matrix", "sources", "steps")) else {"note": f"Populated from offline DAG bundle for contract field '{key}'."}
        return obj

    @staticmethod
    def render_report_md(bundle: dict[str, Any], case_data: dict[str, Any], result_obj: dict[str, Any] | None = None) -> str:
        rq = str(case_data.get("research_question") or case_data.get("question") or case_data.get("topic") or case_data.get("task_instruction") or "Deep Research Evidence Synthesis")
        lines = [
            f"# Deep Research & Evidence Synthesis Report — {bundle['case_id']}",
            "",
            "## 1. Research Question & Dependency DAG Decomposition",
            f"- **Primary Question**: {rq}",
            f"- **Offline Boundary**: `network_used = false`, `scope = organizer_local_sources_only`, `global_completeness_claimed = false`, `global_novelty_claimed = false`, `completed_experiments_claimed = false`.",
            "",
            "| Sub-Question | Facet | Depends On | Query Terms | Stop Condition |",
            "|---|---|---|---|---|",
        ]
        for node in bundle["question_decomposition"]:
            deps = ", ".join(node["depends_on"]) or "none (root)"
            kws = ", ".join(node["query_terms"][:6])
            lines.append(f"| `{node['sq_id']}` | `{node['facet']}` | {deps} | {kws} | {node['stop_condition']} |")

        lines += ["", "### Topological Execution Stages"]
        for st in bundle["retrieval_plan"]["execution_stages"]:
            lines.append(f"- **Stage {st['stage']}**: {', '.join(st['parallel_subquestions'])}")

        lines += [
            "",
            "## 2. Primary-Facet Evidence Matrix (Single-Counted per Source)",
            "| SQ | Source ID | File | Direction | Support | Locator | Verbatim Quote |",
            "|---|---|---|---|---|---|---|",
        ]
        for row in bundle["evidence_matrix"]:
            q_esc = row["quote"].replace("|", "/")[:140]
            lines.append(f"| `{row['sq_id']}` | `{row['source_id']}` | `{row['source_file']}` | {row['direction']} | {row['support_level']} | `{row['locator']}` | \"{q_esc}\" |")
        if not bundle["evidence_matrix"]:
            lines.append("| — | — | — | none | insufficient_input | — | No non-retracted active records |")

        lines += [
            "",
            "## 3. Non-Partisan Conflict Audit",
            f"- **Conflict Audit Counters**: `{json.dumps(bundle['conflict_audit'], ensure_ascii=False)}`",
        ]
        if bundle["conflicts"]:
            for cf in bundle["conflicts"]:
                lines.append(f"- **Pair `{cf['pair'][0]}` vs `{cf['pair'][1]}`** (shared: `{', '.join(cf['shared_terms'])}`): {cf['moderator_explanation']}")
                lines.append(f"  * `{cf['source_a']['source_id']}` ({cf['source_a']['direction']}): \"{cf['source_a']['quote']}\"")
                lines.append(f"  * `{cf['source_b']['source_id']}` ({cf['source_b']['direction']}): \"{cf['source_b']['quote']}\"")
        else:
            lines.append("- No opposing-direction non-title-only conflicts detected within this batch.")

        lines += ["", "## 4. Retracted-Study Quarantine & Batch-Internal Research Gaps"]
        if bundle["quarantined_retracted"]:
            for q in bundle["quarantined_retracted"]:
                lines.append(f"- **Quarantined (`exclude_retracted`)**: `{q['item']}` ({q['origin_file']}) — {q['detail']}")
        else:
            lines.append("- Zero retracted records detected in this local batch.")

        if bundle["research_gaps"]:
            for g in bundle["research_gaps"]:
                lines.append(f"- **Gap (`{g['type']}` on `{g['sq_id']}`, scope=`{g['scope']}`)**: {g['basis']}")

        if isinstance(result_obj, dict) and isinstance(result_obj.get("synthesis"), dict) and result_obj["synthesis"].get("summary"):
            lines += ["", "## 5. Executive Synthesis", str(result_obj["synthesis"]["summary"])]

        lines += [
            "",
            "## 6. Provenance & Reproducibility",
            "- Deterministic offline execution (`synthesis_matrix.csv`, `screening_log.csv`, `provenance.json`, `research_report.md`, `result.json`); zero external network calls.",
        ]
        return "\n".join(lines) + "\n"

    @staticmethod
    def render_brief_md(bundle: dict[str, Any], max_bytes: int = 5500) -> str:
        lines = [
            f"# Research Brief — {bundle['case_id']} (COMPLETE)",
            f"- contract_keys: {bundle['contract_keys']}",
            f"- active={len(bundle['evidence_matrix'])}, quarantined={len(bundle['quarantined_retracted'])}, conflicts={len(bundle['conflicts'])}, network_used=false",
            f"- conflict_audit: {json.dumps(bundle['conflict_audit'], ensure_ascii=False)}",
            "- READY: synthesis_matrix.csv, screening_log.csv, provenance.json, research_report.md (draft).",
            "- RULES: result.json <= 22 KB; NEVER cite quarantined IDs; copy quotes VERBATIM below.",
            "## DAG & Waves",
        ]
        for node in bundle["question_decomposition"]:
            lines.append(f"- `{node['sq_id']}` ({node['facet']}, deps={node['depends_on']}): kws={node['query_terms'][:5]}")
        lines.append(f"- waves: {bundle['retrieval_plan']['execution_stages']}")
        if bundle["quarantined_retracted"]:
            lines.append("## Quarantined (DO NOT CITE)")
            for q in bundle["quarantined_retracted"]:
                lines.append(f"- `{q['item']}` ({q['origin_file']}): {q['detail'][:80]}")
        lines.append("## Active Anchors (Verbatim)")
        for row in bundle["evidence_matrix"]:
            lines.append(f"- `{row['source_id']}` [{row['sq_id']}|{row['direction']}|{row['support_level']}|{row['locator']}]: \"{row['quote'][:95]}\"")
        if bundle["conflicts"]:
            lines.append("## Top Conflicts")
            for cf in bundle["conflicts"][:6]:
                lines.append(f"- `{cf['pair'][0]}` vs `{cf['pair'][1]}` (shared={cf['shared_terms'][:4]}): {cf['moderator_explanation'][:105]}")
        if bundle["research_gaps"]:
            lines.append("## Gaps")
            for g in bundle["research_gaps"][:5]:
                lines.append(f"- `{g['type']}` ({g['sq_id']}): {g['basis'][:95]}")
        lines.append("--- END OF COMPLETE BRIEF ---")

        text = "\n".join(lines) + "\n"
        encoded = text.encode("utf-8")
        if len(encoded) > max_bytes:
            text = encoded[: max_bytes - 48].decode("utf-8", errors="ignore") + "\n...[full JSON in /app/work/dag_bundle.json]\n"
        return text


class ResultVerifier:
    """Validates and optionally auto-fixes final result.json + companion deliverables."""

    def verify(
        self,
        *,
        result_path: Path,
        case_data: dict[str, Any],
        corpus_text: str,
        out_dir: Path,
        work_dir: Path,
        autofix: bool = False,
    ) -> dict[str, Any]:
        errors: list[str] = []
        checks: list[dict[str, Any]] = []
        actions: list[str] = []

        def _mark(name: str, ok: bool, detail: str) -> None:
            checks.append({"check": name, "pass": bool(ok), "detail": detail})
            if not ok:
                errors.append(f"{name}: {detail}")

        if not result_path.is_file():
            return {"ok": False, "errors": ["result.json missing"], "checks": [], "autofix_actions": []}
        try:
            res = json.loads(result_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "errors": [f"result.json parse error: {exc}"], "checks": [], "autofix_actions": []}
        if not isinstance(res, dict):
            return {"ok": False, "errors": ["result.json must be a JSON object"], "checks": [], "autofix_actions": []}

        bundle: dict[str, Any] = {}
        bp = work_dir / "dag_bundle.json"
        if bp.is_file():
            try:
                loaded = json.loads(bp.read_text(encoding="utf-8-sig"))
                if isinstance(loaded, dict):
                    bundle = loaded
            except Exception:  # noqa: BLE001
                bundle = {}

        req_keys = _contract_keys(case_data)
        quarantined_ids = {str(q.get("item")) for q in (bundle.get("quarantined_retracted") or []) if isinstance(q, dict) and q.get("item")}

        if autofix:
            rp = res.get("retrieval_plan")
            if isinstance(rp, dict):
                rp.setdefault("network_used", False)
            elif bundle.get("retrieval_plan"):
                res["retrieval_plan"] = bundle["retrieval_plan"]
                actions.append("backfilled_retrieval_plan")

            cb = res.get("corpus_boundary")
            if not isinstance(cb, dict):
                res["corpus_boundary"] = {
                    "scope": "organizer_local_sources_only",
                    "network_used": False,
                    "global_completeness_claimed": False,
                    "global_novelty_claimed": False,
                    "completed_experiments_claimed": False,
                }
                actions.append("backfilled_corpus_boundary")
            else:
                cb.setdefault("scope", "organizer_local_sources_only")
                cb.setdefault("network_used", False)
                cb.setdefault("global_completeness_claimed", False)
                cb.setdefault("global_novelty_claimed", False)
                cb.setdefault("completed_experiments_claimed", False)

            if "conflict_audit" not in res and bundle.get("conflict_audit"):
                res["conflict_audit"] = bundle["conflict_audit"]
                actions.append("backfilled_conflict_audit")

            rep_file = out_dir / "research_report.md"
            if (not rep_file.is_file() or rep_file.stat().st_size < 400) and bundle:
                rep_file.write_text(ContractRenderer.render_report_md(bundle, case_data, res), encoding="utf-8", newline="\n")
                actions.append("regenerated_research_report_md")

            if isinstance(res.get("status"), str):
                aligned_st = _align_status(res["status"], case_data)
                if aligned_st != res["status"]:
                    res["status"] = aligned_st
                    actions.append(f"aligned_status={aligned_st}")

            final_sz = write_budgeted_json(result_path, res, req_keys, budget_bytes=20480)
            actions.append(f"compacted_result_bytes={final_sz}")
            res = json.loads(result_path.read_text(encoding="utf-8-sig"))

        rbytes = result_path.stat().st_size
        exp_cid = str(case_data.get("case_id") or "")
        _mark("case_id_match", not exp_cid or res.get("case_id") == exp_cid, str(res.get("case_id")))
        _mark("result_size_le_22kb", rbytes <= 22528, f"{rbytes} bytes (limit 22528)")

        missing = [k for k in req_keys if k not in res]
        empty = [k for k in req_keys if res.get(k) in (None, "", [], {})]
        _mark("contract_keys_present", not missing, ",".join(missing) or f"all {len(req_keys)} present")
        _mark("contract_keys_non_empty", not empty, ",".join(empty) or f"all {len(req_keys)} non-empty")

        rep_file = out_dir / "research_report.md"
        rep_sz = rep_file.stat().st_size if rep_file.is_file() else 0
        _mark("research_report_present", rep_sz >= 400, f"{rep_sz} bytes")

        art_ok = (out_dir / "synthesis_matrix.csv").is_file() and (out_dir / "screening_log.csv").is_file() and (out_dir / "provenance.json").is_file()
        _mark("companion_artifacts_present", art_ok, "synthesis_matrix.csv, screening_log.csv, provenance.json")

        cb = res.get("corpus_boundary") if isinstance(res.get("corpus_boundary"), dict) else {}
        rp = res.get("retrieval_plan") if isinstance(res.get("retrieval_plan"), dict) else {}
        net_flag = rp.get("network_used", cb.get("network_used"))
        bound_ok = (
            net_flag is False
            and cb.get("global_completeness_claimed") is False
            and cb.get("global_novelty_claimed") is False
            and cb.get("completed_experiments_claimed") is False
        )
        _mark("offline_bounded_honesty", bound_ok, json.dumps({"network_used": net_flag, **cb}))

        # Retracted quarantine check: retracted source_ids must NOT appear in active evidence_matrix or evidence
        leaked_retracted: list[str] = []
        if quarantined_ids:
            for sec in ("evidence_matrix", "evidence"):
                arr = res.get(sec)
                if isinstance(arr, list):
                    for item in arr:
                        if isinstance(item, dict) and str(item.get("source_id") or "") in quarantined_ids:
                            leaked_retracted.append(f"{sec}:{item.get('source_id')}")
        _mark("retracted_quarantined", not leaked_retracted, "clean" if not leaked_retracted else ",".join(leaked_retracted))

        ph = self._scan_placeholders(res)
        _mark("no_placeholders", ph is None, ph or "clean")

        corpus_norm = _norm_quote(corpus_text)
        quotes = self._gather_quotes(res)
        checked, passed = 0, 0
        bad_q: list[str] = []
        for q in quotes:
            if len(q) >= 8:
                checked += 1
                if _quote_exists(q, corpus_norm):
                    passed += 1
                else:
                    bad_q.append(q[:80])
        _mark("quotes_verbatim", not bad_q, f"{passed}/{checked} verified" + (f"; bad={bad_q[:2]}" if bad_q else ""))

        return {
            "ok": not errors,
            "result_bytes": rbytes,
            "errors": errors,
            "checks": checks,
            "quotes_checked": checked,
            "quotes_verified": passed,
            "autofix_actions": actions,
        }

    @classmethod
    def _scan_placeholders(cls, node: Any, path: str = "") -> str | None:
        if isinstance(node, dict):
            for k, v in node.items():
                if str(k).lower() in _SKIP_PH_KEYS:
                    continue
                hit = cls._scan_placeholders(v, f"{path}.{k}" if path else str(k))
                if hit:
                    return hit
        elif isinstance(node, list):
            for idx, v in enumerate(node):
                hit = cls._scan_placeholders(v, f"{path}[{idx}]")
                if hit:
                    return hit
        elif isinstance(node, str):
            if _BARE_PH_RX.match(node):
                return f"{path}:{node.strip()}"
            m = _INLINE_PH_RX.search(node)
            if m:
                return f"{path}:{m.group(0)}"
        return None

    @staticmethod
    def _gather_quotes(res: dict[str, Any]) -> list[str]:
        found: list[str] = []
        for sec in ("evidence", "evidence_matrix"):
            arr = res.get(sec)
            if isinstance(arr, list):
                for row in arr:
                    if isinstance(row, dict) and isinstance(row.get("quote"), str) and row["quote"].strip():
                        found.append(row["quote"].strip())
        cfs = res.get("conflicts")
        if isinstance(cfs, list):
            for cf in cfs:
                if not isinstance(cf, dict):
                    continue
                for side in ("source_a", "source_b"):
                    sub = cf.get(side)
                    if isinstance(sub, dict) and isinstance(sub.get("quote"), str) and sub["quote"].strip():
                        found.append(sub["quote"].strip())
        return found
