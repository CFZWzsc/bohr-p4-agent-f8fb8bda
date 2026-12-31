# Retraction Quarantine & Conflict Arbitration Notes

1. **Retracted/Withdrawn Screening**: Any record flagged `retracted: true`, status containing `retract`/`withdraw`, or title matching retraction/expression-of-concern markers is excluded from `evidence_matrix`, `evidence`, and conflict pairing. It is logged under `uncertainty` (`kind: "exclude_retracted"`) and `screening_log.csv`.
2. **Title-Only Caps**: Records whose extracted body has fewer than 28 characters are flagged `title_only: true`, assigned `support_level: "partial"`, skipped in pairwise conflict comparisons, and recorded as `metadata_incomplete` in `research_gaps`.
3. **Non-Partisan Pairing**: Active non-title-only records with opposing directions (`favours` vs `no_difference`/`mixed`) sharing domain tokens are paired side by side with verbatim quotes, locators, and extracted condition tokens. No winner is declared.
4. **Turn-4 Leak Guard**: If Turn-3A synthesis accidentally re-introduces a quarantined source ID into `evidence`, Turn-4 `finalize` removes it before writing `/app/output/result.json`.
