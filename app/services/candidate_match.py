"""Compare observed names with the official candidate list.

This does not read marks and does not count votes. A future recogniser can pass
names it actually read. Matching is exact, so an unknown name is never assigned
to a different registered candidate.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum
from statistics import mean
from typing import Sequence

from app.core.candidate_registry import CandidateRegistry, CandidateSlate

NOT_PERFORMED = "not_performed"
CONSISTENT = "consistent"
MISMATCH = "mismatch"
MISMATCH_REASON = (
    "A name on this ballot is not in the registered candidate list. "
    "Manual investigation is required."
)


@dataclass(frozen=True)
class CandidateComparison:
    matched: tuple[str, ...]
    unknown: tuple[str, ...]
    status: str

    @property
    def mismatched(self) -> bool:
        return self.status == MISMATCH


class SlateMatchStatus(str, Enum):
    MATCHED = "matched"
    UNRESOLVED = "unresolved"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class CandidateNameObservation:
    row_position: int
    text: str
    ocr_confidence: float | None = None

    def __post_init__(self) -> None:
        if (
            isinstance(self.row_position, bool)
            or not isinstance(self.row_position, int)
            or self.row_position < 1
        ):
            raise ValueError("row_position must be a positive integer.")
        if not isinstance(self.text, str):
            raise ValueError("Candidate name text must be a string.")
        if self.ocr_confidence is not None:
            if (
                isinstance(self.ocr_confidence, bool)
                or not isinstance(self.ocr_confidence, (int, float))
                or not 0 <= self.ocr_confidence <= 100
            ):
                raise ValueError("ocr_confidence must be between 0 and 100.")


@dataclass(frozen=True)
class CandidateRowEvidence:
    row_position: int
    observed_name: str
    official_name: str
    candidate_id: str
    exact_match: bool


@dataclass(frozen=True)
class CandidateSlateEvidence:
    slate_key: tuple[str, str, str]
    exact_matches: int
    expected_rows: int
    rows: tuple[CandidateRowEvidence, ...]
    issue: str = ""

    @property
    def match_score(self) -> float:
        return self.exact_matches / self.expected_rows if self.expected_rows else 0.0


@dataclass(frozen=True)
class CandidateSlateMatch:
    """match_score is an exact-row ratio, not a calibrated probability."""

    status: SlateMatchStatus
    slate: CandidateSlate | None
    candidate_ids: tuple[str, ...]
    matching_slate_keys: tuple[tuple[str, str, str], ...]
    match_score: float
    mean_ocr_confidence: float | None
    evidence: tuple[CandidateSlateEvidence, ...]
    reason: str


def normalize_candidate_name(value: str) -> str:
    """Normalize presentation only; never perform fuzzy spelling substitutions."""
    folded = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", folded, flags=re.UNICODE).split())


def match_candidate_slate(
    observations: Sequence[CandidateNameObservation],
    registry: CandidateRegistry,
    *,
    expected_rows: int = 3,
) -> CandidateSlateMatch:
    """Identify a location only from a complete, exact, unique candidate slate."""
    if (
        isinstance(expected_rows, bool)
        or not isinstance(expected_rows, int)
        or expected_rows < 1
    ):
        raise ValueError("expected_rows must be positive.")
    if any(not isinstance(item, CandidateNameObservation) for item in observations):
        raise ValueError("observations must contain CandidateNameObservation values.")
    ordered = tuple(sorted(observations, key=lambda item: item.row_position))
    confidence_values = [
        item.ocr_confidence for item in ordered if item.ocr_confidence is not None
    ]
    mean_confidence = mean(confidence_values) if confidence_values else None
    empty_result = CandidateSlateMatch(
        status=SlateMatchStatus.UNRESOLVED,
        slate=None,
        candidate_ids=(),
        matching_slate_keys=(),
        match_score=0.0,
        mean_ocr_confidence=mean_confidence,
        evidence=(),
        reason="",
    )
    if len(ordered) != expected_rows:
        return _unresolved(
            empty_result,
            f"Expected {expected_rows} candidate rows; received {len(ordered)}.",
        )
    positions = [item.row_position for item in ordered]
    if positions != list(range(1, expected_rows + 1)):
        return _unresolved(empty_result, "Candidate row positions are missing or duplicated.")
    normalized_observed = [normalize_candidate_name(item.text) for item in ordered]
    if any(not name for name in normalized_observed):
        return _unresolved(empty_result, "One or more candidate names could not be read.")
    if len(set(normalized_observed)) != len(normalized_observed):
        return _unresolved(empty_result, "Duplicate candidate names were extracted from the ballot.")
    if not registry.records:
        return _unresolved(empty_result, "The registered candidate database is empty.")

    slate_evidence = tuple(
        _score_slate(slate, ordered, normalized_observed, expected_rows)
        for slate in registry.slates()
    )
    complete_matches = [
        evidence
        for evidence in slate_evidence
        if not evidence.issue and evidence.exact_matches == expected_rows
    ]
    if len(complete_matches) > 1:
        return CandidateSlateMatch(
            status=SlateMatchStatus.AMBIGUOUS,
            slate=None,
            candidate_ids=(),
            matching_slate_keys=tuple(item.slate_key for item in complete_matches),
            match_score=1.0,
            mean_ocr_confidence=mean_confidence,
            evidence=tuple(complete_matches),
            reason="The complete slate matches more than one election or constituency.",
        )
    if len(complete_matches) == 1:
        match = complete_matches[0]
        slate = next(item for item in registry.slates() if item.key == match.slate_key)
        return CandidateSlateMatch(
            status=SlateMatchStatus.MATCHED,
            slate=slate,
            candidate_ids=tuple(record.candidate_id for record in slate.candidates),
            matching_slate_keys=(slate.key,),
            match_score=1.0,
            mean_ocr_confidence=mean_confidence,
            evidence=(match,),
            reason="All candidate rows exactly match one registered election slate.",
        )

    best_score = max((item.match_score for item in slate_evidence), default=0.0)
    best_evidence = tuple(
        item for item in slate_evidence if item.match_score == best_score
    )
    reason = (
        "No registered constituency slate exactly matches all candidate rows."
        if best_score
        else "No complete registered candidate slate is available."
    )
    return CandidateSlateMatch(
        status=SlateMatchStatus.UNRESOLVED,
        slate=None,
        candidate_ids=(),
        matching_slate_keys=(),
        match_score=best_score,
        mean_ocr_confidence=mean_confidence,
        evidence=best_evidence,
        reason=reason,
    )


def _score_slate(
    slate: CandidateSlate,
    observations: tuple[CandidateNameObservation, ...],
    normalized_observed: list[str],
    expected_rows: int,
) -> CandidateSlateEvidence:
    candidates = slate.candidates
    if len(candidates) != expected_rows:
        issue = f"Registered slate contains {len(candidates)} rows, expected {expected_rows}."
    elif len({item.ballot_position for item in candidates}) != len(candidates):
        issue = "Registered slate contains duplicate ballot positions."
    elif [item.ballot_position for item in candidates] != list(range(1, expected_rows + 1)):
        issue = "Registered slate ballot positions are incomplete or out of range."
    elif len({normalize_candidate_name(item.official_name) for item in candidates}) != len(candidates):
        issue = "Registered slate contains duplicate official names."
    else:
        issue = ""

    rows: list[CandidateRowEvidence] = []
    exact_matches = 0
    for index, candidate in enumerate(candidates[:expected_rows]):
        exact = normalized_observed[index] == normalize_candidate_name(candidate.official_name)
        exact_matches += int(exact)
        rows.append(
            CandidateRowEvidence(
                row_position=observations[index].row_position,
                observed_name=observations[index].text,
                official_name=candidate.official_name,
                candidate_id=candidate.candidate_id,
                exact_match=exact,
            )
        )
    return CandidateSlateEvidence(
        slate_key=slate.key,
        exact_matches=exact_matches,
        expected_rows=expected_rows,
        rows=tuple(rows),
        issue=issue,
    )


def _unresolved(result: CandidateSlateMatch, reason: str) -> CandidateSlateMatch:
    return CandidateSlateMatch(
        status=result.status,
        slate=None,
        candidate_ids=(),
        matching_slate_keys=(),
        match_score=result.match_score,
        mean_ocr_confidence=result.mean_ocr_confidence,
        evidence=result.evidence,
        reason=reason,
    )


def compare_candidates(observed: list[str] | tuple[str, ...], official: list[str] | tuple[str, ...]) -> CandidateComparison:
    """Exact name comparison. Partial or similar names stay unknown."""
    official_names: dict[str, str] = {}
    for raw in official:
        name = (raw or "").strip()
        if name:
            official_names.setdefault(name.casefold(), name)
    matched: list[str] = []
    unknown: list[str] = []
    seen_matched: set[str] = set()
    seen_unknown: set[str] = set()
    for raw in observed:
        name = (raw or "").strip()
        if not name:
            continue
        hit = official_names.get(name.casefold())
        if hit:
            if hit not in seen_matched:
                matched.append(hit)
                seen_matched.add(hit)
        elif name.casefold() not in seen_unknown:
            unknown.append(name)
            seen_unknown.add(name.casefold())
    if unknown:
        status = MISMATCH
    elif matched:
        status = CONSISTENT
    else:
        status = NOT_PERFORMED
    return CandidateComparison(matched=tuple(matched), unknown=tuple(unknown), status=status)
