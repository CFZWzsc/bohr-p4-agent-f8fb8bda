# Contract & Architecture Guide — `ppg-dag-research-synthesizer`

## Module Boundaries
- `research_core/corpus_loader.py` — Pure ingestion & secret-redacted `environment/` probe. Produces immutable `SourceRecord` objects and file-level SHA-256 digests.
- `research_core/dag_scheduler.py` — Acyclic sub-question decomposition and Kahn's algorithm topological layering (`execution_stages`).
- `research_core/conflict_moderator.py` — Retracted-record quarantine (`exclude_retracted`), title-only `partial` capping, single-counted primary-facet assignment, non-partisan conflict pairing with operating-condition moderators, and batch-internal gap taxonomy.
- `research_core/contract_guard.py` — Dynamic `/input/case.json` `output_contract` key mirroring, `<= 5.5 KB` `research_brief.md` distillation, CSV/Markdown/provenance emission, `<= 22 KB` JSON compaction, and `ResultVerifier`.
- `bin/research_driver.py` — Unified CLI (`prepare`, `merge`, `verify --autofix`, `--selftest`).
- `scripts/run_skill_safe.py` — Three-state container smoke wrapper (`normal` / `missing` / `empty`).

## Mandatory Honesty & Verification Rules
1. `retrieval_plan.network_used` MUST be `false`.
2. `corpus_boundary` MUST set `global_completeness_claimed: false`, `global_novelty_claimed: false`, and `completed_experiments_claimed: false`.
3. Retracted `source_id` entries MUST appear exclusively in `uncertainty` and `screening_log.csv` (never in `evidence_matrix` or `evidence`).
4. Every quote inside `evidence`, `evidence_matrix`, and `conflicts` MUST match a verbatim span in `/input/*`.
