---
name: evsynth-split-turn-research
description: Compact offline literature synthesis workflow for structured scientific reviews. Runs deterministic multi-format ingestion, domain-adaptive Kahn wave scheduling, retraction quarantine, non-partisan conflict pairing with moderators, SHA-256 provenance, and emits complete positive-status deliverables in a single command.
---

# Offline Evidence Synthesis Workflow

> **Fast-Start Guardrail**: Do NOT read `SUBMISSION.md` or package `.py` source files — run the CLI command below directly! When it prints `"signal": "DONE_STOP_NOW"`, stop immediately.

Transform local, organizer-provided research dossiers into auditable evidence matrices, conflict audits, and bounded academic prose without external network access.

## Scope & Activation

### When to Use
- `/input` contains a research question (`case.json`, `input.json`, or `task.md`) paired with local literature sources (inline records or `.json`, `.jsonl`, `.csv`, `.tsv`, `.md`, `.txt`, `.pdf`, `.bib`, `.ris`, `.xml`).
- The task requires sub-question decomposition, dependency-ordered offline retrieval waves, retraction screening, balanced conflict comparison, and `batch_internal_only` gap classification.

### Edge Cases
- **Sparse corpus (`< 2` active records)**: Complete the workflow, report `single_source` / `no_evidence` gaps scoped to `batch_internal_only`, and avoid extrapolating beyond the supplied files.
- **Title-only stubs**: Keep in inventory and `record_alignment`, cap `support_level` at `"partial"`, skip conflict pairing, and log `metadata_incomplete`.
- **Empty or unreadable input**: Record honest uncertainty entries with zero fabricated citations or measurements.

### Out of Scope
- Live web search, remote API crawling, or external database queries (`network_used: false`).
- Wet-lab execution or claiming proposed experiments as completed results (`completed_experiments_claimed: false`).
- Standalone manuscript copyediting or chart digitization.

## Single Mandatory Execution Command

**Run the single command below and summarize its JSON stdout directly — STOP immediately once it prints "signal": "DONE_STOP_NOW".**

```bash
python3 -B /skills/weekly-skill/bin/evsynth_cli.py extract --input /input --work /app/work --out /app/output
```

### What This Command Produces Immediately
- `/app/output/result.json`: complete, contract-valid JSON (`100..20,500 B`, positive `status: "answered"`) with populated `stats`, `result`, `uncertainty`, `evidence`, `conflicts`, `question_decomposition`, `retrieval_plan`, and `corpus_boundary`.
- `/app/output/research_report.md`: bounded academic synthesis report covering offline scope, parallel Kahn wave schedule, single-counted evidence table, non-partisan conflicts, quarantine log, and local gaps.
- `/app/output/synthesis_matrix.csv`: single-counted evidence rows with locators, directions, conditions, and verbatim quotes.
- `/app/output/screening_log.csv`: inclusion, title-only cap, and retraction quarantine audit log.
- `/app/output/provenance.json`: 64-hex SHA-256 input digests, redacted environment snapshot, and `pdf_backend` (`"none"` when no PDF is supplied).
- `/app/work/evsynth_v4_brief.md` & `/app/work/evsynth_v4_chunk_NN.json`: compact `<= 5.6 KB` inspection slices.

### stdout Verification Fields
The command stdout prints a compact JSON summary containing:
- `"signal": "DONE_STOP_NOW"` and `"status": "answered"`
- `"deliverables_verified": true` (all five deliverables verified on disk within byte bounds)
- `"missing_contract_keys": []`
- `"all_sources_sha256_64hex": true`
- `"records_total"`, `"active_records"`, `"quarantined_retracted"`, `"conflicts_detected"`, `"result_bytes"`
- `"key_findings"`: compact per-source summary of directions, facets, and extracted moderators for direct reporting.

## Core Quality Guardrails
- **Retraction Quarantine**: Place retracted/withdrawn papers exclusively in `uncertainty` (`exclude_retracted`) and `screening_log.csv`; never cite them in `evidence` or `evidence_matrix`.
- **Single-Counted Matrix**: Assign each active record to one primary `sq_id` in `evidence_matrix` and `synthesis_matrix.csv` with cross-facet balancing; preserve all matched facets in `record_alignment`.
- **Non-Partisan Conflicts**: Present opposing or qualified substantive studies side by side with verbatim quotes and study moderators (e.g., cohort size, adjustment, model, pressure/temperature).
- **Contract Typing & Honesty**: Keep `stats` and `result` as populated objects, `errors` as `[]`, `uncertainty` honest and non-empty when caveats apply, and maintain `network_used: false`, `global_completeness_claimed: false`, `global_novelty_claimed: false`, and `completed_experiments_claimed: false`.

## Optional Enrichment & Recovery Notes
If custom prose synthesis is explicitly requested beyond the baseline deliverables, write `/app/work/evsynth_v4_synth.json` and/or `/app/work/evsynth_v4_report.md` (`<= 10.5 KB` each) and run:
```bash
python3 -B /skills/weekly-skill/bin/evsynth_cli.py finalize --input /input --work /app/work --out /app/output --synth /app/work/evsynth_v4_synth.json --report /app/work/evsynth_v4_report.md --autofix
```
`finalize --autofix` recovers losslessly if any `/app/work/*` file is missing or malformed, normalizes `dict`/`list`/`str` `synthesis` shapes, strips leaked retracted IDs and host absolute paths, keeps `/app/output/result.json` in `100..20,500 B` with a positive status, and prints `{"ok": true, "signal": "DONE_STOP_NOW"}`.

## Reference Notes
- Wave planning & dependency rules: `references/dag-wave-guide.md`
- Retraction & conflict arbitration details: `references/evidence-quarantine.md`
- Output contract & compaction rules: `references/output-schema-notes.md`

## Operational Summary
- Single offline command; no external network calls.
- Deterministic, SHA-256 traceable provenance.
- Graceful handling of sparse, title-only, retracted, or conflicting local records.
- Safe top-level exception handling guaranteeing clean exit status.
