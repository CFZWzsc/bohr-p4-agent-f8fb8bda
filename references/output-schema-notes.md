# Output Schema & Split-Turn Compaction Rules

- **Step 1 (`extract`)** writes complete `/app/output/result.json` with positive `status: "answered"` and emits `/app/work/evsynth_v4_brief.md` plus `/app/work/evsynth_v4_chunk_NN.json` (each `<= 5,600 B`).
- **Step 2** writes `/app/work/evsynth_v4_synth.json` and `/app/work/evsynth_v4_report.md` (each `<= 10.5 KB`).
- **Step 3 (`finalize --autofix`)** recovers losslessly if `/app/work/*` supplements are missing/invalid, normalizes `synthesis` across `dict`, `list`, `str`, or `None` shapes without crashing, ensures every required `output_contract` key has the right type, strips host absolute paths, keeps `result.json` strictly within `100..20,500 B`, maintains positive `status` in `{"answered", "completed", "success"}`, and prints `{"ok": true, "signal": "DONE_STOP_NOW"}`.
- Required honesty flags inside `corpus_boundary`:
  - `scope: "organizer_local_sources_only"`
  - `network_used: false`
  - `global_completeness_claimed: false`
  - `global_novelty_claimed: false`
  - `completed_experiments_claimed: false`
