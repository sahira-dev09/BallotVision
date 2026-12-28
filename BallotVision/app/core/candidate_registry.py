"""Structured access to candidate records, separate from the legacy demo roster."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from app.core.utils import bundled_data_path


REGISTRY_SCHEMA_VERSION = 1


class CandidateRegistryError(ValueError):
    """Raised when candidate registry data is incomplete or inconsistent."""


@dataclass(frozen=True)
class RegisteredCandidate:
    candidate_id: str
    election_id: str
    official_name: str
    negeri_code: str
    dun_code: str
    ballot_position: int
    party: str = "Unknown"

    def __post_init__(self) -> None:
        for field_name in (
            "candidate_id",
            "election_id",
            "official_name",
            "negeri_code",
            "dun_code",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise CandidateRegistryError(f"{field_name} must be a non-empty, trimmed string.")
        if isinstance(self.ballot_position, bool) or not isinstance(self.ballot_position, int):
            raise CandidateRegistryError("ballot_position must be a positive integer.")
        if self.ballot_position < 1:
            raise CandidateRegistryError("ballot_position must be a positive integer.")

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> RegisteredCandidate:
        required = (
            "candidate_id",
            "election_id",
            "official_name",
            "negeri_code",
            "dun_code",
            "ballot_position",
        )
        missing = [field for field in required if field not in value]
        if missing:
            raise CandidateRegistryError(
                "Candidate record is missing required fields: " + ", ".join(missing) + "."
            )
        return cls(
            **{field: value[field] for field in required},
            party=value.get("party", "Unknown")
        )

@dataclass(frozen=True)
class CandidateSlate:
    election_id: str
    negeri_code: str
    dun_code: str
    candidates: tuple[RegisteredCandidate, ...]

    @property
    def key(self) -> tuple[str, str, str]:
        return self.election_id, self.negeri_code, self.dun_code


@dataclass(frozen=True)
class CandidateRegistry:
    records: tuple[RegisteredCandidate, ...]
    dataset_type: str = "unspecified"
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.dataset_type, str) or not self.dataset_type.strip():
            raise CandidateRegistryError("dataset_type must be a non-empty string.")
        if not isinstance(self.description, str):
            raise CandidateRegistryError("description must be a string.")
        if any(not isinstance(record, RegisteredCandidate) for record in self.records):
            raise CandidateRegistryError("Registry records must be RegisteredCandidate values.")
        candidate_ids = [record.candidate_id for record in self.records]
        if len(set(candidate_ids)) != len(candidate_ids):
            raise CandidateRegistryError("candidate_id values must be unique in the registry.")

    @classmethod
    def from_payload(cls, payload: object) -> CandidateRegistry:
        if not isinstance(payload, dict):
            raise CandidateRegistryError("Candidate registry must be a JSON object.")
        if payload.get("schema_version") != REGISTRY_SCHEMA_VERSION:
            raise CandidateRegistryError(
                f"Unsupported candidate registry schema_version: {payload.get('schema_version')!r}."
            )
        raw_records = payload.get("records")
        if not isinstance(raw_records, list):
            raise CandidateRegistryError("Candidate registry records must be a list.")
        dataset_type = payload.get("dataset_type", "unspecified")
        description = payload.get("description", "")
        if not isinstance(dataset_type, str) or not dataset_type.strip():
            raise CandidateRegistryError("Candidate registry dataset_type must be a non-empty string.")
        if not isinstance(description, str):
            raise CandidateRegistryError("Candidate registry description must be a string.")
        records: list[RegisteredCandidate] = []
        for index, record in enumerate(raw_records):
            if not isinstance(record, dict):
                raise CandidateRegistryError(f"Candidate record {index} must be a JSON object.")
            try:
                records.append(RegisteredCandidate.from_mapping(record))
            except CandidateRegistryError as exc:
                raise CandidateRegistryError(f"Candidate record {index}: {exc}") from exc
        return cls(tuple(records), dataset_type=dataset_type, description=description)

    def slates(self) -> tuple[CandidateSlate, ...]:
        groups: dict[tuple[str, str, str], list[RegisteredCandidate]] = {}
        for record in self.records:
            groups.setdefault(
                (record.election_id, record.negeri_code, record.dun_code), []
            ).append(record)
        return tuple(
            CandidateSlate(
                election_id=key[0],
                negeri_code=key[1],
                dun_code=key[2],
                candidates=tuple(sorted(records, key=lambda item: item.ballot_position)),
            )
            for key, records in sorted(groups.items())
        )


def load_candidate_registry(path: str | Path | None = None) -> CandidateRegistry:
    """Load candidate records, preserving whether the source is official or demo-only."""
    registry_path = Path(path) if path is not None else bundled_data_path("election_candidates.json")
    try:
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CandidateRegistryError(f"Could not read candidate registry at {registry_path}.") from exc
    except json.JSONDecodeError as exc:
        raise CandidateRegistryError(f"Candidate registry at {registry_path} is not valid JSON.") from exc
    return CandidateRegistry.from_payload(payload)
