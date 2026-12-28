"""
In-memory demonstration data for the UI prototype.

Nothing here is a real election result or an AI prediction.
Pages share one Store so a review or export can update other screens.
"""

from __future__ import annotations

import copy
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from app.core.candidates import DEMO_VOTE_COUNTS, apply_result_status, build_candidate_records
from app.core.constituencies import default_location, dun_applicable, find_state, location_key
from app.core.constants import (
    CANDIDATES,
    DEFAULT_SETTINGS,
    DEMO_BATCH_ID,
    DEMO_ELECTION_NAME,
    USER_NAME,
)
from app.services.candidate_match import MISMATCH_REASON, compare_candidates
from app.core.candidate_registry import load_candidate_registry
from app.services.candidate_match import (
    CandidateNameObservation,
    SlateMatchStatus,
    match_candidate_slate,
)
from app.services.location_match import HIGH
from app.services.mark_recognition import (
    NOT_DETECTED as MARK_NOT_DETECTED,
)
from app.services.mark_recognition import (
    STATUS_UNAVAILABLE,
    MarkResult,
    adjudicate,
)
from app.core.utils import settings_path

DEMO_STATE, DEMO_DUN_CODE, DEMO_DUN_NAME = default_location()
DEMO_LOCATION_KEY = location_key(DEMO_STATE, DEMO_DUN_CODE)


def empty_session(kind: str = "none") -> dict:
    hours = ("08:00", "09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00")
    return {
        "kind": kind,
        "stats": {
            "total_processed": 0,
            "valid": 0,
            "flagged": 0,
            "accuracy": 0.0,
            "rejected": 0,
            "pending_reviews": 0,
        },
        "candidates": build_candidate_records(state_code="â€”", dun_code="â€”"),
        "classification": {"valid": 0, "rejected": 0, "needs_review": 0},
        "activity": [(hour, 0) for hour in hours],
        "batches": [],
        "processing_events": [],
        "ballots": [],
        "flagged": [],
        "counted": [],
        "counted_ballot_ids": [],
        "counted_paths": {},
        "vote_records": [],
        "imported": [],
        "aggregate_demo": None,
    }


def empty_supervisor_demo_session() -> dict:
    registry = load_candidate_registry()
    session = empty_session("supervisor_demo")
    slates = registry.slates()
    if len(slates) != 1:
        raise RuntimeError("The supervisor DEMO registry must contain exactly one slate.")
    slate = slates[0]
    session["candidates"] = [
        {
            "candidate_id": item.candidate_id,
            "candidate_name": item.official_name,
            "name": item.official_name,
            "state_code": item.negeri_code,
            "dun_code": item.dun_code,
            "ballot_position": item.ballot_position,
            "party": item.party,
            "party_name": item.party + " (Demo)",
            "vote_count": 0,
            "votes": 0,
            "dataset_type": registry.dataset_type,
        }
        for item in slate.candidates
    ]
    session.update(
        {
            "election_id": slate.election_id,
            "negeri_code": slate.negeri_code,
            "dun_code": slate.dun_code,
            "dataset_type": registry.dataset_type,
            "aggregate_demo": None,
        }
    )
    return session


def _dt(days_ago: int, hour: int, minute: int) -> datetime:
    base = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
    return base - timedelta(days=days_ago)


def _pending_review_count(ballots: list[dict]) -> int:
    return sum(1 for ballot in ballots if ballot.get("outcome") == "pending")


def build_sample_data() -> dict:
    """Factory values used on first launch and after Clear Demo Data."""
    flagged = [
        {
            "id": "BLT-2041",
            "batch": "BATCH-18",
            "reason": "Faint mark near box edge",
            "confidence": 71,
            "status": "Pending Review",
            "detected": "Rizal Purnama",
            "notes": "",
        },
        {
            "id": "BLT-2048",
            "batch": "BATCH-18",
            "reason": "Possible double mark",
            "confidence": 64,
            "status": "Pending Review",
            "detected": "Amalia Suria",
            "notes": "",
            "location_key": DEMO_LOCATION_KEY,
            "data_kind": "prototype_demo",
        },
        {
            "id": "BLT-2055",
            "batch": "BATCH-19",
            "reason": "Low contrast scan",
            "confidence": 69,
            "status": "Pending Review",
            "detected": "Nora Bentara",
            "notes": "",
            "location_key": DEMO_LOCATION_KEY,
            "data_kind": "prototype_demo",
        },
        {
            "id": "BLT-2062",
            "batch": "BATCH-19",
            "reason": "Mark outside designated box",
            "confidence": 73,
            "status": "Pending Review",
            "detected": "Amalia Suria",
            "notes": "",
            "location_key": DEMO_LOCATION_KEY,
            "data_kind": "prototype_demo",
        },
        {
            "id": "BLT-2070",
            "batch": "BATCH-20",
            "reason": "Ambiguous stroke direction",
            "confidence": 66,
            "status": "Pending Review",
            "detected": "Faizal Ombak",
            "notes": "",
            "location_key": DEMO_LOCATION_KEY,
            "data_kind": "prototype_demo",
        },
        {
            "id": "BLT-2077",
            "batch": "BATCH-20",
            "reason": "Fold line across candidate row",
            "confidence": 62,
            "status": "Pending Review",
            "detected": "Rizal Purnama",
            "notes": "",
        },
        {
            "id": "BLT-1988",
            "batch": "BATCH-017",
            "reason": "Smudge near Nora Bentara",
            "confidence": 74,
            "status": "Reviewed",
            "detected": "Nora Bentara",
            "decision": "Confirm Detected Mark",
            "notes": "Officer confirmed intended mark.",
            "location_key": DEMO_LOCATION_KEY,
            "data_kind": "prototype_demo",
        },
        {
            "id": "BLT-1994",
            "batch": "BATCH-017",
            "reason": "Overvote suspected",
            "confidence": 58,
            "status": "Reviewed",
            "detected": "Amalia Suria",
            "decision": "Mark as Rejected",
            "notes": "Two marks of similar density.",
            "location_key": DEMO_LOCATION_KEY,
            "data_kind": "prototype_demo",
        },
    ]

    audit = [
        {
            "id": "AUD-1001",
            "time": _dt(2, 9, 12),
            "user": "Sahira",
            "action": "Imported ballot images",
            "related": "BATCH-017",
            "type": "Image Import",
            "status": "Completed",
            "detail": "120 PNG files imported for demonstration batch 17.",
        },
        {
            "id": "AUD-1002",
            "time": _dt(2, 9, 18),
            "user": "System",
            "action": "Started processing simulation",
            "related": "BATCH-017",
            "type": "Processing Simulation",
            "status": "Completed",
            "detail": "Simulated classification only. No AI model was used.",
        },
        {
            "id": "AUD-1003",
            "time": _dt(2, 9, 41),
            "user": "System",
            "action": "Flagged ballots for review",
            "related": "BATCH-017",
            "type": "Flagged Ballot",
            "status": "Completed",
            "detail": "8 sample ballots placed in the review queue.",
        },
        {
            "id": "AUD-1004",
            "time": _dt(1, 14, 5),
            "user": "Sahira",
            "action": "Confirmed detected mark",
            "related": "BLT-1988",
            "type": "Review Decision",
            "status": "Completed",
            "detail": "Decision: Confirm Detected Mark for Nora Bentara.",
        },
        {
            "id": "AUD-1005",
            "time": _dt(1, 14, 11),
            "user": "Sahira",
            "action": "Rejected ballot",
            "related": "BLT-1994",
            "type": "Review Decision",
            "status": "Completed",
            "detail": "Decision: Mark as Rejected due to suspected overvote.",
        },
        {
            "id": "AUD-1006",
            "time": _dt(1, 16, 22),
            "user": "Sahira",
            "action": "Imported ballot images",
            "related": "BATCH-18",
            "type": "Image Import",
            "status": "Completed",
            "detail": "86 JPG files imported for demonstration batch 18.",
        },
        {
            "id": "AUD-1007",
            "time": _dt(0, 10, 4),
            "user": "System",
            "action": "Started processing simulation",
            "related": "BATCH-20",
            "type": "Processing Simulation",
            "status": "Completed",
            "detail": "Demo processing mode was enabled.",
        },
        {
            "id": "AUD-1008",
            "time": _dt(0, 11, 30),
            "user": "Sahira",
            "action": "Exported results CSV",
            "related": "RESULTS",
            "type": "CSV Export",
            "status": "Completed",
            "detail": "Simulated results exported. File is not an official return.",
        },
        {
            "id": "AUD-1009",
            "time": _dt(0, 8, 2),
            "user": "System",
            "action": "Recognition engine check",
            "related": "SYSTEM",
            "type": "System Event",
            "status": "Warning",
            "detail": "Recognition engine is not connected in this prototype.",
        },
    ]

    for item in flagged:
        item["location_key"] = DEMO_LOCATION_KEY
        item["data_kind"] = "prototype_demo"
        item["outcome"] = (
            "rejected" if item.get("decision") == "Mark as Rejected" else "pending"
        )
        item["counted"] = False

    valid_votes = sum(DEMO_VOTE_COUNTS.values())
    rejected_votes = 17
    aggregate_candidates = build_candidate_records(
        state_code="JHR",
        dun_code=DEMO_DUN_CODE,
        votes=DEMO_VOTE_COUNTS,
        dataset_type="simulated",
    )
    aggregate_demo = {
        "label": "Illustrative aggregate demonstration statistics; not derived from individual ballot records.",
        "stats": {
            "aggregate_total": valid_votes + rejected_votes,
            "valid": valid_votes,
            "rejected": rejected_votes,
            "accuracy": 98.4,
        },
        "candidates": aggregate_candidates,
        "activity": [
            ("08:00", 180),
            ("09:00", 310),
            ("10:00", 420),
            ("11:00", 390),
            ("12:00", 210),
            ("13:00", 350),
            ("14:00", 410),
            ("15:00", 138),
        ],
    }

    demo_session = empty_session("prototype_demo")
    demo_session.update(
        {
            "stats": {
                "total_processed": 0,
                "valid": 0,
                "flagged": 0,
                "accuracy": 0.0,
                "rejected": 0,
                "pending_reviews": 0,
            },
            "candidates": build_candidate_records(
                state_code="JHR",
                dun_code=DEMO_DUN_CODE,
                dataset_type="simulated",
            ),
            "classification": {"valid": 0, "rejected": 0, "needs_review": 0},
            "activity": copy.deepcopy(aggregate_demo["activity"]),
            "batches": [
                {"id": DEMO_BATCH_ID, "time": "Today, 10:04", "images": 94, "valid": 88, "flagged": 5, "rejected": 1, "status": "Completed"},
                {"id": "BATCH-019", "time": "Today, 09:12", "images": 110, "valid": 104, "flagged": 4, "rejected": 2, "status": "Completed"},
                {"id": "BATCH-018", "time": "Yesterday, 16:22", "images": 86, "valid": 81, "flagged": 4, "rejected": 1, "status": "Completed"},
                {"id": "BATCH-017", "time": "Yesterday, 09:18", "images": 120, "valid": 116, "flagged": 3, "rejected": 1, "status": "Reviewed"},
                {"id": "BATCH-016", "time": "13 Oct 2026", "images": 102, "valid": 99, "flagged": 2, "rejected": 1, "status": "Completed"},
            ],
            "processing_events": [
                {
                    "time": "10:18",
                    "description": "Batch summary generated for officer briefing",
                    "batch": DEMO_BATCH_ID,
                    "status": "Completed",
                },
                {
                    "time": "10:12",
                    "description": "Officer review completed for two sample ballots",
                    "batch": "BATCH-017",
                    "status": "Completed",
                },
                {
                    "time": "10:08",
                    "description": "Unclear ballots flagged for officer verification",
                    "batch": DEMO_BATCH_ID,
                    "status": "Needs Review",
                },
                {
                    "time": "10:06",
                    "description": "Demonstration rules applied â€” not AI classification",
                    "batch": DEMO_BATCH_ID,
                    "status": "Completed",
                },
                {
                    "time": "10:05",
                    "description": "Image processing completed for the imported sample set",
                    "batch": DEMO_BATCH_ID,
                    "status": "Completed",
                },
                {
                    "time": "10:04",
                    "description": "Sample batch imported for this demonstration",
                    "batch": DEMO_BATCH_ID,
                    "status": "Completed",
                },
            ],
            "ballots": list(flagged),
            "flagged": flagged,
            "imported": [],
            "aggregate_demo": aggregate_demo,
        }
    )
    aggregate_demo["batches"] = copy.deepcopy(demo_session["batches"])

    return {
        "location_sessions": {DEMO_LOCATION_KEY: demo_session} if DEMO_LOCATION_KEY else {},
        "supervisor_demo_session": empty_session("supervisor_demo"),
        "active_data_scope": "legacy",
        "stats": copy.deepcopy(demo_session["stats"]),
        "candidates": copy.deepcopy(demo_session["candidates"]),
        "classification": copy.deepcopy(demo_session["classification"]),
        "activity": copy.deepcopy(demo_session["activity"]),
        "batches": copy.deepcopy(demo_session["batches"]),
        "processing_events": copy.deepcopy(demo_session["processing_events"]),
        "ballots": copy.deepcopy(demo_session["ballots"]),
        "election": {
            "name": DEMO_ELECTION_NAME,
            "negeri": DEMO_STATE,
            "dun": f"{DEMO_DUN_CODE} {DEMO_DUN_NAME}",
            "dun_code": DEMO_DUN_CODE,
            "dun_name": DEMO_DUN_NAME,
            "batch": DEMO_BATCH_ID,
            "data_kind": "prototype_demo",
        },
        "flagged": copy.deepcopy(demo_session["flagged"]),
        "aggregate_demo": copy.deepcopy(demo_session["aggregate_demo"]),
        "audit": audit,
        "imported": [],
        "notifications": [
            {
                "title": "Recognition engine",
                "body": "Not connected. This prototype uses simulated processing only.",
                "level": "warning",
            },
            {
                "title": "Review queue",
                "body": "Sample flagged ballots are waiting for officer review.",
                "level": "info",
            },
            {
                "title": "Demo mode",
                "body": "All counts, marks, and decisions are fictional.",
                "level": "info",
            },
        ],
        "settings": copy.deepcopy(DEFAULT_SETTINGS),
        "audit_counter": 1010,
        "ballot_counter": 3001,
    }


BALLOT_READING_FIELDS = (
    "ocr_text",
    "ocr_status",
    "ocr_error",
    "suggested_negeri",
    "suggested_dun_code",
    "suggested_dun_name",
    "match_status",
    "match_reason",
    "confirmed_negeri",
    "confirmed_dun_code",
    "confirmed_dun_name",
    "mark_status",
    "mark_confidence",
    "mark_reason",
    "mark_row_text",
    "mark_diagnosis",
    "ballot_profile",
    "candidate_rows",
    "slate_match_status",
    "slate_match_reason",
    "slate_match_score",
    "slate_matching_keys",
    "identified_election_id",
    "identified_negeri_code",
    "identified_dun_code",
    "identified_dataset_type",
    "profile_score",
    "rotation_degrees",
    "supervisor_marked_row",
    "supervisor_marked_rows",
    "supervisor_candidate_id",
    "supervisor_candidate_name",
    "supervisor_review_required",
    "supervisor_review_reason",
    "physical_demo",
    "physical_ai_evidence",
)

STRUCTURED_BALLOT_READING_FIELDS = {
    "candidate_rows",
    "slate_matching_keys",
    "supervisor_marked_rows",
}


def _blank_reading() -> dict:
    return {field: "" for field in BALLOT_READING_FIELDS}


def _copy_reading(ballot: dict, fields: dict) -> None:
    for field in BALLOT_READING_FIELDS:
        if field in fields:
            value = fields[field]
            if field == "physical_ai_evidence":
                ballot[field] = copy.deepcopy(
                    value if isinstance(value, dict) else {}
                )
            elif field in STRUCTURED_BALLOT_READING_FIELDS:
                ballot[field] = copy.deepcopy(value or [])
            elif isinstance(value, (bool, int, float)):
                ballot[field] = copy.deepcopy(value)
            else:
                ballot[field] = "" if value is None else str(value)


REASON_AWAITING = "Imported image awaiting officer verification."
REASON_LOCATION = "Location could not be verified."
REASON_OCR_FAILED = "OCR processing failed."


def reason_for_reading(reading: dict | None) -> str:
    """Why an imported image is in the officer queue. This is not a mark finding."""
    if not reading:
        return REASON_LOCATION
    if reading.get("ocr_status") == "Failed":
        return REASON_OCR_FAILED
    if reading.get("suggested_negeri") and reading.get("match_status") == HIGH:
        return REASON_AWAITING
    return REASON_LOCATION


class Store(QObject):
    changed = Signal()
    message = Signal(str, str)  # text, level: success | warning | error | info

    def __init__(self) -> None:
        super().__init__()
        self._data = build_sample_data()
        self._data["supervisor_demo_session"] = empty_supervisor_demo_session()
        self._load_settings()
        self._seed_demo_review_decisions()
        self._sync_election_from_settings()

    @property
    def data(self) -> dict:
        return self._data

    def settings(self) -> dict:
        return self._data["settings"]

    def _load_settings(self) -> None:
        path = settings_path()
        if not path.exists():
            return
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            self._data["settings"].update(saved)
        except (OSError, json.JSONDecodeError):
            pass

    def save_settings(self) -> None:
        path = settings_path()
        path.write_text(json.dumps(self._data["settings"], indent=2), encoding="utf-8")
        self.add_audit(
            user="Sahira",
            action="Saved application settings",
            related="SETTINGS",
            event_type="System Event",
            status="Completed",
            detail="Prototype settings written to data/settings.json.",
        )
        self.message.emit("Settings saved for this demonstration.", "success")
        self.changed.emit()

    def reset_settings(self) -> None:
        self._data["settings"] = copy.deepcopy(DEFAULT_SETTINGS)
        path = settings_path()
        if path.exists():
            path.unlink()
        self.message.emit("Settings restored to defaults.", "info")
        self.changed.emit()

    def current_location_key(self) -> str | None:
        election = self._data["election"]
        return location_key(election.get("negeri", ""), election.get("dun_code") or "")

    def _session_for(self, key: str | None) -> dict:
        if not key:
            return empty_session("not_applicable")
        sessions = self._data.setdefault("location_sessions", {})
        if key not in sessions:
            kind = "prototype_demo" if key == DEMO_LOCATION_KEY else "none"
            sessions[key] = empty_session(kind)
        return sessions[key]

    def active_session(self) -> dict:
        if self._data.get("active_data_scope") == "supervisor_demo":
            return self._data["supervisor_demo_session"]
        return self._session_for(self.current_location_key())

    def set_data_scope(self, scope: str) -> bool:
        if scope not in {"legacy", "supervisor_demo"}:
            raise ValueError(f"Unknown ballot data scope: {scope!r}.")
        self._data["active_data_scope"] = scope
        self._publish_session()
        self.changed.emit()
        return True

    def _publish_session(self) -> None:
        supervisor_scope = self._data.get("active_data_scope") == "supervisor_demo"
        key = self.current_location_key()
        session = (
            self._data["supervisor_demo_session"]
            if supervisor_scope
            else self._session_for(key)
        )
        self._data["stats"] = session["stats"]
        self._data["candidates"] = session["candidates"]
        self._data["classification"] = session["classification"]
        self._data["activity"] = session["activity"]
        self._data["batches"] = session["batches"]
        self._data["processing_events"] = session["processing_events"]
        ballots = session.setdefault("ballots", [])
        ballot_ids = {ballot["id"] for ballot in ballots}
        if len(ballot_ids) != len(ballots):
            raise RuntimeError("The ballot ledger contains duplicate ballot IDs.")
        for ballot in [*session.get("flagged", []), *session.get("counted", [])]:
            if ballot["id"] not in ballot_ids:
                ballots.append(ballot)
                ballot_ids.add(ballot["id"])
        self._data["flagged"] = session["flagged"]
        self._data["ballots"] = ballots
        self._data["imported"] = session["imported"]
        self._data["aggregate_demo"] = session.get("aggregate_demo")
        election = self._data["election"]
        if supervisor_scope:
            state_code = session["negeri_code"]
            dun_code = session["dun_code"]
        else:
            state = find_state(election.get("negeri", ""))
            state_code = state["code"] if state else "â€”"
            dun_code = election.get("dun_code") or "â€”"
        if not session.get("candidates"):
            if supervisor_scope:
                session["candidates"] = empty_supervisor_demo_session()["candidates"]
            else:
                session["candidates"] = build_candidate_records(state_code=state_code, dun_code=dun_code)
        for record in session["candidates"]:
            if not supervisor_scope:
                record["state_code"] = state_code
                record["dun_code"] = dun_code
            record["vote_count"] = 0
            record["name"] = record.get("candidate_name", record.get("name", ""))

        vote_records = session.setdefault("vote_records", [])
        vote_ids = [record["ballot_id"] for record in vote_records]
        if len(set(vote_ids)) != len(vote_ids):
            raise RuntimeError("A ballot has more than one vote record.")
        counted_ids = session.setdefault("counted_ballot_ids", [])
        if len(set(counted_ids)) != len(counted_ids) or set(counted_ids) != set(vote_ids):
            raise RuntimeError("Counted ballot IDs and vote records disagree.")
        ballots_by_id = {ballot["id"]: ballot for ballot in ballots}
        for ballot in ballots:
            if "outcome" not in ballot:
                if ballot.get("status") == "Pending Review":
                    ballot["outcome"] = "pending"
                elif ballot.get("decision") == "Mark as Rejected":
                    ballot["outcome"] = "rejected"
                elif ballot.get("counted"):
                    ballot["outcome"] = "valid"
                else:
                    raise RuntimeError(f"Ballot {ballot['id']} has no explicit outcome.")
            if ballot["outcome"] not in {"valid", "rejected", "pending"}:
                raise RuntimeError(f"Ballot {ballot['id']} has an invalid outcome.")
            has_vote_record = ballot["id"] in vote_ids
            if (ballot["outcome"] == "valid") != has_vote_record:
                raise RuntimeError(f"Ballot {ballot['id']} outcome and vote record disagree.")
            if bool(ballot.get("counted")) != has_vote_record:
                raise RuntimeError(f"Ballot {ballot['id']} counted state and vote record disagree.")

        for vote_record in vote_records:
            ballot = ballots_by_id.get(vote_record["ballot_id"])
            if ballot is None or ballot["outcome"] != "valid":
                raise RuntimeError(f"Vote record references an invalid ballot: {vote_record['ballot_id']}.")
            if vote_record.get("dun_code") != dun_code:
                raise RuntimeError(f"Vote record for {ballot['id']} belongs to a different DUN.")
            candidate_id = vote_record.get("candidate_id")
            candidates = [
                candidate for candidate in session["candidates"]
                if candidate.get("candidate_id") == candidate_id
            ]
            if len(candidates) != 1:
                raise RuntimeError(f"Vote record for {ballot['id']} has no unique registered candidate.")
            candidates[0]["vote_count"] += 1
            candidates[0]["votes"] = candidates[0]["vote_count"]

        stats = session["stats"]
        pending = _pending_review_count(ballots)
        stats["valid"] = len(vote_records)
        stats["rejected"] = sum(1 for ballot in ballots if ballot["outcome"] == "rejected")
        stats["pending_reviews"] = pending
        stats["flagged"] = pending
        stats["total_processed"] = len(ballots)

        if supervisor_scope:
            provisional_valid = 0
            provisional_rejected = 0

            for record in session["candidates"]:
                record["provisional_votes"] = 0

            for ballot in ballots:
                if ballot.get("physical_demo") is not True:
                    continue

                if ballot.get("outcome") != "pending":
                    continue

                evidence = ballot.get("physical_ai_evidence") or {}

                if evidence.get("model") != "MobileNetV2 V5":
                    continue

                status = str(evidence.get("status", "")).upper()

                if status == "INVALID":
                    provisional_rejected += 1

                elif status == "VALID":
                    if evidence.get("candidate_matched") is not True:
                        continue

                    matches = [
                        record for record in session["candidates"]
                        if record.get("candidate_id") == evidence.get("candidate_id")
                        and record.get("candidate_name") == evidence.get("candidate_name")
                        and record.get("ballot_position") == evidence.get("selected_row")
                    ]

                    if len(matches) == 1:
                        matches[0]["provisional_votes"] += 1
                        provisional_valid += 1

            stats["provisional_valid"] = provisional_valid
            stats["provisional_rejected"] = provisional_rejected

            verification_pending = 0

            for ballot in ballots:
                if ballot.get("outcome") != "pending":
                    continue

                if ballot.get("physical_demo") is not True:
                    continue

                if ballot.get("decision"):
                    continue

                evidence = ballot.get("physical_ai_evidence") or {}

                if evidence.get("model") != "MobileNetV2 V5":
                    continue

                if evidence.get("status") == "INVALID":
                    verification_pending += 1

                elif evidence.get("status") == "VALID":
                    matches = [
                        candidate
                        for candidate in session["candidates"]
                        if candidate.get("candidate_id") == evidence.get("candidate_id")
                        and candidate.get("candidate_name") == evidence.get("candidate_name")
                        and candidate.get("ballot_position") == evidence.get("selected_row")
                    ]

                    if evidence.get("candidate_matched") is True and len(matches) == 1:
                        verification_pending += 1

            stats["verification_pending"] = verification_pending
            stats["uncertain_pending"] = pending - verification_pending


        session["classification"]["valid"] = stats["valid"]
        session["classification"]["rejected"] = stats["rejected"]
        session["classification"]["needs_review"] = pending
        apply_result_status(
            session["candidates"],
            reviews_outstanding=pending,
            allow_leading=pending == 0 and any(int(item.get("vote_count", 0)) > 0 for item in session["candidates"]),
        )
        self._data["candidates"] = session["candidates"]
        if supervisor_scope:
            return
        if not dun_applicable(election.get("negeri", "")):
            election["data_kind"] = "not_applicable"
            election["batch"] = "â€”"
        elif session["kind"] == "none" and not session["stats"]["total_processed"] and not session["imported"]:
            election["data_kind"] = "none"
            election["batch"] = "â€”"
        elif session["kind"] == "imported_session":
            election["data_kind"] = "imported_session"
            election["batch"] = session["batches"][0]["id"] if session["batches"] else "IMPORTED"
        else:
            election["data_kind"] = session["kind"]
            if session["batches"]:
                election["batch"] = session["batches"][0]["id"]

    def _seed_demo_review_decisions(self) -> None:
        self._publish_session()
        session = self._session_for(DEMO_LOCATION_KEY)
        ballot = next(
            (item for item in session["ballots"] if item["id"] == "BLT-1988"),
            None,
        )
        if ballot is not None:
            candidate = self._candidate_for_confirmed_mark(ballot)
            if candidate is None:
                ballot["status"] = "Pending Review"
                ballot["outcome"] = "pending"
                ballot["counted"] = False
                ballot["reason"] = (
                    "The reviewed candidate or DUN could not be validated; "
                    "the ballot remains pending."
                )
            else:
                ballot["outcome"] = "valid"
                self._count_confirmed_mark(ballot, candidate)
        self._publish_session()

    def _sync_election_from_settings(self) -> None:
        settings = self._data["settings"]
        negeri = settings.get("demo_negeri", DEMO_STATE)
        state = find_state(negeri)
        if state is None:
            negeri, dun_code, dun_name = DEMO_STATE, DEMO_DUN_CODE, DEMO_DUN_NAME
        elif not state.get("dun_applicable"):
            dun_code, dun_name = "", ""
        else:
            dun_code = settings.get("demo_dun_code", DEMO_DUN_CODE)
            seats = {item["code"]: item for item in state.get("constituencies", [])}
            if dun_code not in seats:
                first = state["constituencies"][0]
                dun_code, dun_name = first["code"], first["name"]
            else:
                dun_name = seats[dun_code]["name"]
        self._data["election"] = {
            "name": DEMO_ELECTION_NAME,
            "negeri": negeri,
            "dun": f"{dun_code} {dun_name}".strip(),
            "dun_code": dun_code,
            "dun_name": dun_name,
            "batch": DEMO_BATCH_ID,
            "data_kind": "prototype_demo",
        }
        self._publish_session()

    def set_demo_location(self, negeri: str, dun_code: str = "", dun_name: str = "") -> None:
        state = find_state(negeri)
        if state is None:
            return
        if not state.get("dun_applicable"):
            dun_code, dun_name = "", ""
        else:
            seats = {item["code"]: item for item in state.get("constituencies", [])}
            if dun_code not in seats:
                first = state["constituencies"][0] if state["constituencies"] else {"code": "", "name": ""}
                dun_code, dun_name = first["code"], first["name"]
            else:
                dun_name = seats[dun_code]["name"]
        self._data["settings"]["demo_negeri"] = negeri
        self._data["settings"]["demo_dun_code"] = dun_code
        self._data["settings"]["demo_dun_name"] = dun_name
        self._data["active_data_scope"] = "legacy"
        self._data["election"]["negeri"] = negeri
        self._data["election"]["dun_code"] = dun_code
        self._data["election"]["dun_name"] = dun_name
        self._data["election"]["dun"] = f"{dun_code} {dun_name}".strip()
        self._publish_session()
        self.changed.emit()

    def add_processing_event(self, description: str, batch: str, status: str) -> None:
        event = {
            "time": datetime.now().strftime("%H:%M"),
            "description": description,
            "batch": batch,
            "status": status,
        }
        session = self.active_session()
        session["processing_events"].insert(0, event)
        session["processing_events"] = session["processing_events"][:8]
        self._data["processing_events"] = session["processing_events"]

    def reset_demo_data(self) -> None:
        saved_settings = copy.deepcopy(self._data["settings"])
        self._data = build_sample_data()
        self._data["supervisor_demo_session"] = empty_supervisor_demo_session()
        self._seed_demo_review_decisions()
        self._data["settings"] = saved_settings
        self._sync_election_from_settings()
        self.add_audit(
            user="Sahira",
            action="Cleared demonstration data",
            related="SYSTEM",
            event_type="System Event",
            status="Completed",
            detail="Sample ballots, results, and logs were reset. Not a production wipe.",
        )
        self.message.emit("Demonstration data cleared and sample records restored.", "success")
        self.changed.emit()

    def add_audit(self, user: str, action: str, related: str, event_type: str, status: str, detail: str) -> None:
        self._data["audit_counter"] += 1
        event = {
            "id": f"AUD-{self._data['audit_counter']}",
            "time": datetime.now(),
            "user": user,
            "action": action,
            "related": related,
            "type": event_type,
            "status": status,
            "detail": detail,
            "data_scope": self._data.get("active_data_scope", "legacy"),
        }
        self._data["audit"].insert(0, event)
        self.changed.emit()

    def add_imported(
        self,
        paths: list[str],
        *,
        notify: bool = True,
        scope: str | None = None,
    ) -> None:
        if scope is not None:
            if scope not in {"legacy", "supervisor_demo"}:
                raise ValueError(f"Unknown ballot data scope: {scope!r}.")
            self._data["active_data_scope"] = scope
        session = self.active_session()
        existing = {item["path"] for item in session["imported"]}
        added = 0
        for path in paths:
            path = str(path)
            if path in existing:
                continue
            session["imported"].append(
                {
                    "path": path,
                    "name": Path(path).name,
                    "location_key": (
                        None if self._data.get("active_data_scope") == "supervisor_demo"
                        else self.current_location_key()
                    ),
                    "data_scope": self._data.get("active_data_scope", "legacy"),
                }
            )
            added += 1
        self._data["imported"] = session["imported"]
        if added:
            self.add_audit(
                user="Sahira",
                action="Imported ballot images",
                related="SCAN",
                event_type="Image Import",
                status="Completed",
                detail=f"{added} image file(s) added. Images are for demonstration only.",
            )
            if notify:
                self.message.emit(f"{added} ballot image(s) imported.", "success")
            self.changed.emit()

    def _supervisor_candidate_for_reading(
        self,
        reading: dict,
        *,
        require_ocr_threshold: bool,
    ) -> tuple[dict | None, str]:
        registry = load_candidate_registry()
        rows = reading.get("candidate_rows")
        if not isinstance(rows, list) or len(rows) != 3:
            return None, "The complete three-row candidate slate is unavailable."
        try:
            observations = tuple(
                CandidateNameObservation(
                    row_position=row["row_position"],
                    text=row["text"],
                    ocr_confidence=row.get("confidence"),
                )
                for row in rows
                if isinstance(row, dict)
            )
        except (KeyError, TypeError, ValueError) as exc:
            return None, f"Candidate row evidence is invalid: {exc}"
        if len(observations) != 3:
            return None, "The complete three-row candidate slate is unavailable."
        if require_ocr_threshold and any(
            item.ocr_confidence is None or item.ocr_confidence < 85
            for item in observations
        ):
            return None, "One or more candidate rows are below the OCR confidence threshold."
        if require_ocr_threshold:
            try:
                profile_score = float(reading.get("profile_score") or 0)
            except (TypeError, ValueError):
                return None, "The supervisor ballot layout score is invalid."
            if profile_score < 0.62:
                return None, "The supervisor ballot layout could not be verified confidently."
        matched = match_candidate_slate(observations, registry, expected_rows=3)
        if matched.status != SlateMatchStatus.MATCHED or matched.slate is None:
            return None, matched.reason
        if (
            reading.get("identified_election_id") != matched.slate.election_id
            or reading.get("identified_negeri_code") != matched.slate.negeri_code
            or reading.get("identified_dun_code") != matched.slate.dun_code
        ):
            return None, "Stored constituency evidence does not match the registered candidate slate."
        mark_position = reading.get("supervisor_marked_row")
        mark_positions = reading.get("supervisor_marked_rows")
        if (
            reading.get("mark_status") != "single"
            or isinstance(mark_position, bool)
            or not isinstance(mark_position, int)
            or mark_positions != [mark_position]
        ):
            return None, "Exactly one clear X mark in a designated voting area is required."
        candidate = next(
            (
                item
                for item in matched.slate.candidates
                if item.ballot_position == mark_position
            ),
            None,
        )
        if candidate is None or not candidate.candidate_id.strip():
            return None, "The marked row has no unique registered candidate ID."
        if require_ocr_threshold and (
            reading.get("supervisor_candidate_id") != candidate.candidate_id
            or reading.get("supervisor_candidate_name") != candidate.official_name
        ):
            return None, "The marked candidate does not match the registered candidate for that row."
        return {
            "candidate_id": candidate.candidate_id,
            "candidate_name": candidate.official_name,
            "election_id": matched.slate.election_id,
            "negeri_code": matched.slate.negeri_code,
            "dun_code": matched.slate.dun_code,
            "ballot_position": candidate.ballot_position,
        }, ""

    def queue_physical_demo(self, source_path: str, evidence: dict) -> str:
        """Queue an experimental physical DEMO sample for human review."""

        if not self.settings().get("demo_processing_mode", True):
            return "disabled"

        if not Path(source_path).is_file():
            return "failed"

        if not isinstance(evidence, dict):
            return "failed"

        if evidence.get("model") != "MobileNetV2 V5":
            return "failed"

        reading = {
            "physical_demo": True,
            "physical_ai_evidence": copy.deepcopy(evidence),
            "supervisor_review_required": True,
            "supervisor_review_reason": (
                "Physical DEMO AI prediction requires human verification."
            ),
        }

        return self.complete_supervisor_processing(
            1,
            source_paths=[source_path],
            reading=reading,
        )

    def complete_supervisor_processing(
        self,
        processed_count: int,
        cancelled: bool = False,
        source_paths: list[str] | None = None,
        *,
        notify: bool = True,
        reading: dict | None = None,
    ) -> str:
        if processed_count not in {0, 1}:
            raise ValueError("A supervisor-profile inspection can process exactly one image at a time.")
        self._data["active_data_scope"] = "supervisor_demo"
        session = self._data["supervisor_demo_session"]
        batch_id = f"DEMO-SCAN-{datetime.now().strftime('%H%M%S')}"
        if cancelled:
            self.add_audit(
                user="Sahira",
                action="Cancelled supervisor DEMO processing",
                related=batch_id,
                event_type="Processing Simulation",
                status="Warning",
                detail="DEMO ballot processing was cancelled. No ballot was classified.",
            )
            self._publish_session()
            self.changed.emit()
            return "cancelled"
        if processed_count == 0:
            self._publish_session()
            return "cancelled"

        if source_paths:
            source_path = str(source_paths[0])
            source_file = Path(source_path).name
        else:
            imported = session.get("imported", [])
            source_path = str(imported[-1]["path"]) if imported else ""
            source_file = Path(source_path).name if source_path else "imported image"
        duplicate = self._cross_scope_duplicate(source_path, "supervisor_demo")
        if duplicate is None:
            duplicate = self._ballot_with_source_path(session, source_path)
        if duplicate is not None:
            self.add_audit(
                user="System",
                action="Ignored duplicate supervisor DEMO ballot",
                related=duplicate["id"],
                event_type="Vote Record",
                status="Warning",
                detail=(
                    f"Image already exists in a ballot ledger as {duplicate['id']}: "
                    f"{source_path}. No second ballot was created."
                ),
            )
            self._publish_session()
            self.changed.emit()
            return "duplicate"

        payload = reading or {}
        candidate, validation_reason = self._supervisor_candidate_for_reading(
            payload,
            require_ocr_threshold=True,
        )
        self._data["ballot_counter"] += 1
        ballot_id = f"BLT-{self._data['ballot_counter']}"
        counted = False  # Mandatory human verification
        reason = "" if counted else (
            payload.get("supervisor_review_reason")
            or validation_reason
            or "Supervisor ballot inspection requires officer review."
        )
        ballot = {
            "id": ballot_id,
            "batch": batch_id,
            "reason": reason,
            "confidence": None,
            "status": "Counted" if counted else "Pending Review",
            "outcome": "valid" if counted else "pending",
            "detected": candidate["candidate_name"] if candidate else "",
            "notes": "",
            "simulated": False,
            "counted": counted,
            "location_key": None,
            "data_kind": "supervisor_demo",
            "source_file": source_file,
            "source_path": source_path,
            "candidate_id": candidate["candidate_id"] if candidate else "",
            "candidate_name": candidate["candidate_name"] if candidate else "",
            "review_history": [],
        }
        _copy_reading(ballot, payload)
        session["ballots"].append(ballot)

        # Record actual DEMO processing activity.
        hour = datetime.now().strftime("%H:00")
        activity = dict(session.get("activity", []))
        activity[hour] = activity.get(hour, 0) + 1
        session["activity"] = sorted(activity.items())

        evidence = ballot.get("physical_ai_evidence") or {}
        prediction = evidence.get("status", "")

        if prediction == "VALID":
            description = (
                f"{ballot_id}: AI predicted valid - "
                f"{evidence.get('party') or 'Unresolved party'}"
            )
            event_status = "AI Valid"

        elif prediction == "INVALID":
            description = f"{ballot_id}: AI predicted invalid"
            event_status = "AI Invalid"

        else:
            description = f"{ballot_id}: Requires review"
            event_status = "Needs Review"

        self.add_processing_event(
            description=description,
            batch=batch_id,
            status=event_status,
        )

        session["processing_events"][0]["user"] = "System"

        if counted:
            vote_record = {
                "ballot_id": ballot_id,
                "image_ref": source_path,
                "election_id": candidate["election_id"],
                "negeri": candidate["negeri_code"],
                "dun_code": candidate["dun_code"],
                "candidate_id": candidate["candidate_id"],
                "candidate_name": candidate["candidate_name"],
                "ballot_position": candidate["ballot_position"],
                "location_confidence": "Complete slate exact match",
                "mark_confidence": payload.get("mark_confidence", ""),
                "status": "Counted",
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "data_scope": "supervisor_demo",
            }
            ballot["vote_record"] = vote_record
            session.setdefault("vote_records", []).append(vote_record)
            session.setdefault("counted", []).insert(0, ballot)
            session.setdefault("counted_ballot_ids", []).append(ballot_id)
            if source_path:
                session.setdefault("counted_paths", {})[source_path] = ballot_id
        else:
            session.setdefault("flagged", []).insert(0, ballot)
        session.setdefault("batches", []).insert(
            0,
            {
                "id": batch_id,
                "time": datetime.now().strftime("%d %b %Y, %H:%M"),
                "images": 1,
                "valid": int(counted),
                "flagged": int(not counted),
                "rejected": 0,
                "status": "Counted" if counted else "Needs Review",
                "data_scope": "supervisor_demo",
            },
        )
        self._publish_session()
        if ballot.get("physical_demo") is True:
            evidence = ballot.get("physical_ai_evidence") or {}
            prediction = evidence.get("status", "")
            party = evidence.get("party") or "Unresolved"
            candidate_name = evidence.get("candidate_name") or "Unresolved"
            ai_reason = evidence.get("reason") or "Not recorded"

            if prediction == "VALID":
                audit_action = f"AI predicted valid - {party}"
                audit_status = "Completed"

            elif prediction == "INVALID":
                audit_action = "AI predicted invalid ballot"
                audit_status = "Completed"

            else:
                audit_action = "Uncertain ballot detected"
                audit_status = "Warning"

            audit_detail = (
                f"Physical DEMO ballot: {ballot_id}\n"
                f"Model: {evidence.get('model', 'Unknown')}\n"
                f"AI prediction: {prediction}\n"
                f"Candidate: {candidate_name}\n"
                f"Political party: {party}\n"
                f"Reason: {ai_reason}\n"
                "Experimental AI prediction only. "
                "Human verification required before finalizing."
            )

            self.add_audit(
                user="System",
                action=audit_action,
                related=ballot_id,
                event_type="Ballot Processing",
                status=audit_status,
                detail=audit_detail,
            )
        else:
            self.add_audit(
                user="System",
                action="Processed supervisor DEMO ballot",
                related=ballot_id,
                event_type="Ballot Processing",
                status="Completed" if counted else "Warning",
                detail=(
                    f"DEMO ballot {ballot_id}: "
                    f"{'one verified candidate vote recorded' if counted else 'sent to officer review; no vote counted'}. "
                    f"Reason: {reason or 'complete slate and one clear mark verified'}."
                ),
            )
        if notify:
            self.message.emit(
                "DEMO vote recorded once." if counted
                else "DEMO ballot added to officer review. No vote was counted.",
                "success" if counted else "warning",
            )
        self.changed.emit()
        return "counted" if counted else "review"

    def remove_imported(self, path: str) -> None:
        self._data["imported"] = [item for item in self._data["imported"] if item["path"] != path]
        self.changed.emit()

    def clear_imported(self) -> None:
        session = self.active_session()
        session["imported"] = []
        self._data["imported"] = session["imported"]
        self.message.emit("Image selection cleared.", "info")
        self.changed.emit()

    def complete_import_processing(
        self,
        processed_count: int,
        cancelled: bool = False,
        source_paths: list[str] | None = None,
        *,
        notify: bool = True,
        reading: dict | None = None,
    ) -> None:
        if (
            self._data.get("active_data_scope") == "supervisor_demo"
            and cancelled
        ) or (reading and reading.get("ballot_profile") == "supervisor_three_row"):
            return self.complete_supervisor_processing(
                processed_count,
                cancelled=cancelled,
                source_paths=source_paths,
                notify=notify,
                reading=reading,
            )
        self._data["active_data_scope"] = "legacy"
        location = self.current_location_key()
        election = self._data["election"]
        batch_id = f"IMP-{datetime.now().strftime('%H%M%S')}"
        session = self._session_for(location)
        if session["kind"] in {"none", "not_applicable"}:
            session["kind"] = "imported_session"
        if cancelled:
            self.add_processing_event("Prototype processing cancelled by officer", batch_id, "Needs Review")
            self.add_audit(
                user="Sahira",
                action="Cancelled prototype processing",
                related=batch_id,
                event_type="Processing Simulation",
                status="Warning",
                detail="Officer cancelled the demonstration processing workflow. No recognition was performed.",
            )
            if notify:
                self.message.emit("Processing cancelled. No ballot was classified.", "warning")
            self._publish_session()
            self.changed.emit()
            return "cancelled"

        counted = 0
        reviewed = 0
        duplicates = 0
        imported = list(session["imported"])
        if source_paths is None:
            sources = [
                imported[index]["name"] if index < len(imported) else "imported image"
                for index in range(processed_count)
            ]
        else:
            sources = [Path(path).name for path in source_paths]
            if len(sources) < processed_count:
                sources.extend(["imported image"] * (processed_count - len(sources)))
            sources = sources[:processed_count]
        for index in range(processed_count):
            self._data["ballot_counter"] += 1
            ballot_id = f"BLT-{self._data['ballot_counter']}"
            source = sources[index]
            source_path = ""
            if source_paths is not None and index < len(source_paths):
                source_path = str(source_paths[index])
            elif index < len(imported):
                source_path = str(imported[index]["path"])
            cross_scope_duplicate = self._cross_scope_duplicate(source_path, "legacy")
            counted_duplicate_id = self._counted_ballot_id(source_path) if source_path else ""
            if cross_scope_duplicate is not None or counted_duplicate_id:
                duplicates += 1
                duplicate_id = (
                    cross_scope_duplicate["id"]
                    if cross_scope_duplicate is not None
                    else counted_duplicate_id
                )
                self.add_audit(
                    user="System",
                    action="Ignored duplicate ballot",
                    related=duplicate_id,
                    event_type="Vote Record",
                    status="Warning",
                    detail=(
                        f"Image already exists in a ballot ledger as {duplicate_id}: "
                        f"{source_path}. No additional vote was recorded."
                    ),
                )
                continue
            outcome = self._adjudicate_reading(reading)
            ballot = {
                "id": ballot_id,
                "batch": batch_id,
                "reason": outcome.reason,
                "confidence": None,
                "status": "Pending Review",
                "outcome": "pending",
                "detected": outcome.candidate_name if outcome.counted else "",
                "notes": "",
                "simulated": False,
                "counted": False,
                "location_key": location,
                "data_kind": "imported_session",
                "source_file": source,
                "source_path": source_path,
                "candidate_id": outcome.candidate_id if outcome.counted else "",
                "location_confidence": outcome.location_confidence,
                "mark_confidence": outcome.mark_confidence,
            }
            ballot.update(_blank_reading())
            if reading and (not source_path or reading.get("source_path", source_path) in {"", source_path}):
                _copy_reading(ballot, reading)
            if False:  # Disable automatic provisional counting
                self._record_provisional_vote(ballot, outcome, reading or {})
            target_session = self._session_for(location)
            target_session["ballots"].append(ballot)
            if ballot.get("counted"):
                counted += 1
            else:
                ballot["status"] = "Pending Review"
                ballot["outcome"] = "pending"
                ballot["counted"] = False
                target_session["flagged"].insert(0, ballot)
                stats = target_session["stats"]
                stats["total_processed"] += 1
                stats["flagged"] += 1
                stats["pending_reviews"] += 1
                target_session["classification"]["needs_review"] = stats["flagged"]
                reviewed += 1
        current = self._session_for(location)
        current["batches"].insert(
            0,
            {
                "id": batch_id,
                "time": datetime.now().strftime("%d %b %Y, %H:%M"),
                "images": processed_count,
                "valid": counted,
                "flagged": reviewed,
                "status": "Counted" if counted and not reviewed else "Needs Review",
            },
        )
        self.add_processing_event(
            f"Imported images processed ({counted} counted, {reviewed} for review)",
            batch_id,
            "Completed" if counted and not reviewed else "Needs Review",
        )
        self.add_audit(
            user="System",
            action="Ballot images processed",
            related=batch_id,
            event_type="Ballot Processing",
            status="Completed",
            detail=(
                f"{counted} provisional vote(s), {reviewed} sent for review, {duplicates} duplicate(s) ignored. "
                f"The selected constituency stayed {election.get('negeri')} {election.get('dun')}."
            ),
        )
        if notify:
            if counted and not reviewed:
                self.message.emit("Provisional vote recorded. The ballot was not sent for review.", "success")
            elif reviewed:
                self.message.emit("Image added to the officer review queue. No vote was counted.", "warning")
        self._publish_session()
        self.changed.emit()
        if duplicates and not counted and not reviewed:
            return "duplicate"
        if counted and not reviewed:
            return "counted"
        return "review"

    def _adjudicate_reading(self, reading: dict | None):
        payload = reading or {}
        mark = MarkResult(
            status=payload.get("mark_status") or STATUS_UNAVAILABLE,
            confidence=payload.get("mark_confidence") or MARK_NOT_DETECTED,
            row_text=payload.get("mark_row_text") or "",
            box_count=0,
            marked_boxes=1 if payload.get("mark_status") == "single" else 0,
            reason=payload.get("mark_reason") or "",
        )
        negeri = payload.get("suggested_negeri") or ""
        dun_code = payload.get("suggested_dun_code") or ""
        state = find_state(negeri) if negeri else None
        official = []
        if negeri and dun_code:
            official = build_candidate_records(
                state_code=state["code"] if state else "â€”",
                dun_code=dun_code,
            )
        return adjudicate(
            ocr_ok=bool(payload) and payload.get("ocr_status") not in {"", "Failed"},
            location_status=payload.get("match_status") or "",
            negeri=negeri,
            dun_code=dun_code,
            dun_applicable_seat=bool(negeri) and dun_applicable(negeri),
            mark=mark,
            official=official,
        )

    @staticmethod
    def _canonical_source_path(source_path: str) -> str:
        if not source_path:
            return ""
        return os.path.normcase(
            str(Path(source_path).expanduser().resolve(strict=False))
        )

    def _ballot_with_source_path(self, session: dict, source_path: str) -> dict | None:
        source_key = self._canonical_source_path(source_path)
        if not source_key:
            return None
        return next(
            (
                ballot
                for ballot in session.get("ballots", [])
                if self._canonical_source_path(ballot.get("source_path") or "") == source_key
            ),
            None,
        )

    def _cross_scope_duplicate(self, source_path: str, target_scope: str) -> dict | None:
        source_key = self._canonical_source_path(source_path)
        if not source_key:
            return None
        if target_scope == "supervisor_demo":
            sessions = self._data.get("location_sessions", {}).values()
        else:
            sessions = (self._data["supervisor_demo_session"],)
        return next(
            (
                ballot
                for session in sessions
                for ballot in session.get("ballots", [])
                if self._canonical_source_path(ballot.get("source_path") or "") == source_key
            ),
            None,
        )

    def _counted_ballot_id(self, source_path: str) -> str:
        source_key = self._canonical_source_path(source_path)
        if not source_key:
            return ""
        for session in self._data.get("location_sessions", {}).values():
            for counted_path, ballot_id in session.get("counted_paths", {}).items():
                if self._canonical_source_path(counted_path) == source_key:
                    return ballot_id
        return ""

    def _record_provisional_vote(self, ballot: dict, outcome, reading: dict) -> None:
        """Add one provisional vote for a new ballot. A stored vote is not replaced."""
        negeri = reading.get("suggested_negeri") or ""
        dun_code = reading.get("suggested_dun_code") or ""
        dun_name = reading.get("suggested_dun_name") or ""
        key = location_key(negeri, dun_code)
        session = self._session_for(key)
        if session["kind"] in {"none", "not_applicable"}:
            session["kind"] = "imported_session"
        counted_ids = session.setdefault("counted_ballot_ids", [])
        if ballot["id"] in counted_ids:
            return
        state = find_state(negeri)
        state_code = state["code"] if state else "â€”"
        if not session.get("candidates"):
            session["candidates"] = build_candidate_records(state_code=state_code, dun_code=dun_code)
        updated = False
        for candidate in session["candidates"]:
            candidate["state_code"] = state_code
            candidate["dun_code"] = dun_code
            names = {candidate.get("candidate_id"), candidate.get("candidate_name"), candidate.get("name")}
            if outcome.candidate_id in names or outcome.candidate_name in names:
                candidate["vote_count"] = int(candidate.get("vote_count", 0)) + 1
                candidate["votes"] = candidate["vote_count"]
                updated = True
                break
        if not updated:
            ballot["counted"] = False
            ballot["status"] = "Pending Review"
            ballot["outcome"] = "pending"
            ballot["detected"] = ""
            ballot["reason"] = "The marked candidate is not on the official list for this DUN."
            return
        stats = session["stats"]
        stats["total_processed"] += 1
        stats["valid"] += 1
        session["classification"]["valid"] = stats["valid"]
        record = {
            "ballot_id": ballot["id"],
            "image_ref": ballot.get("source_path") or "",
            "negeri": negeri,
            "dun_code": dun_code,
            "dun_name": dun_name,
            "candidate_id": outcome.candidate_id,
            "candidate_name": outcome.candidate_name,
            "location_confidence": outcome.location_confidence,
            "mark_confidence": outcome.mark_confidence,
            "status": "Counted",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        ballot["vote_record"] = record
        ballot["outcome"] = "valid"
        session.setdefault("vote_records", []).insert(0, record)
        session.setdefault("counted", []).insert(0, ballot)
        counted_ids.append(ballot["id"])
        if ballot.get("source_path"):
            session.setdefault("counted_paths", {})[str(ballot["source_path"])] = ballot["id"]

    def update_ballot_reading(self, source_file: str, fields: dict, *, source_path: str = "") -> bool:
        """Attach OCR or an officer location confirmation to one queued image.

        Does not change the active election, the candidate mark, or the review decision.
        """
        for ballot in self._data.get("flagged", []):
            if ballot.get("source_file") != source_file:
                continue
            if source_path and ballot.get("source_path") not in ("", source_path):
                continue
            _copy_reading(ballot, fields)
            if source_path:
                ballot["source_path"] = source_path
            self.changed.emit()
            return True
        return False

    def submit_review(self, ballot_id: str, decision: str, notes: str) -> bool:
        target = None
        for ballot in self._data["flagged"]:
            if ballot["id"] == ballot_id:
                target = ballot
                break
        if target is None:
            self.message.emit("Select a ballot before submitting a review.", "error")
            return False
        if decision not in {"Confirm Detected Mark", "Mark as Rejected", "Send for Further Review"}:
            self.message.emit("Choose a valid review decision before submitting.", "error")
            return False

        if (
            decision == "Confirm Detected Mark"
            and not target.get("counted")
            and self._cross_scope_duplicate(
                target.get("source_path") or "",
                self._data.get("active_data_scope", "legacy"),
            )
        ):
            self.message.emit(
                "Cannot confirm this ballot: the same image is already recorded in the other ballot ledger. "
                "The ballot remains pending.",
                "error",
            )
            return False

        was_pending = target["status"] == "Pending Review"
        previous_decision = target.get("decision")
        self._flag_unknown_mark(target)
        if (
            decision == "Confirm Detected Mark"
            and not was_pending
            and not target.get("counted")
            and previous_decision != "Mark as Rejected"
        ):
            self.message.emit(
                "This ballot is already resolved. Send it for further review before changing its decision.",
                "error",
            )
            return False
        candidate = None
        if decision == "Confirm Detected Mark" and not target.get("counted"):
            candidate = self._candidate_for_confirmed_mark(target)
            if candidate is None:
                self.message.emit(
                    "Cannot confirm this ballot: identify exactly one registered candidate for the selected DUN. The ballot remains pending.",
                    "error",
                )
                return False

        target["decision"] = decision
        target["notes"] = notes
        image_ref = target.get("source_path") or ""
        officer = USER_NAME
        timestamp = datetime.now().isoformat(timespec="seconds")
        target["officer"] = officer
        target["decided_at"] = timestamp
        target["image_ref"] = image_ref
        target["review_record"] = {
            "ballot_id": target["id"],
            "image_ref": image_ref,
            "decision": decision,
            "review_reason": target.get("reason") or "",
            "officer": officer,
            "timestamp": timestamp,
        }
        if target.get("counted"):
            target.setdefault("corrections", []).append(
                {
                    "ballot_id": target["id"],
                    "decision": decision,
                    "review_reason": target.get("reason") or "",
                    "officer": officer,
                    "timestamp": timestamp,
                    "notes": notes,
                }
            )
            self.add_audit(
                user=officer,
                action="Recorded officer correction",
                related=ballot_id,
                event_type="Vote Correction",
                status="Completed",
                detail=(
                    f"Correction for counted ballot {ballot_id}. Decision: {decision}. "
                    "The provisional vote was not changed."
                ),
            )
            self._publish_session()
            self.message.emit(f"Correction recorded for {ballot_id}. The counted vote was left unchanged.", "info")
            self.changed.emit()
            return True

        if decision == "Send for Further Review":
            target["status"] = "Pending Review"
            target["outcome"] = "pending"
            if not was_pending:
                if previous_decision == "Mark as Rejected":
                    self._data["stats"]["rejected"] = max(0, self._data["stats"]["rejected"] - 1)
                    self._data["classification"]["rejected"] = max(
                        0, self._data["classification"]["rejected"] - 1
                    )
                self._data["stats"]["pending_reviews"] += 1
                self._data["stats"]["flagged"] += 1
                self._data["classification"]["needs_review"] = self._data["stats"]["flagged"]
            self._publish_session()
            self.add_audit(
                user=officer,
                action=decision,
                related=ballot_id,
                event_type="Review Decision",
                status="Warning",
                detail=(
                    f"Ballot {ballot_id} sent for further review. It remains pending. "
                    f"Image: {image_ref or 'none'}. Officer: {officer}. "
                    f"Time: {timestamp}. Notes: {notes or 'None'}."
                ),
            )
            self.message.emit(f"{ballot_id} remains pending for further review.", "info")
            self.changed.emit()
            return True

        target["status"] = "Reviewed"
        if was_pending:
            self._data["stats"]["pending_reviews"] = max(0, self._data["stats"]["pending_reviews"] - 1)
            if decision == "Mark as Rejected":
                target["outcome"] = "rejected"
                self._data["stats"]["rejected"] += 1
                self._data["classification"]["rejected"] += 1
                self._data["stats"]["flagged"] = max(0, self._data["stats"]["flagged"] - 1)
                self._data["classification"]["needs_review"] = self._data["stats"]["flagged"]
            elif decision == "Confirm Detected Mark":
                self._data["stats"]["valid"] += 1
                self._data["classification"]["valid"] += 1
                self._data["stats"]["flagged"] = max(0, self._data["stats"]["flagged"] - 1)
                self._data["classification"]["needs_review"] = self._data["stats"]["flagged"]
                self._count_confirmed_mark(target, candidate)
        elif decision == "Confirm Detected Mark" and previous_decision == "Mark as Rejected":
            self._data["stats"]["rejected"] = max(0, self._data["stats"]["rejected"] - 1)
            self._data["classification"]["rejected"] = max(
                0, self._data["classification"]["rejected"] - 1
            )
            self._data["stats"]["valid"] += 1
            self._data["classification"]["valid"] += 1
            self._count_confirmed_mark(target, candidate)
        self._publish_session()

        self.add_audit(
            user=officer,
            action=decision,
            related=ballot_id,
            event_type="Review Decision",
            status="Completed",
            detail=(
                f"Session decision for {ballot_id}. Image: {image_ref or 'none'}. "
                f"Reason: {target.get('reason') or 'None'}. Officer: {officer}. "
                f"Time: {timestamp}. Notes: {notes or 'None'}. "
                "Stored in memory for this session only."
            ),
        )
        self.message.emit(f"Review submitted for {ballot_id}. This decision is kept for the current session.", "success")
        self.changed.emit()
        return True

    def record_observed_candidates(self, ballot_id: str, observed_names: list[str]) -> bool:
        """Record an exact candidate-list check. Does not count a vote or rename anyone."""
        target = next((ballot for ballot in self._data["flagged"] if ballot["id"] == ballot_id), None)
        if target is None:
            return False
        official = [
            candidate.get("candidate_name") or candidate.get("name") or ""
            for candidate in self._data["candidates"]
        ]
        comparison = compare_candidates(observed_names, official)
        votes_before = [int(candidate.get("vote_count", 0)) for candidate in self._data["candidates"]]
        target["candidate_check"] = comparison.status
        target["matched_candidates"] = list(comparison.matched)
        target["unknown_candidates"] = list(comparison.unknown)
        target["candidate_mismatch"] = comparison.mismatched
        target["mismatch_reason"] = MISMATCH_REASON if comparison.mismatched else ""
        if comparison.mismatched:
            target["detected"] = ""
        votes_after = [int(candidate.get("vote_count", 0)) for candidate in self._data["candidates"]]
        if votes_after != votes_before:
            raise RuntimeError("A candidate-list check must not change vote totals.")
        self.changed.emit()
        return True

    def _flag_unknown_mark(self, target: dict) -> None:
        """Flag a stored name that is not on the official list. Do not rename it."""
        if target.get("candidate_mismatch"):
            return
        detected = (target.get("detected") or "").strip()
        if not detected:
            return
        official = [
            candidate.get("candidate_name") or candidate.get("name") or ""
            for candidate in self._data["candidates"]
        ]
        comparison = compare_candidates([detected], official)
        if not comparison.mismatched:
            return
        target["candidate_mismatch"] = True
        target["candidate_check"] = comparison.status
        target["unknown_candidates"] = list(comparison.unknown)
        target["matched_candidates"] = []
        target["mismatch_reason"] = MISMATCH_REASON

    def _candidate_for_confirmed_mark(self, target: dict) -> dict | None:
        """Resolve one marked candidate from the active DUN before changing any totals."""
        active_scope = self._data.get("active_data_scope", "legacy")
        if self._cross_scope_duplicate(target.get("source_path") or "", active_scope):
            return None
        if active_scope == "supervisor_demo":
            candidate, _ = self._supervisor_candidate_for_reading(
                target,
                require_ocr_threshold=False,
            )
            return candidate
        election = self._data["election"]
        dun_code = election.get("dun_code") or ""
        current_key = self.current_location_key()
        if not dun_code or (
            target.get("location_key") and target["location_key"] != current_key
        ):
            return None
        if target.get("suggested_dun_code") and target["suggested_dun_code"] != dun_code:
            return None
        if target.get("suggested_negeri") and target["suggested_negeri"] != election.get("negeri"):
            return None
        if target.get("candidate_mismatch"):
            return None
        if any(
            target["id"] in session.get("counted_ballot_ids", [])
            for session in self._data.get("location_sessions", {}).values()
        ):
            return None

        official = [
            item
            for item in self._data["candidates"]
            if item.get("dun_code") == dun_code
        ]
        if not official:
            return None

        detected = (target.get("detected") or "").strip()
        candidate_id = str(target.get("candidate_id") or "").strip()
        if candidate_id:
            matches = [
                item for item in official
                if str(item.get("candidate_id") or "") == candidate_id
            ]
            if detected and (
                len(matches) != 1
                or detected.casefold()
                != str(matches[0].get("candidate_name") or matches[0].get("name") or "").strip().casefold()
            ):
                return None
        else:
            if not detected:
                return None
            comparison = compare_candidates(
                [detected],
                [
                    item.get("candidate_name") or item.get("name") or ""
                    for item in official
                ],
            )
            if comparison.mismatched or len(comparison.matched) != 1:
                return None
            official_name = comparison.matched[0]
            matches = [
                item
                for item in official
                if (item.get("candidate_name") or item.get("name") or "") == official_name
            ]
        return matches[0] if len(matches) == 1 else None

    def _count_confirmed_mark(self, target: dict, candidate: dict) -> None:
        """Record one confirmed vote for an already validated candidate."""
        if self._data.get("active_data_scope") == "supervisor_demo":
            self._count_confirmed_supervisor_mark(target, candidate)
            return
        session = self._session_for(self.current_location_key())
        counted_ids = session.setdefault("counted_ballot_ids", [])
        if target["id"] in counted_ids:
            raise RuntimeError(f"Ballot {target['id']} was already counted.")

        election = self._data["election"]
        candidate_name = candidate.get("candidate_name") or candidate.get("name") or ""
        candidate["vote_count"] = int(candidate.get("vote_count", 0)) + 1
        candidate["votes"] = candidate["vote_count"]
        record = {
            "ballot_id": target["id"],
            "image_ref": target.get("source_path") or "",
            "negeri": election.get("negeri", ""),
            "dun_code": election.get("dun_code", ""),
            "dun_name": election.get("dun_name", ""),
            "candidate_id": candidate.get("candidate_id", ""),
            "candidate_name": candidate_name,
            "location_confidence": target.get("match_status") or target.get("location_confidence", ""),
            "mark_confidence": target.get("mark_confidence", ""),
            "status": "Counted",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        target["candidate_id"] = candidate.get("candidate_id", "")
        target["detected"] = candidate_name
        target["counted"] = True
        target["outcome"] = "valid"
        target["vote_record"] = record
        session.setdefault("vote_records", []).insert(0, record)
        session.setdefault("counted", []).insert(0, target)
        counted_ids.append(target["id"])
        if target.get("source_path"):
            session.setdefault("counted_paths", {})[str(target["source_path"])] = target["id"]

    def _count_confirmed_supervisor_mark(self, target: dict, candidate: dict) -> None:
        session = self._data["supervisor_demo_session"]
        counted_ids = session.setdefault("counted_ballot_ids", [])
        if target["id"] in counted_ids:
            raise RuntimeError(f"Ballot {target['id']} was already counted.")
        candidate_id = candidate.get("candidate_id") or ""
        registered = [
            item for item in session["candidates"]
            if item.get("candidate_id") == candidate_id
        ]
        if len(registered) != 1:
            raise RuntimeError("The reviewed DEMO candidate is not uniquely registered.")
        candidate_name = registered[0]["candidate_name"]
        record = {
            "ballot_id": target["id"],
            "image_ref": target.get("source_path") or "",
            "election_id": session["election_id"],
            "negeri": session["negeri_code"],
            "dun_code": session["dun_code"],
            "candidate_id": candidate_id,
            "candidate_name": candidate_name,
            "ballot_position": candidate.get("ballot_position"),
            "location_confidence": "Officer-confirmed complete slate",
            "mark_confidence": target.get("mark_confidence", ""),
            "status": "Counted",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "data_scope": "supervisor_demo",
        }
        target["candidate_id"] = candidate_id
        target["detected"] = candidate_name
        target["counted"] = True
        target["outcome"] = "valid"
        target["status"] = "Reviewed"
        target["vote_record"] = record
        target["review_history"] = list(target.get("review_history", [])) + [
            copy.deepcopy(target.get("review_record", {}))
        ]
        session.setdefault("vote_records", []).append(record)
        session.setdefault("counted", []).insert(0, target)
        counted_ids.append(target["id"])
        if target.get("source_path"):
            session.setdefault("counted_paths", {})[str(target["source_path"])] = target["id"]

    def record_export(self, kind: str, path: str) -> None:
        self.add_audit(
            user="Sahira",
            action=f"Exported {kind}",
            related="EXPORT",
            event_type="CSV Export" if kind.lower().endswith("csv") else "System Event",
            status="Completed",
            detail=f"Prototype file written to {path}. Not an official election record.",
        )
        self.message.emit(f"{kind} exported.", "success")
        self.changed.emit()

