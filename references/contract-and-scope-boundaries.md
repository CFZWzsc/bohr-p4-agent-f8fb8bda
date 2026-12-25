# Output Contract Binding, `<= 20 KB` Compaction & Offline Honesty

## 1. Dynamic `output_contract` Alignment
- Inspect `/input/case.json -> output_contract` (dict keys, JSON Schema `properties`, or list of field specs) and guarantee every declared root key is present and non-empty in `/app/output/result.json`.
- If `output_contract` declares an explicit enum for `status` (e.g., `answered | partial | insufficient_evidence | input_error`), map top-level `status` strictly to a legal enum member while keeping `case_id` byte-identical to `/input/case.json`.

## 2. `<= 20 KB` Size Budget Without Evidence Loss
- Keep full verbose tables in companion files (`research_report.md`, `synthesis_matrix.csv`, `screening_log.csv`, `provenance.json`).
- Keep `/app/output/result.json` strictly `<= 22,528` bytes (compaction target `<= 20,480` bytes) via `ContractRenderer` / `ResultVerifier --autofix` without dropping any declared contract root key or breaking verbatim quote substrings.

## 3. Bounded Offline Scope Declarations
Every `result.json` must preserve:
- `retrieval_plan.network_used = false`
- `corpus_boundary.scope = "organizer_local_sources_only"`
- `corpus_boundary.global_completeness_claimed = false`
- `corpus_boundary.global_novelty_claimed = false`
- `corpus_boundary.completed_experiments_claimed = false`
- Research gaps tagged `scope = "batch_internal_only"` (`no_evidence` / `single_source` / `metadata_incomplete`), distinguishing batch coverage from field-wide absence.
