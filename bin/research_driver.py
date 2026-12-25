#!/usr/bin/env python3
"""CLI driver for the ppg_champ deep-research DAG orchestration package (agent-f8fb8bda).

Subcommands:
  prepare   --input <dir> --work <dir> --out <dir>
  merge     --judgement <json> --input <dir> --work <dir> --out <dir>
  verify    --result <json> --input <dir> [--out <dir>] [--work <dir>] [--autofix]
  --selftest
  Direct 3-state mode: --input <dir> --work <dir> --out <dir>
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

PKG_ROOT = Path(__file__).resolve().parent.parent
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

from research_core.conflict_moderator import EvidenceModerator  # noqa: E402
from research_core.contract_guard import ContractRenderer, ResultVerifier, write_budgeted_json, _contract_keys  # noqa: E402
from research_core.corpus_loader import CorpusLoader  # noqa: E402
from research_core.dag_scheduler import FacetDagPlanner  # noqa: E402


def cmd_prepare(input_dir: Path, work_dir: Path, out_dir: Path) -> dict[str, Any]:
    loader = CorpusLoader(input_dir, PKG_ROOT)
    env_info = loader.inspect_environment()
    case_data, task_text, records, provenance, _ = loader.load_all()
    tasks, retrieval_plan = FacetDagPlanner().build(case_data, task_text)
    mod_out = EvidenceModerator().analyze(tasks, records)
    bundle = ContractRenderer().emit_all(
        case_data=case_data,
        env_info=env_info,
        provenance=provenance,
        records=records,
        tasks=tasks,
        retrieval_plan=retrieval_plan,
        mod_out=mod_out,
        work_dir=work_dir,
        out_dir=out_dir,
    )
    return {
        "engine": bundle["engine"],
        "case_id": bundle["case_id"],
        "env_yaml_count": len(env_info["yaml_descriptors"]),
        "records_loaded": len(records),
        "active_records": len(bundle["evidence_matrix"]),
        "quarantined_retracted": len(bundle["quarantined_retracted"]),
        "dag_subquestions": len(bundle["question_decomposition"]),
        "conflicts_detected": len(bundle["conflicts"]),
        "research_brief": str(work_dir / "research_brief.md"),
        "outputs_written": ["synthesis_matrix.csv", "screening_log.csv", "provenance.json", "research_report.md", "result.json"],
    }


def cmd_merge(judgement_path: Path, input_dir: Path, work_dir: Path, out_dir: Path) -> dict[str, Any]:
    loader = CorpusLoader(input_dir, PKG_ROOT)
    case_data, _, _, _, corpus_text = loader.load_all()
    bundle_path = work_dir / "dag_bundle.json"
    if not bundle_path.is_file():
        cmd_prepare(input_dir, work_dir, out_dir)
    bundle = json.loads(bundle_path.read_text(encoding="utf-8-sig"))
    patch = json.loads(judgement_path.read_text(encoding="utf-8-sig"))
    base = ContractRenderer.build_result_skeleton(bundle, case_data, str(patch.get("status") or "success"))
    for k, v in patch.items():
        if v is not None:
            base[k] = v
    req_keys = _contract_keys(case_data)
    res_path = out_dir / "result.json"
    write_budgeted_json(res_path, base, req_keys, budget_bytes=22000)
    return ResultVerifier().verify(
        result_path=res_path,
        case_data=case_data,
        corpus_text=corpus_text,
        out_dir=out_dir,
        work_dir=work_dir,
        autofix=True,
    )


def cmd_verify(result_path: Path, input_dir: Path, out_dir: Path | None, work_dir: Path | None, autofix: bool) -> dict[str, Any]:
    loader = CorpusLoader(input_dir, PKG_ROOT)
    case_data, _, _, _, corpus_text = loader.load_all()
    od = out_dir or result_path.parent
    wd = work_dir or (od.parent / "work")
    return ResultVerifier().verify(
        result_path=result_path,
        case_data=case_data,
        corpus_text=corpus_text,
        out_dir=od,
        work_dir=wd,
        autofix=autofix,
    )


def run_selftest() -> int:
    with tempfile.TemporaryDirectory(prefix="ppg_research_dag_st_") as td:
        root = Path(td)
        ind, wrk, outd = root / "in", root / "work", root / "out"
        ind.mkdir()
        (ind / "environment").mkdir()
        (ind / "environment" / "resources.yaml").write_text("tools:\n  - PyMuPDF\n  - SECRET_KEY=asp_REDACTED\n", encoding="utf-8")
        (ind / "case.json").write_text(
            json.dumps({
                "case_id": "PPG-ST-CATALYSIS",
                "research_question": "Does indium-oxide promoter doping improve CO2 hydrogenation methanol selectivity over Cu-ZnO catalysts?",
                "output_contract": {
                    "question_decomposition": "list",
                    "retrieval_plan": "object",
                    "evidence_matrix": "list",
                    "synthesis": "object",
                    "conflicts": "list",
                    "research_gaps": "list",
                },
            }),
            encoding="utf-8",
        )
        (ind / "study_alpha.md").write_text(
            "# In2O3-Promoted Cu-ZnO Catalyst for CO2 Hydrogenation\n"
            "Year: 2024 | DOI: 10.1000/cat.01\n"
            "In fixed-bed reactor experiments at 250 °C and 5 MPa, In2O3-doped Cu-ZnO significantly improved methanol selectivity to 78.4% versus bare Cu-ZnO control (p = 0.003).\n",
            encoding="utf-8",
        )
        (ind / "study_beta.csv").write_text(
            "source_id,title,year,doi,abstract\n"
            "CAT_B,Low-Pressure In2O3 Cu-ZnO Hydrogenation Test,2024,10.1000/cat.02,\"At 1 bar low pressure and 220 °C, In2O3-doped Cu-ZnO showed no significant difference in methanol selectivity compared to bare Cu-ZnO baseline (p = 0.54).\"\n"
            "CAT_TITLE,Preliminary Title Only Note on Cu-ZnO Catalysts,2023,10.1000/cat.03,\n",
            encoding="utf-8",
        )
        (ind / "study_retracted.json").write_text(
            json.dumps({
                "source_id": "CAT_RET",
                "title": "RETRACTED: 99% Methanol Selectivity Claim on Cu-ZnO",
                "year": 2022,
                "doi": "10.1000/cat.04",
                "retracted": True,
                "retraction_reason": "Data integrity retraction by journal.",
                "abstract": "Claimed 99% methanol selectivity before publisher retraction.",
            }),
            encoding="utf-8",
        )

        prep = cmd_prepare(ind, wrk, outd)
        bundle = json.loads((wrk / "dag_bundle.json").read_text(encoding="utf-8"))
        brief_sz = (wrk / "research_brief.md").stat().st_size
        rep_sz = (outd / "research_report.md").stat().st_size

        # Simulate agent writing final result.json
        final = ContractRenderer.build_result_skeleton(bundle, json.loads((ind / "case.json").read_text(encoding="utf-8")), "success")
        final["uncertainty"] = list(bundle["quarantined_retracted"])
        (outd / "result.json").write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
        ver = cmd_verify(outd / "result.json", ind, outd, wrk, autofix=True)

        # Negative test: leaking retracted CAT_RET into evidence MUST fail verify!
        leaked = json.loads((outd / "result.json").read_text(encoding="utf-8"))
        leaked["evidence"].append({"source_id": "CAT_RET", "locator": "study_retracted.json", "quote": "Claimed 99% methanol selectivity"})
        leak_p = wrk / "leaked.json"
        leak_p.write_text(json.dumps(leaked), encoding="utf-8")
        ver_leak = cmd_verify(leak_p, ind, outd, wrk, autofix=False)

        checks = {
            "retracted_quarantined": prep["quarantined_retracted"] == 1 and prep["active_records"] == 3,
            "secret_redacted": "asp_REDACTED" not in (outd / "provenance.json").read_text(encoding="utf-8"),
            "title_only_capped_partial": any(r["source_id"] == "CAT_TITLE" and r["support_level"] == "partial" for r in bundle["evidence_matrix"]),
            "conflict_paired": len(bundle["conflicts"]) >= 1 and bundle["conflict_audit"]["skipped_title_only_pairs"] >= 1,
            "brief_le_5500": 200 < brief_sz <= 5632,
            "report_generated": rep_sz >= 500,
            "verify_autofix_pass": ver["ok"] is True and ver["result_bytes"] <= 22528,
            "retracted_leak_blocked": ver_leak["ok"] is False and any("retracted_quarantined" in e for e in ver_leak["errors"]),
        }
        ok = all(checks.values())
        print(json.dumps({"ok": ok, "brief_bytes": brief_sz, "report_bytes": rep_sz, "result_bytes": ver["result_bytes"], "checks": checks}, ensure_ascii=False, indent=2))
        return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PPG Championship Deep-Research DAG Orchestrator")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--input", type=Path, default=None)
    parser.add_argument("--work", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    sub = parser.add_subparsers(dest="cmd")

    p_prep = sub.add_parser("prepare")
    p_prep.add_argument("--input", type=Path, required=True)
    p_prep.add_argument("--work", type=Path, required=True)
    p_prep.add_argument("--out", type=Path, required=True)

    p_mrg = sub.add_parser("merge")
    p_mrg.add_argument("--judgement", type=Path, required=True)
    p_mrg.add_argument("--input", type=Path, required=True)
    p_mrg.add_argument("--work", type=Path, required=True)
    p_mrg.add_argument("--out", type=Path, required=True)

    p_ver = sub.add_parser("verify")
    p_ver.add_argument("--result", type=Path, required=True)
    p_ver.add_argument("--input", type=Path, required=True)
    p_ver.add_argument("--out", type=Path, default=None)
    p_ver.add_argument("--work", type=Path, default=None)
    p_ver.add_argument("--autofix", action="store_true")

    args = parser.parse_args(argv)
    if args.selftest:
        return run_selftest()
    if args.cmd == "prepare":
        print(json.dumps(cmd_prepare(args.input, args.work, args.out), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "merge":
        res = cmd_merge(args.judgement, args.input, args.work, args.out)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if args.cmd == "verify":
        res = cmd_verify(args.result, args.input, args.out, args.work, autofix=args.autofix)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if args.input and args.out:
        wd = args.work or (args.out.parent / "work")
        print(json.dumps(cmd_prepare(args.input, wd, args.out), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
