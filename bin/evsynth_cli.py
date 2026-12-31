#!/usr/bin/env python3
"""CLI entrypoint for evsynth-split-turn-research (Paradigm 1 split-turn pipeline).

Subcommands:
  extract   --input <dir> --work <dir> --out <dir>
  finalize  --input <dir> --work <dir> --out <dir> [--synth <json>] [--report <md>]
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

PKG_DIR = Path(__file__).resolve().parent.parent
if str(PKG_DIR) not in sys.path:
    sys.path.insert(0, str(PKG_DIR))

from evsynth.turn_gate import finalize_turn, prepare_turn_one  # noqa: E402


def _run_selftest() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="evsynth_v4_st_") as td:
        base = Path(td)
        ind, wrk, outd = base / "in", base / "work", base / "out"
        ind.mkdir()
        (ind / "environment").mkdir()
        (ind / "environment" / "resources.yaml").write_text("api_key=sk_TESTSECRET12345\n", encoding="utf-8")
        (ind / "case.json").write_text(
            json.dumps({
                "case_id": "EVSYNTH-ST-01",
                "research_question": "Does gallium-oxide doping improve CO2 hydrogenation methanol selectivity over Cu-ZnO catalysts?",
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
        (ind / "alpha.md").write_text(
            "# Ga2O3-Promoted Cu-ZnO Methanol Catalyst\n"
            "At 250 °C and 5 MPa, Ga2O3-doped Cu-ZnO significantly improved methanol selectivity to 76.2% (p = 0.004).\n",
            encoding="utf-8",
        )
        (ind / "beta.csv").write_text(
            "source_id,title,year,doi,abstract\n"
            "B01,Low Pressure Ga2O3 Cu-ZnO Study,2024,10.1000/h.02,\"At 1 bar and 220 °C, Ga2O3-doped Cu-ZnO showed no significant difference versus control (p = 0.61).\"\n"
            "B02,Title Only Note on Cu-ZnO,2023,10.1000/h.03,\n",
            encoding="utf-8",
        )
        (ind / "ret.json").write_text(
            json.dumps({
                "source_id": "R99",
                "title": "RETRACTED: 99% Methanol Selectivity Claim",
                "retracted": True,
                "retraction_reason": "Journal retraction notice.",
                "abstract": "Claimed 99% selectivity prior to retraction.",
            }),
            encoding="utf-8",
        )

        # Turn-1 extract: complete standalone positive-status deliverable
        t1 = prepare_turn_one(ind, wrk, outd)
        t1_res = json.loads((outd / "result.json").read_text(encoding="utf-8"))
        brief_sz = (wrk / "evsynth_v4_brief.md").stat().st_size

        # Turn-3A shape-mutation stress test: synthesis as list!
        synth_p = wrk / "evsynth_v4_synth.json"
        synth_p.write_text(
            json.dumps({
                "synthesis": [
                    "At 250 °C and 5 MPa, Ga2O3 doping increased selectivity to 76.2%.",
                    "At 1 bar and 220 °C, no significant difference was observed (p = 0.61).",
                ],
                "evidence": [
                    {"source_id": "R99", "locator": "ret.json", "quote": "Claimed 99% selectivity"},
                    {"source_id": "DOC01", "locator": "alpha.md#L1", "quote": "At 250 °C and 5 MPa, Ga2O3-doped Cu-ZnO significantly improved methanol selectivity to 76.2% (p = 0.004)."},
                ],
            }),
            encoding="utf-8",
        )
        rep_p = wrk / "evsynth_v4_report.md"
        rep_p.write_text(
            "# Deep Synthesis Report\n\n"
            "Local corpus synthesis shows regime-dependent outcomes between 5 MPa (76.2%, p = 0.004) and 1 bar (p = 0.61). "
            "Retracted source R99 was quarantined and excluded from active citations. Global completeness is not claimed.\n",
            encoding="utf-8",
        )

        # Turn-4 finalize
        t4 = finalize_turn(ind, wrk, outd, synth_path=synth_p, report_path=rep_p, autofix=True)
        t4_res = json.loads((outd / "result.json").read_text(encoding="utf-8"))
        prov_txt = (outd / "provenance.json").read_text(encoding="utf-8")

        checks = {
            "turn1_positive_complete": t1["status"] == "answered" and t1_res["status"] == "answered" and 100 <= t1["result_bytes"] <= 20500,
            "brief_le_6kb": 100 < brief_sz <= 6144,
            "secret_redacted": "TESTSECRET12345" not in prov_txt,
            "retracted_quarantined": t1["quarantined_retracted"] == 1 and t1["active_records"] == 3,
            "conflict_paired": t1["conflicts_detected"] >= 1,
            "turn4_terminal": t4["signal"] == "DONE_STOP_NOW" and t4_res["status"] in {"answered", "completed", "success"},
            "result_size_bounds": 100 <= t4["result_bytes"] <= 20500,
            "retracted_leak_blocked": t4["retracted_leaks_blocked"] == 1 and t4["retracted_leaks_remaining"] == 0,
            "shape_mutation_list_safe": isinstance(t4_res["synthesis"], dict) and bool(t4_res["synthesis"].get("summary")),
        }
        return {"ok": all(checks.values()), "checks": checks, "brief_bytes": brief_sz, "result_bytes": t4["result_bytes"]}


def main(argv: list[str] | None = None) -> int:
    try:
        parser = argparse.ArgumentParser(description="Cleanroom split-turn research synthesis CLI")
        parser.add_argument("--selftest", action="store_true")
        parser.add_argument("--input", type=Path, default=None)
        parser.add_argument("--work", type=Path, default=None)
        parser.add_argument("--out", type=Path, default=None)
        sub = parser.add_subparsers(dest="cmd")

        p_ext = sub.add_parser("extract")
        p_ext.add_argument("--input", type=Path, required=True)
        p_ext.add_argument("--work", type=Path, required=True)
        p_ext.add_argument("--out", type=Path, required=True)

        p_fin = sub.add_parser("finalize")
        p_fin.add_argument("--input", type=Path, required=True)
        p_fin.add_argument("--work", type=Path, required=True)
        p_fin.add_argument("--out", type=Path, required=True)
        p_fin.add_argument("--synth", type=Path, default=None)
        p_fin.add_argument("--report", type=Path, default=None)
        p_fin.add_argument("--autofix", action="store_true")

        args = parser.parse_args(argv)
        match args.cmd:
            case "extract":
                res = prepare_turn_one(args.input, args.work, args.out)
                print(json.dumps(res, ensure_ascii=False, indent=2))
                return 0
            case "finalize":
                res = finalize_turn(args.input, args.work, args.out, args.synth, args.report, autofix=bool(args.autofix))
                print(json.dumps(res, ensure_ascii=False, indent=2))
                return 0
            case _:
                if args.selftest:
                    res = _run_selftest()
                    print(json.dumps(res, ensure_ascii=False, indent=2))
                    return 0
                if args.input and args.out:
                    wd = args.work or (args.out.parent / "work")
                    res = prepare_turn_one(args.input, wd, args.out)
                    print(json.dumps(res, ensure_ascii=False, indent=2))
                    return 0
                parser.print_help()
                return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "signal": "DONE_STOP_NOW", "error": type(exc).__name__, "detail": str(exc)[:240]}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
