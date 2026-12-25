---
name: ppg-dag-research-synthesizer
description: Modular DAG-driven deep-research workflow for multi-source scientific evidence synthesis (agent-f8fb8bda). Builds Kahn-layered sub-question dependency waves, loads heterogeneous local corpora (.json/.jsonl/.csv/.md/.pdf/.bib/.ris/.xml), quarantines retracted papers from active citations, caps title-only sources at partial support, moderates opposing-direction conflicts non-partisanly with verbatim quotes, and enforces <=22 KB contract-complete result.json via bin/research_driver.py.
---

# Modular DAG Deep-Research Synthesizer (`agent-f8fb8bda` · 深度研究多源编排)

Orchestrate reproducible, offline deep-research synthesis across multi-source organizer-provided scientific batches using the modular `research_core/` + `bin/research_driver.py` suite.

> **Execution Budget Guard (Target <= 5 Turns, Zero Probe Loops)**
> Invoke ONLY `bin/research_driver.py` (`prepare` and `verify --autofix`) directly without pipes (`| head`/`| tail`). Do **NOT** read `research_core/*.py`, `bin/*.py`, `specs/*`, `samples/*`, `/app/work/dag_bundle.json`, or the starter `/app/output/result.json`, and NEVER write helper scripts (`inspect.py`/`dump.py`) or run `python3 -c` loops. Everything fits cleanly inside the single `< 3.7 KB` `/app/work/research_brief.md`!

## Non-Negotiable Quality & Compliance Invariants

1. **Runtime Contract Completeness & Size Cap**: `/app/output/result.json` MUST stay strictly **`<= 22 KB`** (`22,528` bytes), mirror exact `case_id`, emit an honest `status` (`success` / `partial` / `insufficient_input`), and populate EVERY root key declared in `/input/case.json -> output_contract` with non-empty values.
2. **Dependency-Ordered Sub-Question DAG**: Break the target question into concrete facet nodes (`SQ1..SQk`) linked by explicit `depends_on` edges, grouped into topological waves (`retrieval_plan.execution_stages`), each paired with query keywords and an explicit `stop_condition`.
3. **Retracted-Study Quarantine & Single-Counted Weighting**:
   - Any paper flagged as retracted or withdrawn is strictly quarantined under `uncertainty` (`kind: "exclude_retracted"`) and **MUST NEVER appear** inside `evidence_matrix` or `evidence` (the verification gate rejects any leaked retracted ID!).
   - Keep full multi-facet matches in `record_alignment`, but assign each active source to exactly one primary sub-question in `evidence_matrix` to prevent double counting.
   - Records lacking abstracts and full text (`title_only = true`) are capped at `support_level = "partial"` and excluded from conflict pairing.
4. **Non-Partisan Conflict Moderation**: Present opposing-direction non-title-only studies (`favours` vs `no_difference` / `mixed`) side by side with BOTH verbatim quotes, locators, and experimental-condition moderators (temperature, pressure, dosage, scale, comparator), accompanied by `conflict_audit` counts — never pick a winner.
5. **Strict Offline & Bounded-Proposal Honesty**: Declare `retrieval_plan.network_used: false` and `corpus_boundary` (`scope: "organizer_local_sources_only"`, `global_completeness_claimed: false`, `global_novelty_claimed: false`, `completed_experiments_claimed: false`). Classify research gaps strictly as batch-internal (`no_evidence` / `single_source` / `metadata_incomplete`).
6. **Verbatim Evidence Grounding**: Copy every `quote` verbatim from `/app/work/research_brief.md` without paraphrasing.

## Four-Turn Deterministic Pipeline

### Turn 1 — Run Offline Corpus Ingestion, DAG Scheduling & Moderation
```bash
python3 -B /skills/weekly-skill/bin/research_driver.py prepare --input /input --work /app/work --out /app/output
```
This single command executes `CorpusLoader` (including safe secret-redacting `environment/` probe and multi-format PDF/JSON/CSV/MD/Bib/RIS/XML decoding), `FacetDagPlanner` (Kahn topological wave scheduler), `EvidenceModerator` (retraction quarantine, single-counted alignment, conflict pairing, gap classification), and `ContractRenderer` — automatically generating:
- `/app/work/research_brief.md` (`<= 5.5 KB` self-contained brief with verbatim quotes)
- `/app/output/synthesis_matrix.csv`, `/app/output/screening_log.csv`, `/app/output/provenance.json`
- `/app/output/research_report.md` (draft) and starter `/app/output/result.json`.

### Turn 2 — Parallel Read of Contract & Distilled Brief
In ONE turn, call `read_file` in parallel on `/input/case.json` and `/app/work/research_brief.md` (plus `/input/task.md` if present). Do NOT call `read_file` on `/app/output/result.json` or `/app/output/research_report.md` — proceed immediately to Turn 3!

### Turn 3 — Parallel Write of Final Report & Final `result.json`
In ONE turn, directly overwrite both files in parallel with `write_file` using ONLY the facts and verbatim quotes from `/app/work/research_brief.md`:
1. `/app/output/research_report.md` — concise, publication-grade synthesis report covering the DAG & wave schedule, single-counted evidence table, non-partisan conflict moderation with operating conditions, retraction quarantine log, batch-internal gaps, and offline scope limits.
2. `/app/output/result.json` — compact (`<= 20 KB`), root-complete JSON containing `case_id`, `status`, all `output_contract` keys, `retrieval_plan` (`network_used: false`), `corpus_boundary`, `conflict_audit`, and verbatim quotes directly from `research_brief.md`:
```json
{
  "case_id": "<exact case_id from /input/case.json>",
  "status": "success",
  "question_decomposition": [{"sq_id": "SQ1", "facet": "scope_and_system", "description": "...", "depends_on": [], "query_terms": [], "stop_condition": "..."}],
  "retrieval_plan": {"network_used": false, "planner_mode": "kahn_topological_waves", "execution_stages": [{"stage": 0, "parallel_subquestions": ["SQ1"]}]},
  "evidence_matrix": [{"sq_id": "SQ1", "source_id": "S01", "source_file": "...", "direction": "favours", "support_level": "supported", "locator": "...", "quote": "<verbatim quote from research_brief.md>"}],
  "synthesis": {"summary": "...", "by_subquestion": [], "network_used": false},
  "conflicts": [{"pair": ["S01", "S02"], "source_a": {"source_id": "S01", "direction": "favours", "locator": "...", "quote": "<verbatim quote>"}, "source_b": {"source_id": "S02", "direction": "no_difference", "locator": "...", "quote": "<verbatim quote>"}, "moderator_explanation": "..."}],
  "conflict_audit": {"pairs_compared": 1, "opposite_direction_pairs": 1, "skipped_title_only_pairs": 0, "conflicts_reported": 1},
  "research_gaps": [{"type": "single_source", "sq_id": "SQ2", "scope": "batch_internal_only", "basis": "..."}],
  "evidence": [{"source_id": "S01", "locator": "...", "quote": "<verbatim quote from research_brief.md>"}],
  "corpus_boundary": {"scope": "organizer_local_sources_only", "network_used": false, "global_completeness_claimed": false, "global_novelty_claimed": false, "completed_experiments_claimed": false},
  "uncertainty": [],
  "limitations": ["Offline batch-internal synthesis only; no external database retrieval or wet-lab experiments performed."],
  "artifacts": ["research_report.md", "synthesis_matrix.csv", "screening_log.csv", "provenance.json", "result.json"]
}
```

### Turn 4 — Mandatory Autofix & Verification Gate
```bash
python3 -B /skills/weekly-skill/bin/research_driver.py verify --result /app/output/result.json --input /input --out /app/output --work /app/work --autofix
```
Confirm `"ok": true`, `result_bytes <= 22528`, `retracted_quarantined` PASS, `quotes_verbatim` 100%, and `errors == []`, then deliver the final concise summary immediately!

## Edge Cases & Resource Limits
- Missing `case.json` or zero non-retracted sources -> set `status: "insufficient_input"`, record limitation in `uncertainty`, never invent claims.
- Fewer than two active non-retracted sources -> set `status: "partial"` and mark single-source gaps explicitly.
- Execution envelope: 64 requests / 900 seconds / 16,384 tokens per response; strictly offline (`python3 -B`, never prefix shell commands with `ENV=1`).
