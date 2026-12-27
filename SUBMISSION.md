## 好任务

This Skill addresses a recurring research-engineering problem: turning a complex, multi-facet research question into a dependency-ordered, auditable evidence synthesis that is reproducible offline and contract-locked to a machine-readable deliverable. It is applicable to literature screening, technical landscape reviews, policy or standards comparison, and any batch of heterogeneous source material where claims must be traceable to verbatim spans rather than paraphrased assertions.

Typical inputs are `/input/case.json` (carrying `case_id`, `output_contract`, and optionally embedded `records[]`), `/input/task.md`, and standalone material files under `/input` in JSON, CSV, TSV, MD, TXT, or PDF form. Expected deliverables are `/app/output/result.json` matching every top-level key required by `output_contract`, plus the companion artifacts `research_report.md`, `synthesis_matrix.csv`, `screening_log.csv`, and `provenance.json`.

The task matters because research outputs are usually unverifiable prose. Here the decomposition, retrieval order, evidence alignment, retraction handling, and conflict audit are all explicit structures that can be validated mechanically, so a downstream consumer can re-check every conclusion against the original source text.

Explicit non-goals: the Skill performs no network retrieval and never claims domain-wide literature completeness; it does not rank or endorse competing sources; it does not invent facets, sources, or quotes absent from the inputs; and it does not substitute for human methodological review where the batch lacks the evidence to support a claim.

## 好作品

`SKILL.md` defines the contract and the operating discipline: the required root keys, the allowed `status` literals (`success`, `partial`, `insufficient_input`, `failed`), the byte budget for `result.json`, and the mandatory ordering of steps. The Python scripts carry the execution: `scripts/draft_flow.py` produces the complete initial `result.json` and companion artifacts in one pass; `scripts/inspect_ctx.py` builds the audit context and provides the `check` subcommand that gates delivery; `scripts/launcher_stage.py` runs an optional baseline comparison confined to `/app/work`. The `rules` directory holds the judgment rules the scripts apply — facet decomposition, primary-sub-question assignment, retraction quarantine, and neutral conflict pairing — so policy stays declarative and separate from code.

Main pipeline stages: (1) parse `case.json` and capture `case_id` and `output_contract`; (2) decompose the question into a sub-question DAG with `depends_on`, `query_terms`, and `stop_condition`, then topologically sort into `execution_stages`; (3) align every source to facets with verbatim quotes and locators in `record_alignment`, assigning each source a single primary sub-question in `evidence_matrix` to prevent double weighting; (4) quarantine `retracted` records into `uncertainty`; (5) audit opposite-direction pairs pairwise without taking sides; (6) emit `research_gaps` bounded to the batch; (7) serialize compactly and self-check.

Exact invocations:

```bash
python3 -B /skills/weekly-skill/scripts/draft_flow.py --case /input/case.json --input /input --out /app/output/result.json --work /app/work
python3 -B /skills/weekly-skill/scripts/inspect_ctx.py --input /input --work /app/work --out /app/work/audit_context.json
python3 -B /skills/weekly-skill/scripts/inspect_ctx.py check --result /app/output/result.json --input /input
python3 -B /skills/weekly-skill/scripts/launcher_stage.py --case /input/case.json --out /app/work/baseline_result.json --work /app/work
```

Runtime distinguishes three failure classes explicitly. Missing materials — no research question, no readable records — yield `status="insufficient_input"` with no fabricated conclusions. Insufficient evidence — fewer than two valid records, or heavy retraction exclusion — yields `status="partial"` while still emitting a complete, contract-valid file. Execution failure is recorded in `errors` with `status="failed"`, and the check gate refuses delivery until each listed error is fixed and the check reports `"ok": true`.

## 好效果

Quality is enforced by mechanical controls rather than assertion. The check gate validates that every key named in `output_contract` is present and non-empty, that `case_id` matches `/input/case.json`, and that `status` is one of the four allowed literals; it never permits dropping a required key or using a disallowed status to save space. Every `quote` in `evidence`, `evidence_matrix`, and `conflicts` is verified verbatim against the corresponding source text together with its `locator`, so paraphrased or invented spans fail the gate. Title-only matches are capped at `support_level: "partial"`, and retracted records are confirmed absent from supporting evidence and present in `uncertainty`.

Serialization uses `json.dump(..., ensure_ascii=False, separators=(',', ':'))` in UTF-8, keeping `result.json` compact and strictly within the 20500-byte target and the 22528-byte hard ceiling. All scripts run deterministically offline on the Python standard library with no network access, and `network_used: false` is declared wherever it applies. When a stage cannot complete, the package degrades gracefully to an honest `partial` or `insufficient_input` deliverable instead of failing silently or emitting an incomplete file.

Verification is local and reproducible: replaying the producing command on the provided sample inputs regenerates the same structures, and the contract self-check runs against those inputs to confirm schema conformance, enum validity, and quote fidelity before any deliverable is accepted.
