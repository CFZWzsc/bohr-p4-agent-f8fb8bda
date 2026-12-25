# DAG Facet Decomposition & Kahn Wave Methodology (`agent-f8fb8bda`)

## 1. Grounded Sub-Question Facet Selection
Decompose the primary research question only along facets genuinely evidenced in the question statement or local corpus:
1. `scope_and_system` (`SQ1`, root, `depends_on: []`): Target material, clinical population, biological model, or computational system plus boundary parameters.
2. `mechanistic_pathway` (`depends_on: ["SQ1"]`): Physical, chemical, biological, or algorithmic mechanisms governing observed behaviour.
3. `experimental_protocol` (`depends_on: ["SQ1"]`): Synthesis conditions, assay designs, trial structures, measurement instruments, or evaluation benchmarks.
4. `comparative_performance` (`depends_on: ["SQ1", "SQ3"]`): Head-to-head comparisons against baseline/control systems, trade-offs, and sensitivity to operating regimes.
5. `quantitative_outcomes` (`depends_on: ["SQ1", "SQ3"]`): Primary effect sizes, statistical significance, yield/stability/safety metrics, and failure limits.
6. `temporal_maturity` (`depends_on: ["SQ1"]`): Chronological evidence progression, follow-up horizons, and replication across publication years.

## 2. Kahn Topological Layering & Stop Conditions
- Construct an acyclic dependency graph (`depends_on`) verified by Kahn's algorithm; emit `retrieval_plan.execution_stages` grouped by wave depth (`stage: 0` roots, `stage: 1` parallel children, `stage: 2` synthesis/comparison nodes).
- Pair every sub-question with `query_terms` extracted from domain vocabulary and an explicit `stop_condition` (e.g., saturate all non-retracted local files matching facet terms and verify zero missed standalone files in `provenance.json`).
- Never fabricate facets or future-phase sub-questions ungrounded in `/input`.
