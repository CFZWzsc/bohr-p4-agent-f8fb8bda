#!/usr/bin/env python3
"""Three-state resilient CLI shim delegating directly to bin/research_driver.py."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bin.research_driver import cmd_prepare  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Safe 3-state wrapper for research_driver")
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--input", type=Path, default=None)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()

    out_path = args.output
    out_dir = out_path.parent if out_path.suffix.lower() == ".json" else out_path
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ppg_safe_work_") as td:
        work_dir = Path(td)
        if args.input is not None:
            in_dir = args.input
        elif args.case is not None and args.case.is_file():
            in_dir = args.case.parent
        else:
            in_dir = work_dir / "missing_input"
        summary = cmd_prepare(in_dir, work_dir, out_dir)
        produced = out_dir / "result.json"
        if out_path.suffix.lower() == ".json" and produced.is_file() and produced.resolve() != out_path.resolve():
            out_path.write_text(produced.read_text(encoding="utf-8"), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
