# Retraction Quarantine, Weighting & Non-Partisan Conflict Protocol

## 1. Zero-Leak Retraction Quarantine
- Screen every record across structured metadata (`retracted: true`, `status: "retracted"`) and title/abstract markers (`retracted`, `retraction notice`, `withdrawn by publisher`, `expression of concern`, `已撤稿`, `撤回声明`).
- Log quarantined items in BOTH `screening_log.csv` (`status="quarantined_retracted"`) and `result.json -> uncertainty` (`kind="exclude_retracted"`).
- **Hard Invariant**: A quarantined `source_id` MUST NEVER appear in `evidence_matrix`, `synthesis_matrix.csv`, `conflicts`, or `evidence`.

## 2. Primary-Facet Single Counting & Title-Only Cap
- Keep multi-facet overlap visible in `record_alignment.matched_sqs`, while assigning each active record to exactly ONE `primary_sq` in `evidence_matrix` to avoid inflating evidence counts.
- Records with empty `abstract` and `< 80` characters of `full_text` are flagged `title_only: true`, capped at `support_level: "partial"`, and strictly excluded from pairwise conflict counts (`skipped_title_only_pairs`).

## 3. Non-Partisan Quantitative Conflict Moderation
- Pair two non-retracted, non-title-only studies when one reports positive/favourable direction (`favours`) and the other reports null, negative, or mixed direction (`no_difference` / `mixed`) over shared domain tokens.
- Present both studies side by side with exact verbatim quotes, file/section locators, and extracted experimental moderators (temperature, pressure, dosage, duration, sample size `n`, p-value/CI/effect metric, comparator).
- Never adjudicate a winner or claim one paper is "correct"; report exact `conflict_audit` counters (`pairs_compared`, `opposite_direction_pairs`, `skipped_title_only_pairs`, `conflicts_reported`).
