"""Artifact matrix builders, <=6 KB work chunk emitter, and host-path sanitizer."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from evsynth.claim_arbiter import ModerationResult, SubQuestionNode, WavePlan
from evsynth.corpus_ledger import LedgerBundle

HOST_WIN_PATH_RE = re.compile(r"\b[A-Za-z]:\\(?:[^\\/:*?\"<>|\r\n]+\\)*[^\\/:*?\"<>|\r\n]*")
HOST_POSIX_MOUNT_RE = re.compile(r"(?:/[a-zA-Z]_xneon_scratch[^\s\"']*)")
CHUNK_BYTE_CAP = 5600


def sanitize_host_paths(value: Any) -> Any:
    """Recursively strip Windows/host scratch absolute paths from emitted artifacts."""
    match value:
        case str() as s:
            cleaned = HOST_WIN_PATH_RE.sub("[local_path]", s)
            cleaned = HOST_POSIX_MOUNT_RE.sub("[local_scratch]", cleaned)
            return cleaned
        case list() as seq:
            return [sanitize_host_paths(item) for item in seq]
        case dict() as mapping:
            return {str(k): sanitize_host_paths(v) for k, v in mapping.items()}
        case _:
            return value


def emit_csv_artifacts(
    out_dir: Path,
    bundle: LedgerBundle,
    mod: ModerationResult,
) -> dict[str, str]:
    """Write synthesis_matrix.csv, screening_log.csv, and provenance.json under out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    syn_csv = out_dir / "synthesis_matrix.csv"
    with syn_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["sq_id", "source_id", "source_file", "year", "doi", "direction", "support_level", "conditions", "locator", "quote"],
        )
        writer.writeheader()
        for row in mod.evidence_matrix:
            writer.writerow({
                "sq_id": row["sq_id"],
                "source_id": row["source_id"],
                "source_file": row["source_file"],
                "year": row["year"],
                "doi": row["doi"],
                "direction": row["direction"],
                "support_level": row["support_level"],
                "conditions": "; ".join(row.get("conditions") or []),
                "locator": row["locator"],
                "quote": row["quote"],
            })

    scr_csv = out_dir / "screening_log.csv"
    with scr_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["source_id", "decision", "support_level", "primary_sq", "reason"],
        )
        writer.writeheader()
        for row in mod.screening_rows:
            writer.writerow(row)

    has_pdf = any(p.kind == "pdf" for p in bundle.provenance)
    prov_json = out_dir / "provenance.json"
    prov_payload = sanitize_host_paths({
        "case_id": bundle.case_id,
        "network_used": False,
        "pdf_backend": bundle.env.pdf_backend if has_pdf else "none",
        "env_yaml_files": list(bundle.env.yaml_names),
        "env_snapshot_redacted": list(bundle.env.redacted_lines[:20]),
        "inputs": [
            {
                "file": p.relative_name,
                "size_bytes": p.size_bytes,
                "sha256": p.sha256,
                "kind": p.kind,
            }
            for p in bundle.provenance
        ],
    })
    prov_json.write_text(json.dumps(prov_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "synthesis_matrix": "synthesis_matrix.csv",
        "screening_log": "screening_log.csv",
        "provenance": "provenance.json",
    }


def _trim_bytes(text: str, cap: int = CHUNK_BYTE_CAP) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= cap:
        return text
    clipped = raw[: cap - 24].decode("utf-8", errors="ignore").rstrip()
    return clipped + "\n... [truncated]"


def emit_work_chunks(
    work_dir: Path,
    bundle: LedgerBundle,
    nodes: tuple[SubQuestionNode, ...],
    plan: WavePlan,
    mod: ModerationResult,
) -> list[str]:
    """Emit <=6 KB evsynth_v4_brief.md and <=6 KB evsynth_v4_chunk_NN.json slices."""
    work_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    # 1. Compact human/LLM-readable brief (<= 5.6 KB)
    brief_lines: list[str] = [
        f"# Evidence Synthesis Brief ({bundle.case_id})",
        "",
        "- Network Used: `false` (offline local sources only)",
        f"- Total Records: `{len(bundle.units)}` | Active: `{len(mod.active_units)}` | Quarantined Retracted: `{len(mod.quarantined)}`",
        f"- DAG Nodes: `{len(nodes)}` | Kahn Stages: `{len(plan.stages)}` | Conflicts Paired: `{len(mod.conflicts)}`",
        "",
        "## Sub-Question DAG",
    ]
    for n in nodes:
        deps = ",".join(n.depends_on) if n.depends_on else "root"
        brief_lines.append(f"- `{n.sq_id}` [{n.facet}] (deps: {deps}): {n.description[:140]}")

    brief_lines.extend(["", "## Active Evidence Anchors (Verbatim Quotes)"])
    for row in mod.evidence_matrix:
        cond = ", ".join(row.get("conditions") or []) or "none"
        brief_lines.append(
            f"- **{row['source_id']}** -> `{row['sq_id']}` | dir=`{row['direction']}` | "
            f"support=`{row['support_level']}` | cond=[{cond}] | loc=`{row['locator']}`"
        )
        brief_lines.append(f"  > {row['quote']}")

    if mod.quarantined:
        brief_lines.extend(["", "## Quarantined Retracted Sources (DO NOT CITE)"])
        for q in mod.quarantined:
            brief_lines.append(f"- `{q['source_id']}` ({q['source_file']}): {q['reason']}")

    if mod.conflicts:
        brief_lines.extend(["", "## Non-Partisan Conflict Pairs"])
        for c in mod.conflicts:
            brief_lines.append(f"- `{c.pair[0]}` vs `{c.pair[1]}`: {c.moderator_explanation}")

    if mod.research_gaps:
        brief_lines.extend(["", "## Batch-Internal Gaps"])
        for g in mod.research_gaps:
            brief_lines.append(f"- `{g.gap_type}` ({g.sq_id}, `{g.scope}`): {g.basis}")

    brief_path = work_dir / "evsynth_v4_brief.md"
    brief_text = _trim_bytes(sanitize_host_paths("\n".join(brief_lines) + "\n"), CHUNK_BYTE_CAP)
    brief_path.write_text(brief_text, encoding="utf-8")
    written.append(brief_path.name)

    # 2. Chunked JSON slices (each <= 5.6 KB)
    items = [sanitize_host_paths(r) for r in mod.evidence_matrix]
    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for item in items:
        candidate = current + [item]
        encoded = json.dumps({"case_id": bundle.case_id, "records": candidate}, ensure_ascii=False).encode("utf-8")
        if current and len(encoded) > CHUNK_BYTE_CAP:
            chunks.append(current)
            current = [item]
        else:
            current = candidate
    if current or not chunks:
        chunks.append(current)

    for idx, bucket in enumerate(chunks, start=1):
        cname = f"evsynth_v4_chunk_{idx:02d}.json"
        cp = work_dir / cname
        payload = {"chunk_index": idx, "chunk_total": len(chunks), "case_id": bundle.case_id, "records": bucket}
        cp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append(cname)

    return written


def render_draft_report(
    bundle: LedgerBundle,
    nodes: tuple[SubQuestionNode, ...],
    plan: WavePlan,
    mod: ModerationResult,
) -> str:
    """Build deterministic draft research_report.md before Turn-3B LLM enrichment."""
    lines = [
        f"# Deep Research Evidence Synthesis Report — {bundle.case_id}",
        "",
        "## 1. Scope & Offline Boundary",
        "- Retrieval mode: offline local corpus only (`network_used: false`).",
        "- Global completeness claimed: `false`; global novelty claimed: `false`; completed experiments claimed: `false`.",
        f"- Records ingested: {len(bundle.units)} ({len(mod.active_units)} active, {len(mod.quarantined)} quarantined retracted).",
        "",
        "## 2. Sub-Question DAG & Kahn Execution Waves",
    ]
    for st in plan.stages:
        lines.append(f"- Stage {st['stage']}: {', '.join(st['parallel_subquestions'])}")
    lines.append("")
    for n in nodes:
        lines.append(f"- **{n.sq_id}** (`{n.facet}`): {n.description} — Stop: {n.stop_condition}")

    lines.extend(["", "## 3. Single-Counted Evidence Matrix"])
    for row in mod.evidence_matrix:
        lines.append(
            f"- **{row['source_id']}** ({row['sq_id']}, {row['direction']}, support={row['support_level']}, loc=`{row['locator']}`): \"{row['quote']}\""
        )

    lines.extend(["", "## 4. Non-Partisan Conflict Moderation"])
    if mod.conflicts:
        for c in mod.conflicts:
            lines.append(f"- **{c.pair[0]} vs {c.pair[1]}**: {c.moderator_explanation}")
    else:
        lines.append("- No opposing-direction non-title-only conflict pairs detected in this local batch.")

    lines.extend(["", "## 5. Retraction Quarantine & Batch-Internal Gaps"])
    for q in mod.quarantined:
        lines.append(f"- Quarantined `{q['source_id']}`: {q['reason']}")
    for g in mod.research_gaps:
        lines.append(f"- Gap `{g.gap_type}` on `{g.sq_id}` (`{g.scope}`): {g.basis}")

    return sanitize_host_paths("\n".join(lines) + "\n")
