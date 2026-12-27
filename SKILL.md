---
name: research-dataclass-pipeline-workflow
description: Domain-specific analysis and contract-locked deliverable generation workflow.
---

# Deep Research Orchestration: Decomposition, Retrieval Planning, and Evidence Synthesis

## Purpose and Scope

This skill turns a complex research question into a dependency-ordered DAG of independently searchable sub-questions, plans retrieval order and stop conditions offline, aligns evidence across `case.json` and every standalone source file in `/input` (JSON, CSV, TSV, MD, TXT, PDF), quarantines retracted records, audits directional conflicts without taking sides, and reports bounded batch-internal research gaps.

The skill is deterministic and offline. It never claims global literature completeness. All conclusions must trace back to verbatim quoted spans with locators.

## Environment and Paths

- Skill root: `/skills/weekly-skill`
- Inputs: `/input` (`case.json`, `task.md`, and material files)
- Working directory: `/app/work`
- Deliverables: `/app/output` (including `/app/output/result.json`)
- Package scripts: `scripts/inspect_ctx.py`, `scripts/launcher_stage.py`, `scripts/draft_flow.py`

## Output Contract

Read `/input/case.json` first and capture its `case_id` and `output_contract`. Every top-level key required by `output_contract` must appear in `/app/output/result.json` and must be non-empty. The expected root keys are:

`case_id`, `status`, `result`, `evidence`, `uncertainty`, `errors`, `stats`

Allowed `status` literals: `success`, `partial`, `insufficient_input`, `failed`.

Write `/app/output/result.json` in UTF-8 using `json.dump(..., ensure_ascii=False, separators=(',', ':'))` so the file stays compact. Keep it strictly `<= 20500` bytes and never above `22528` bytes. Never drop a required `output_contract` key or use a disallowed `status` value to save space.

## Core Orchestration Rules

1. **Dependency-aware sub-question DAG.** Split the question along facets such as object, mechanism, method, comparison, outcome, and time window. Each sub-question carries `depends_on`, `query_terms`, and a `stop_condition`. Topologically sort the DAG into `execution_stages` so parallelizable work is grouped and prerequisites run first. Do not invent facets absent from the inputs.
2. **Multi-source evidence back-linking.** Read embedded `records[]` in `case.json` plus every standalone source file under `/input`. For each `source_id`, keep all matched facets with verbatim short quotes and locators in `record_alignment`, but assign the source to a single primary sub-question in `evidence_matrix` to avoid double weighting. A record matched only on its title has `support_level` capped at `partial`.
3. **Retraction quarantine.** Any record flagged `retracted` must be excluded (`exclude_retracted`), logged in `uncertainty`, and never cited as supporting evidence.
4. **Neutral conflict audit.** Opposite-direction pairs (`favours` versus `no_difference` or `mixed`) that share topic terms and are not title-only fallbacks are listed pairwise. Both sides carry a verbatim `quote` and `locator`. Report `conflict_audit` counts and explain conditional differences; never side with one source.
5. **Explicit boundary statement.** Declare `network_used: false` everywhere it applies. Distinguish batch-internal gaps (`no_evidence`, `single_source`, `metadata_incomplete`) from genuine domain-wide gaps.

## Mandatory Workflow

### Step 1 — Generate the complete initial result directly

Run the package's producing command first, before any audit or staging script, so a complete valid `/app/output/result.json` and its companion deliverables exist immediately:

```bash
python3 -B /skills/weekly-skill/scripts/draft_flow.py --case /input/case.json --input /input --out /app/output/result.json --work /app/work
```

This command writes `/app/output/result.json` directly into `/app/output` along with the companion artifacts (`research_report.md`, `synthesis_matrix.csv`, `screening_log.csv`, `provenance.json`). Do not run audit-only or staging scripts before this step.

### Step 2 — Inspect the generated audit context

```bash
python3 -B /skills/weekly-skill/scripts/inspect_ctx.py --input /input --work /app/work --out /app/work/audit_context.json
```

Read `/app/work/audit_context.json` and the core source files in `/input` with `read_file`. Verify DAG dependencies, retraction quarantine entries, the experimental-condition differences behind each conflict pair, and the evidence boundary for every sub-question. Add domain-level methodological interpretation where the inputs support it.

### Step 3 — Refine the deliverables in place

Update `/app/output/research_report.md` so it contains: the research question and DAG decomposition table, retrieval order and stop conditions, a per-sub-question evidence matrix with synthesis, the conflict comparison with condition attribution, retraction quarantine and research gaps, and the offline boundary statement.

Refine `/app/output/result.json` in place only where justified. Its structure must cover all `output_contract` keys plus the exact `case_id` and an honest `status`:

```json
{
  "case_id": "<matches /input/case.json>",
  "status": "success",
  "question_decomposition": [{"sq_id": "SQ1", "facet": "target_population", "description": "...", "depends_on": [], "query_terms": [], "stop_condition": "..."}],
  "retrieval_plan": {"network_used": false, "execution_stages": [{"stage": 0, "parallel_subquestions": ["SQ1"]}]},
  "evidence_matrix": [{"sq_id": "SQ1", "source_id": "S1", "direction": "favours", "support_level": "supported", "locator": "...", "quote": "<verbatim short quote>"}],
  "synthesis": {"summary": "...", "by_subquestion": [], "network_used": false},
  "conflicts": [{"pair": ["S1", "S2"], "source_a": {"source_id": "S1", "quote": "<verbatim short quote>"}, "source_b": {"source_id": "S2", "quote": "<verbatim short quote>"}, "moderator_explanation": "..."}],
  "conflict_audit": {"pairs_compared": 1, "opposite_direction_pairs": 1, "skipped_title_only_pairs": 0, "conflicts_reported": 1},
  "research_gaps": [{"type": "single_source", "sq_id": "SQ1", "basis": "..."}],
  "evidence": [{"source_id": "S1", "locator": "...", "quote": "<verbatim short quote copied from input>"}],
  "uncertainty": [],
  "limitations": ["Offline batch-internal evidence synthesis only; no external database search performed."],
  "artifacts": ["/app/output/research_report.md", "/app/output/synthesis_matrix.csv", "/app/output/screening_log.csv", "/app/output/provenance.json", "/app/output/result.json"]
}
```

### Step 4 — Contract and quotation self-check gate

```bash
python3 -B /skills/weekly-skill/scripts/inspect_ctx.py check --result /app/output/result.json --input /input
```

Deliver only after the check reports `"ok": true`. If `errors` are listed, fix each one and re-run the check.

## Optional Baseline Comparison

When `case.json` embeds `records[]` and a baseline comparison is useful, run the launcher stage after Step 1:

```bash
python3 -B /skills/weekly-skill/scripts/launcher_stage.py --case /input/case.json --out /app/work/baseline_result.json --work /app/work
```

This writes only to `/app/work` and must never block or precede the initial `/app/output/result.json`.

## Execution Discipline

- Run Step 1 first thing so a complete, valid initial `/app/output/result.json` exists before any refinement.
- Never write custom Python helper scripts containing hardcoded `/input` string literals.
- Never retype `result.json` by hand from scratch; edit the script-generated file in place and re-run the check command to confirm `"ok": true`.
- Never repeat an identical failing bash command more than once. Fix the arguments, or finalize `/app/output/result.json` with an honest status (`partial` or `insufficient_input`).
- Do not read `scripts/*.py`, `docs/*.md`, `rules/*.md`, or `examples/*` sources; all commands and output structures are inlined above.
- Target at most 10 total turns.

## Fallbacks and Budget

- No research question or no readable records → `status="insufficient_input"`; fabricate no conclusions.
- Fewer than two valid records, or heavy retraction exclusion → `status="partial"`.
- Budget: 64 requests, 900 seconds, 16384 tokens. Execution is offline and deterministic, using only the Python standard library with no network access.
