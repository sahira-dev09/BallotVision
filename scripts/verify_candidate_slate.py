"""Regression checks for isolated, complete candidate-slate matching."""

from dataclasses import replace

from app.core.candidate_registry import (
    CandidateRegistry,
    CandidateRegistryError,
    RegisteredCandidate,
    load_candidate_registry,
)
from app.services.candidate_match import (
    CandidateNameObservation,
    SlateMatchStatus,
    match_candidate_slate,
)


_TEST_NAMES = ("Test Candidate Alpha", "Test Candidate Beta", "Test Candidate Gamma")


def _records(
    *,
    election_id: str = "TEST-ELECTION-1",
    negeri_code: str = "TEST-STATE",
    dun_code: str = "TEST-DUN-1",
    names: tuple[str, ...] = _TEST_NAMES,
    id_prefix: str = "TEST-CAND",
) -> tuple[RegisteredCandidate, ...]:
    return tuple(
        RegisteredCandidate(
            candidate_id=f"{id_prefix}-{index}",
            election_id=election_id,
            official_name=name,
            negeri_code=negeri_code,
            dun_code=dun_code,
            ballot_position=index,
        )
        for index, name in enumerate(names, start=1)
    )


def _observations(names: tuple[str, ...] = _TEST_NAMES) -> tuple[CandidateNameObservation, ...]:
    return tuple(
        CandidateNameObservation(index, name, 90.0 - index)
        for index, name in enumerate(names, start=1)
    )


def _check_exact_complete_slate() -> None:
    registry = CandidateRegistry(_records())
    observations = _observations(
        ("  TEST CANDIDATE ALPHA ", "Test-Candidate Beta", "Test Candidate Gamma")
    )
    result = match_candidate_slate(observations, registry)
    assert result.status == SlateMatchStatus.MATCHED
    assert result.slate is not None
    assert result.slate.key == ("TEST-ELECTION-1", "TEST-STATE", "TEST-DUN-1")
    assert result.candidate_ids == ("TEST-CAND-1", "TEST-CAND-2", "TEST-CAND-3")
    assert result.match_score == 1.0
    assert result.mean_ocr_confidence == 88.0
    assert all(row.exact_match for row in result.evidence[0].rows)


def _check_incorrect_and_missing_names() -> None:
    registry = CandidateRegistry(_records())
    incorrect = match_candidate_slate(
        _observations(("Test Candidate Alpha", "Test Candidate Delta", "Test Candidate Gamma")),
        registry,
    )
    assert incorrect.status == SlateMatchStatus.UNRESOLVED
    assert incorrect.match_score == 2 / 3
    assert incorrect.candidate_ids == ()

    missing = match_candidate_slate(
        _observations(("Test Candidate Alpha", "", "Test Candidate Gamma")),
        registry,
    )
    assert missing.status == SlateMatchStatus.UNRESOLVED
    assert "could not be read" in missing.reason

    incomplete = match_candidate_slate(_observations(_TEST_NAMES[:2]), registry)
    assert incomplete.status == SlateMatchStatus.UNRESOLVED
    assert "received 2" in incomplete.reason


def _check_duplicate_names_and_incomplete_registry() -> None:
    duplicate_observation = match_candidate_slate(
        _observations(("Test Candidate Alpha", "Test Candidate Alpha", "Test Candidate Gamma")),
        CandidateRegistry(_records()),
    )
    assert duplicate_observation.status == SlateMatchStatus.UNRESOLVED
    assert "Duplicate candidate names" in duplicate_observation.reason

    duplicate_roster = CandidateRegistry(
        _records(names=("Test Candidate Alpha", "Test Candidate Alpha", "Test Candidate Gamma"))
    )
    duplicate_result = match_candidate_slate(_observations(), duplicate_roster)
    assert duplicate_result.status == SlateMatchStatus.UNRESOLVED
    assert duplicate_result.evidence[0].issue == "Registered slate contains duplicate official names."

    short_roster = CandidateRegistry(_records(names=_TEST_NAMES[:2]))
    short_result = match_candidate_slate(_observations(), short_roster)
    assert short_result.status == SlateMatchStatus.UNRESOLVED
    assert "contains 2 rows" in short_result.evidence[0].issue

    nonsequential = CandidateRegistry(
        tuple(replace(record, ballot_position=record.ballot_position + 1) for record in _records())
    )
    position_result = match_candidate_slate(_observations(), nonsequential)
    assert position_result.status == SlateMatchStatus.UNRESOLVED
    assert "positions are incomplete" in position_result.evidence[0].issue


def _check_ambiguous_and_mixed_slates() -> None:
    same_slate_in_two_duns = CandidateRegistry(
        _records(dun_code="TEST-DUN-1", id_prefix="TEST-DUN1")
        + _records(dun_code="TEST-DUN-2", id_prefix="TEST-DUN2")
    )
    ambiguous_dun = match_candidate_slate(_observations(), same_slate_in_two_duns)
    assert ambiguous_dun.status == SlateMatchStatus.AMBIGUOUS
    assert ambiguous_dun.slate is None
    assert len(ambiguous_dun.matching_slate_keys) == 2

    same_slate_in_two_elections = CandidateRegistry(
        _records(election_id="TEST-ELECTION-1", id_prefix="TEST-E1")
        + _records(election_id="TEST-ELECTION-2", id_prefix="TEST-E2")
    )
    ambiguous_election = match_candidate_slate(_observations(), same_slate_in_two_elections)
    assert ambiguous_election.status == SlateMatchStatus.AMBIGUOUS
    assert len(ambiguous_election.matching_slate_keys) == 2

    mixed_duns = CandidateRegistry(
        _records(names=_TEST_NAMES[:2], dun_code="TEST-DUN-1", id_prefix="TEST-DUN1")
        + _records(
            names=(_TEST_NAMES[2],),
            dun_code="TEST-DUN-2",
            id_prefix="TEST-DUN2",
        )
    )
    mixed_result = match_candidate_slate(_observations(), mixed_duns)
    assert mixed_result.status == SlateMatchStatus.UNRESOLVED
    assert mixed_result.slate is None


def _check_invalid_ids_and_demo_registry() -> None:
    record = {
        "election_id": "TEST-ELECTION-1",
        "official_name": _TEST_NAMES[0],
        "negeri_code": "TEST-STATE",
        "dun_code": "TEST-DUN-1",
        "ballot_position": 1,
    }
    try:
        CandidateRegistry.from_payload(
            {"schema_version": 1, "records": [record]}
        )
    except CandidateRegistryError as exc:
        assert "candidate_id" in str(exc)
    else:
        raise AssertionError("A missing candidate ID must be rejected.")

    try:
        RegisteredCandidate(
            candidate_id=" ",
            election_id="TEST-ELECTION-1",
            official_name=_TEST_NAMES[0],
            negeri_code="TEST-STATE",
            dun_code="TEST-DUN-1",
            ballot_position=1,
        )
    except CandidateRegistryError:
        pass
    else:
        raise AssertionError("A blank candidate ID must be rejected.")

    duplicate_id = _records(id_prefix="TEST-DUP")
    try:
        CandidateRegistry((duplicate_id[0], duplicate_id[0], duplicate_id[2]))
    except CandidateRegistryError as exc:
        assert "must be unique" in str(exc)
    else:
        raise AssertionError("Duplicate candidate IDs must be rejected.")

    registry = load_candidate_registry()
    assert registry.dataset_type == "DEMO"
    assert "not SPR election data" in registry.description
    assert len(registry.records) == 3
    assert all(record.candidate_id.startswith("DEMO-CAND-") for record in registry.records)
    assert {record.election_id for record in registry.records} == {"DEMO-ELECTION-001"}
    assert {record.negeri_code for record in registry.records} == {"DEMO-NEGERI-01"}
    assert {record.dun_code for record in registry.records} == {"DEMO-DUN-01"}
    assert [record.ballot_position for record in registry.records] == [1, 2, 3]

    supervisor_names = (
        "Muhammad Hafidzin bin Mohamad",
        "Muhammad Ruzaiman bin Badrul Zaman",
        "Muhammad Haziq bin Rohaizan",
    )
    result = match_candidate_slate(_observations(supervisor_names), registry)
    assert result.status == SlateMatchStatus.MATCHED
    assert result.slate is not None
    assert result.slate.key == ("DEMO-ELECTION-001", "DEMO-NEGERI-01", "DEMO-DUN-01")
    assert result.candidate_ids == ("DEMO-CAND-001", "DEMO-CAND-002", "DEMO-CAND-003")


def main() -> None:
    _check_exact_complete_slate()
    _check_incorrect_and_missing_names()
    _check_duplicate_names_and_incomplete_registry()
    _check_ambiguous_and_mixed_slates()
    _check_invalid_ids_and_demo_registry()
    print("candidate slate checks ok")


if __name__ == "__main__":
    main()
