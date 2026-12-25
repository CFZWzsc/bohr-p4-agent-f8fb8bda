"""Modular deep-research orchestration core for agent-f8fb8bda (ppg_champ)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

PACKAGE_TAG = "ppg-deep-research-dag/2.0"


@dataclass(frozen=True)
class SourceRecord:
    source_id: str
    origin_file: str
    title: str
    abstract: str
    full_text: str
    year: int | None
    doi: str | None
    venue: str
    retracted: bool
    retraction_note: str
    title_only: bool
    verbatim_pool: str
    sha256: str


@dataclass(frozen=True)
class FacetTask:
    sq_id: str
    facet: str
    prompt: str
    depends_on: list[str]
    keywords: list[str]
    stop_rule: str


@dataclass
class AlignmentOutcome:
    source_id: str
    origin_file: str
    primary_sq: str
    matched_sqs: list[str]
    direction: str
    support_level: str
    locator: str
    quote: str
    score_by_sq: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ConflictEntry:
    pair: list[str]
    shared_terms: list[str]
    source_a: dict[str, Any]
    source_b: dict[str, Any]
    moderator_note: str
