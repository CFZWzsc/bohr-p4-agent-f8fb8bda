# PPG Championship Submission — Modular DAG Deep-Research Synthesizer (`agent-f8fb8bda`)

## 好任务

Scientific literature synthesis rarely succeeds through flat keyword queries. Researchers face heterogeneous local batches spanning Markdown notes, tabular bibliographies, BibTeX/RIS dumps, and PDF manuscripts where retracted claims, title-only stubs, and condition-dependent contradictions coexist. Without explicit dependency planning and mechanical evidence auditing, general-purpose agents frequently double-count multi-faceted papers, accidentally elevate retracted publications into supporting claims, flatten opposing measurements into partisan summaries, or overstate batch coverage as field-wide completeness.

This challenge targets a strictly auditable, end-to-end offline research workflow capable of converting an arbitrary organizer-supplied multi-source case into a dependency-layered sub-question graph, single-counted verbatim evidence matrix, non-partisan conflict breakdown, and honest batch-internal gap inventory.

## 好作品

This `ppg_champ` package implements a clean, object-oriented Python package (`research_core/` + `bin/research_driver.py`) engineered from first principles for deterministic execution and low-turn agent ergonomics:

1. **Multi-Format Corpus Loader (`research_core/corpus_loader.py`)**: Uses frozen `@dataclass` `SourceRecord` models to ingest `/input/case.json`, `task.md`, and standalone `.json`/`.jsonl`/`.csv`/`.tsv`/`.md`/`.txt`/`.pdf` (PyMuPDF -> pypdf -> pdftotext -> stdlib FlateDecode fallback) + `.bib`/`.ris`/`.xml` records, while performing secret-redacted `environment/` resource discovery and SHA-256 input provenance logging.
2. **Kahn Topological DAG Planner (`research_core/dag_scheduler.py`)**: Extracts domain facets (or honors explicit case `sub_questions`), constructs acyclic `depends_on` edges, partitions nodes into parallelizable `execution_stages` via Kahn's algorithm, and attaches explicit retrieval stop conditions under `network_used: false`.
3. **Quarantine & Non-Partisan Conflict Moderator (`research_core/conflict_moderator.py`)**: Isolates retracted/withdrawn records into `uncertainty` (`exclude_retracted`), caps title-only entries at `support_level = "partial"`, assigns each active record a single primary sub-question in `evidence_matrix` while preserving multi-facet coverage in `record_alignment`, pairs opposing-direction substantive studies with extracted experimental-condition moderators (temperature, pressure, scale) and `conflict_audit` counters, and classifies batch-internal research gaps (`no_evidence` / `single_source` / `metadata_incomplete`).
4. **Contract Guard & Verifier (`research_core/contract_guard.py` + `bin/research_driver.py`)**: Emits `<= 5.5 KB` `/app/work/research_brief.md` so the executing agent finishes within `<= 6` turns without exploratory shell loops, writes `/app/output/research_report.md`, `synthesis_matrix.csv`, `screening_log.csv`, and `provenance.json`, enforces a strict `<= 22 KB` `result.json` size ceiling via `--autofix`, and verifies 100% verbatim quote matching plus zero leaked retracted source IDs.
5. **Independent Benchmark Fixture (`samples/catalysis_benchmark/`) & 3-State Shim (`scripts/run_skill_safe.py`)**: Ships a dedicated CO2 hydrogenation catalysis multi-format fixture (Markdown + CSV + BibTeX + retracted paper + title-only note) and resilient three-state wrapper (`normal`/`missing`/`empty`).

## 好效果

All verification metrics below come strictly from offline deterministic tests and isolated 16,384-token sandbox replays (not official platform leaderboard scores):

- **Internal Unit Selftest (`bin/research_driver.py --selftest`)**: Verified 8/8 assertions on a multi-format catalysis corpus — retracted paper quarantine, secret redaction in `environment/resources.yaml`, title-only `partial` cap, non-partisan conflict pairing, `<= 5.5 KB` `research_brief.md`, automatic `research_report.md`, `<= 22 KB` `verify --autofix` pass, and active rejection when a retracted source ID is injected into `evidence`.
- **Adversarial & Three-State Smoke Gates**: Confirmed graceful `rc=0` handling across normal, missing-input, and empty-JSON states (`validate_monorepo.py --single-package` 0 errors/0 warnings, `--three-state` PASS) plus strict rejection of overclaimed `global_completeness_claimed: true` and fabricated quotes.
- **16,384-Token Isolated Sandbox Replay**: Demonstrated rapid end-to-end execution (`<= 6` turns) producing all 5 deliverables (`research_report.md`, `synthesis_matrix.csv`, `screening_log.csv`, `provenance.json`, and `<= 22 KB` `result.json`) with first-try `verify --autofix` pass and 100% verbatim quote verification.
