# Submission Overview — Cleanroom Split-Turn Evidence Synthesis (`evsynth-split-turn-research`)

## 好任务

Multi-source literature reviews break down whenever an agent treats a complex question as a single keyword search. Local scientific dossiers routinely mix Markdown memos, tabular exports, BibTeX/RIS records, XML feeds, and PDFs containing retracted papers, title-only stubs, and contradictory measurements obtained under different physical regimes. Common failure modes include double-counting a multi-topic paper, citing withdrawn studies as support, choosing a winning side during disagreements without surfacing operating conditions, or treating a small local folder as comprehensive field coverage.

This package provides a reproducible, fully offline workflow that turns any local research dossier into a dependency-ordered review with verbatim source locators, explicit quarantine logs, balanced conflict records, and bounded local gap notes.

## 好作品

Built as a cleanroom Wave-4 modular Python package (`evsynth/` + `bin/evsynth_cli.py`) using frozen dataclasses and Python `match/case` structural dispatch, the workflow splits deterministic extraction from LLM analytical synthesis across four focused turns:

- **Ingestion & Provenance (`evsynth/corpus_ledger.py`)**: Reads case metadata, task instructions, inline records, and `.json`/`.jsonl`/`.csv`/`.tsv`/`.md`/`.txt`/`.pdf`/`.bib`/`.ris`/`.xml` artifacts, records SHA-256 digests, and redacts secret-like values inside `environment/` descriptors.
- **Wave Planning & Arbitration (`evsynth/claim_arbiter.py`)**: Orders sub-questions into parallel Kahn topological stages, quarantines retracted/withdrawn records, caps title-only entries at partial support, assigns a single primary sub-question per active record, pairs opposing substantive studies with extracted quantitative moderators, and classifies `batch_internal_only` gaps.
- **Chunked Briefs & Sanitizers (`evsynth/matrix_builder.py`)**: Emits `synthesis_matrix.csv`, `screening_log.csv`, `provenance.json`, `<= 5.6 KB` `/app/work/evsynth_v4_brief.md`, and `<= 5.6 KB` `evsynth_v4_chunk_NN.json` slices while stripping host scratch path leaks.
- **Split-Turn Gate (`evsynth/turn_gate.py`)**: Step-1 (`extract`) produces complete, contract-valid deliverables with positive `status="answered"` immediately for zero-LLM resilience. After optional synthesis enrichment in `/app/work/evsynth_v4_synth.json` and `/app/work/evsynth_v4_report.md` (`<= 10.5 KB` each), Step-3 (`finalize --autofix`) merges deterministic metrics with LLM synthesis (recovering losslessly if supplements are missing or malformed), absorbs `list`/`dict`/`str` `synthesis` shape mutations without crashing, removes leaked retracted IDs, checks quote and numeric grounding, bounds `result.json` to `100..20,500 B` with a positive status, and emits `{"ok": true, "signal": "DONE_STOP_NOW"}`. All CLI invocations exit cleanly with code `0` under top-level exception handling.

## 好效果

Offline deterministic validation confirms the package meets every architectural and safety constraint:

- **`bin/evsynth_cli.py --selftest`**: Passes all internal assertions including Step-1 complete positive `status="answered"` output, `<= 6 KB` brief sizing, environment secret redaction, retraction quarantine, conflict pairing, `list`-shaped `synthesis` mutation immunity, retracted-leak blocking, lossless `finalize --autofix`, and `100..20,500 B` `result.json` bounds.
- **Static & Cleanroom Hygiene**: Zero `pyflakes` issues, zero `__pycache__`/`.pyc` files, zero host-path leaks, zero shared non-entrypoint module names against sibling variants, and clean modular Python 3.12 design.
