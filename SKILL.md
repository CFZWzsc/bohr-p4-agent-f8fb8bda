---
name: ppg-dag-research-synthesizer
description: Modular DAG-driven deep-research workflow for multi-source scientific evidence synthesis (agent-f8fb8bda). Builds Kahn-layered sub-question dependency waves, loads heterogeneous local corpora (.json/.jsonl/.csv/.tsv/.md/.txt/.pdf/.docx/.bib/.ris/.xml), quarantines retracted papers from active citations, caps title-only sources at partial support, moderates opposing-direction conflicts non-partisanly with quantitative operating conditions and verbatim quotes, and enforces <=20 KB contract-complete result.json via bin/research_driver.py.
---

# Modular DAG Deep-Research Synthesizer (`agent-f8fb8bda`)

Orchestrate reproducible, offline deep-research synthesis across heterogeneous organizer-supplied literature batches via the modular `research_core/` + `bin/research_driver.py` toolchain.

## 1. Trigger Scope & Non-Trigger Boundaries

### When to Activate
- **Multi-source deep-research synthesis**: `/input` contains a research question (`case.json`, `input.json`, or `task.md`) paired with local literature batches (inline `records[]` and/or standalone `.json`, `.jsonl`, `.csv`, `.tsv`, `.md`, `.txt`, `.pdf`, `.docx`, `.bib`, `.ris`, `.xml` files).
- **Structured evidence governance**: The task requires decomposing an overarching question into dependency-ordered sub-questions (`SQ1..SQk`), mapping retrieval waves with stop conditions, quarantining retracted papers, auditing directional conflicts without taking sides, and classifying batch-internal evidence gaps.

### Boundary & Degraded Cases
- **Single-source or sparse corpus (`< 2` non-retracted sources)**: Still execute the full pipeline, emit `status: "partial"`, explicitly mark `single_source` / `no_evidence` gaps scoped to `batch_internal_only`, and refrain from extrapolating beyond the supplied files.
- **Title-only / abstract-missing records**: Include in inventory and `record_alignment`, cap `support_level` strictly at `"partial"`, exclude from pairwise conflict moderation, and record `metadata_incomplete` in `research_gaps`.
- **Missing `case.json` or zero non-retracted sources**: Emit `status: "insufficient_input"` with honest uncertainty entries rather than fabricating claims or citations.

### When NOT to Activate
- **Live web / external database crawling**: This Skill operates strictly offline (`network_used: false`); never claim global literature completeness, global novelty, or external online search coverage.
- **Wet-lab experiment execution or raw dataset model training**: Never present proposed follow-up experiments as completed results (`completed_experiments_claimed: false`).
- **Single-paper line-by-line manuscript editing or chart digitization**: Route to dedicated writing or plotting workflows.

> **Runtime Execution Budget Guard (Target <= 5 Turns, Zero Exploratory Loops)**
> Invoke ONLY `bin/research_driver.py` (`prepare` and `verify --autofix`) directly without shell pipes (`| head`/`| tail`). Do **NOT** read `research_core/*.py`, `bin/*.py`, `specs/*`, `references/*`, `samples/*`, `/app/work/dag_bundle.json`, or the starter `/app/output/result.json` during standard runs, and NEVER write temporary scripts (`inspect.py`/`dump.py`) or `python3 -c` loops. All facts, quotes, conditions, and contract keys fit cleanly inside `/app/work/research_brief.md`.

## 2. Non-Negotiable Quality & Compliance Invariants

1. **Contract Completeness & Compact Size Cap (`<= 20 KB`)**: `/app/output/result.json` MUST stay strictly **`<= 22 KB`** (target `<= 20 KB`), match exact `case_id`, emit a legal contract `status` (`success` / `answered` / `partial` / `insufficient_input`), and populate EVERY root key declared in `/input/case.json -> output_contract` with grounded non-empty values.
2. **Dependency-Ordered Sub-Question DAG (`Kahn Waves`)**: Decompose only facets supported by the question/corpus into concrete nodes (`SQ1..SQk`) linked by acyclic `depends_on` edges, scheduled into topological `retrieval_plan.execution_stages`, each carrying search `query_terms` and an explicit `stop_condition`.
3. **Retracted-Study Quarantine & Single-Counted Weighting**:
   - Any paper marked retracted, withdrawn, or carrying an expression of concern is quarantined under `uncertainty` (`kind: "exclude_retracted"`) and `screening_log.csv` (`quarantined_retracted`) and **MUST NEVER appear** in `evidence_matrix`, `evidence`, or supportive synthesis.
   - Retain all matched facets in `record_alignment`, while assigning each active source to exactly one `primary_sq` in `evidence_matrix` and `synthesis_matrix.csv` so no single study is double-counted.
   - Cap records lacking abstract and full text (`title_only = true`) at `support_level = "partial"` and skip them in conflict pairing.
4. **Non-Partisan Quantitative Conflict Moderation**: Pair opposing-direction non-title-only studies (`favours` vs `no_difference` / `mixed`) sharing domain terms side by side with BOTH verbatim quotes, locators, and extracted experimental moderators (temperature, pressure, dosage, sample size `n`, p-values/effect sizes, duration, comparator), accompanied by exact `conflict_audit` counts — never declare a winner.
5. **Strict Offline & Bounded-Proposal Honesty**: Explicitly emit `retrieval_plan.network_used: false` and `corpus_boundary` (`scope: "organizer_local_sources_only"`, `global_completeness_claimed: false`, `global_novelty_claimed: false`, `completed_experiments_claimed: false`). Frame every gap strictly as `batch_internal_only` (`no_evidence` / `single_source` / `metadata_incomplete`).
6. **Verbatim Evidence Grounding**: Copy every `quote` character-for-character from `/app/work/research_brief.md` without paraphrasing or ellipsis splicing.

## 3. Four-Turn Deterministic Pipeline

### Turn 1 — Offline Multi-Format Ingestion, DAG Wave Planning & Quantitative Moderation
```bash
python3 -B /skills/weekly-skill/bin/research_driver.py prepare --input /input --work /app/work --out /app/output
```
Runs `CorpusLoader` (safe secret-redacting `environment/` probe + `.json/.jsonl/.csv/.tsv/.md/.txt/.pdf/.docx/.bib/.ris/.xml` + nested `input.json`/`materials/` ingestion), `FacetDagPlanner` (Kahn topological wave scheduler), `EvidenceModerator` (retraction quarantine, single-counted alignment, quantitative moderator extraction, conflict pairing, gap taxonomy), and `ContractRenderer`, writing:
- `/app/work/research_brief.md` (`<= 5.5 KB` complete self-contained brief with verbatim quotes & quantitative condition anchors)
- `/app/output/synthesis_matrix.csv`, `/app/output/screening_log.csv`, `/app/output/provenance.json`
- `/app/output/research_report.md` (draft) and starter `/app/output/result.json`.

### Turn 2 — Parallel Read of Contract & Distilled Brief
In ONE turn, invoke `read_file` in parallel on `/input/case.json` and `/app/work/research_brief.md` (plus `/input/task.md` if present). Skip reading `/app/output/result.json` or `/app/output/research_report.md`; move directly to Turn 3.

### Turn 3 — Parallel Write of Final Report & Final `result.json`
In ONE turn, overwrite both deliverables in parallel with `write_file` using ONLY grounded facts, operating conditions, and verbatim quotes from `/app/work/research_brief.md`:
1. `/app/output/research_report.md` — structured publication-grade report detailing the DAG & wave schedule, single-counted evidence table, non-partisan conflict moderation with quantitative operating conditions, retraction quarantine log, batch-internal gaps, and explicit offline scope limits.
2. `/app/output/result.json` — compact (`<= 20 KB`), root-complete JSON containing `case_id`, legal `status`, every `output_contract` root key, `retrieval_plan` (`network_used: false`), `corpus_boundary`, `conflict_audit`, and verbatim quotes:
```json
{
  "case_id": "<exact case_id from /input/case.json>",
  "status": "success",
  "question_decomposition": [{"sq_id": "SQ1", "facet": "scope_and_system", "description": "...", "depends_on": [], "query_terms": [], "stop_condition": "..."}],
  "retrieval_plan": {"network_used": false, "planner_mode": "kahn_topological_waves", "execution_stages": [{"stage": 0, "parallel_subquestions": ["SQ1"]}]},
  "evidence_matrix": [{"sq_id": "SQ1", "source_id": "S01", "source_file": "...", "direction": "favours", "support_level": "supported", "locator": "...", "quote": "<verbatim quote>"}],
  "synthesis": {"summary": "...", "by_subquestion": [], "network_used": false},
  "conflicts": [{"pair": ["S01", "S02"], "source_a": {"source_id": "S01", "direction": "favours", "locator": "...", "quote": "<verbatim quote>"}, "source_b": {"source_id": "S02", "direction": "no_difference", "locator": "...", "quote": "<verbatim quote>"}, "moderator_explanation": "..."}],
  "conflict_audit": {"pairs_compared": 1, "opposite_direction_pairs": 1, "skipped_title_only_pairs": 0, "conflicts_reported": 1},
  "research_gaps": [{"type": "single_source", "sq_id": "SQ2", "scope": "batch_internal_only", "basis": "..."}],
  "evidence": [{"source_id": "S01", "locator": "...", "quote": "<verbatim quote>"}],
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
Confirm `"ok": true`, `result_bytes <= 22528`, `retracted_quarantined` PASS, `offline_bounded_honesty` PASS, `quotes_verbatim` 100%, and `errors == []`, then emit a concise final summary immediately.

## 4. Failure Modes & Resource Envelope
- Missing `case.json` or zero non-retracted sources -> `status: "insufficient_input"`, record explicit uncertainty, zero fabricated claims.
- Only 1 active non-retracted source or unresolved metadata gaps -> `status: "partial"`, label `single_source` / `metadata_incomplete` strictly as `batch_internal_only`.
- Runtime envelope: 64 requests / 900 seconds / 16,384 max output tokens per turn; strictly offline (`python3 -B`, never prefix commands with `ENV=1`).

## 5. On-Demand Reference Modules (Progressive Disclosure)
Consult only when encountering ambiguous corpus schemas, multi-stage DAG ties, or contract enum edge cases:
- DAG facet decomposition, Kahn wave ordering & stop-condition criteria: `references/dag-wave-methodology.md`
- Retraction quarantine, title-only caps & non-partisan quantitative conflict moderation: `references/conflict-and-retraction-protocol.md`
- Dynamic `output_contract` binding, `<= 20 KB` compaction & offline honesty checks: `references/contract-and-scope-boundaries.md`
