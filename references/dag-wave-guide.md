# DAG Wave Planning Guide

Sub-questions are modeled as frozen `SubQuestionNode` records containing `sq_id`, `facet`, `description`, `depends_on`, `query_terms`, and `stop_condition`.

1. Explicit `sub_questions` inside `/input/case.json` take precedence when provided as a non-empty list of dicts or strings.
2. Otherwise, the planner synthesizes three acyclic facets:
   - `SQ1` (`scope_and_effect`): primary effect direction and baseline scope (root).
   - `SQ2` (`operating_moderators`): quantitative conditions, pressure/temperature/dosage, and sample-size anchors (depends on `SQ1`).
   - `SQ3` (`conflict_and_boundaries`): opposing-direction pairing, retraction audit, and batch-internal gaps (depends on `SQ1`, `SQ2`).
3. Kahn's topological sort groups independent nodes into parallel `execution_stages` under `network_used: false`.
