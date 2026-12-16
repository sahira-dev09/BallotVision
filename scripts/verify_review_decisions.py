"""Focused review decision checks for vote counting and pending workflow."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.core.candidates import build_candidate_records
from app.core.constituencies import find_state
from app.core.store import Store
from app.pages.dashboard_page import DashboardPage
from app.pages.review_page import ReviewPage


def _fixture(detected: str = "Amalia Suria", *, mismatch: bool = False):
    store = Store()
    election = store.data["election"]
    key = store.current_location_key()
    state = find_state(election["negeri"])
    session = store._session_for(key)
    ballot = {
        "id": "BLT-TEST-1",
        "batch": "IMP-TEST",
        "reason": "Manual review required",
        "confidence": None,
        "status": "Pending Review",
        "outcome": "pending",
        "counted": False,
        "detected": detected,
        "notes": "",
        "location_key": key,
        "data_kind": "imported_session",
        "candidate_mismatch": mismatch,
    }
    session.update(
        {
            "kind": "imported_session",
            "aggregate_demo": None,
            "stats": {
                "total_processed": 1,
                "valid": 0,
                "flagged": 1,
                "accuracy": 0.0,
                "rejected": 0,
                "pending_reviews": 1,
            },
            "candidates": build_candidate_records(
                state_code=state["code"] if state else "—",
                dun_code=election["dun_code"],
            ),
            "classification": {"valid": 0, "rejected": 0, "needs_review": 1},
            "ballots": [ballot],
            "flagged": [ballot],
            "counted": [],
            "counted_ballot_ids": [],
            "counted_paths": {},
            "vote_records": [],
            "batches": [{"id": "IMP-TEST", "images": 1, "valid": 0, "flagged": 1}],
        }
    )
    store._publish_session()
    return store, ballot


def _candidate_votes(store) -> dict[str, int]:
    return {
        candidate["candidate_id"]: int(candidate["vote_count"])
        for candidate in store.data["candidates"]
    }


def _assert_pages(store, pending: int) -> None:
    dashboard = DashboardPage(store)
    review = ReviewPage(store)
    assert dashboard.card_flagged.value_label.text() == str(pending)
    assert len(review._filtered()) == pending
    assert sum(item["status"] == "Pending Review" for item in store.data["flagged"]) == pending


def main() -> None:
    app = QApplication(sys.argv)

    store, ballot = _fixture()
    dashboard = DashboardPage(store)
    review = ReviewPage(store)
    votes_before = _candidate_votes(store)
    result = store.submit_review(ballot["id"], "Confirm Detected Mark", "Verified")
    assert result is True
    assert ballot["status"] == "Reviewed"
    assert ballot["counted"] is True
    assert ballot["vote_record"]["candidate_name"] == "Amalia Suria"
    assert ballot["vote_record"]["dun_code"] == store.data["election"]["dun_code"]
    assert _candidate_votes(store)["CAN-D01"] == votes_before["CAN-D01"] + 1
    assert store.data["stats"]["valid"] == 1
    assert store.data["stats"]["pending_reviews"] == 0
    assert store.data["stats"]["flagged"] == 0
    assert len(store._session_for(store.current_location_key())["vote_records"]) == 1
    assert dashboard.card_flagged.value_label.text() == "0"
    assert review._filtered() == []

    votes_after_first = _candidate_votes(store)
    result = store.submit_review(ballot["id"], "Confirm Detected Mark", "Confirm again")
    assert result is True
    assert _candidate_votes(store) == votes_after_first
    assert store.data["stats"]["valid"] == 1
    assert store.data["stats"]["pending_reviews"] == 0
    assert len(store._session_for(store.current_location_key())["vote_records"]) == 1

    for detected, mismatch in (("", False), ("Ghost Person", False), ("Amalia Suria", True)):
        store, ballot = _fixture(detected, mismatch=mismatch)
        dashboard = DashboardPage(store)
        review = ReviewPage(store)
        votes_before = _candidate_votes(store)
        messages = []
        store.message.connect(lambda text, level: messages.append((text, level)))
        if not detected and not mismatch:
            store.settings()["require_reviewer_confirmation"] = False
            review.decision_buttons["Confirm Detected Mark"].setChecked(True)
            review._submit()
            assert review.selected_id == ballot["id"]
        else:
            result = store.submit_review(ballot["id"], "Confirm Detected Mark", "Cannot resolve")
            assert result is False
        assert ballot["status"] == "Pending Review"
        assert ballot.get("decision") is None
        assert store.data["stats"]["valid"] == 0
        assert store.data["stats"]["pending_reviews"] == 1
        assert store.data["stats"]["flagged"] == 1
        assert _candidate_votes(store) == votes_before
        assert dashboard.card_flagged.value_label.text() == "1"
        assert len(review._filtered()) == 1
        assert not store._session_for(store.current_location_key()).get("vote_records")
        assert any(level == "error" for _text, level in messages)

    store, ballot = _fixture()
    store.data["candidates"][0]["dun_code"] = "N.02"
    votes_before = _candidate_votes(store)
    result = store.submit_review(ballot["id"], "Confirm Detected Mark", "Wrong DUN")
    assert result is False
    assert ballot["status"] == "Pending Review"
    assert store.data["stats"]["valid"] == 0
    assert store.data["stats"]["pending_reviews"] == 1
    assert _candidate_votes(store) == votes_before

    store, ballot = _fixture()
    dashboard = DashboardPage(store)
    review = ReviewPage(store)
    votes_before = _candidate_votes(store)
    result = store.submit_review(ballot["id"], "Send for Further Review", "Needs investigation")
    assert result is True
    assert ballot["status"] == "Pending Review"
    assert ballot["decision"] == "Send for Further Review"
    assert store.data["stats"]["pending_reviews"] == 1
    assert store.data["stats"]["flagged"] == 1
    assert store.data["stats"]["valid"] == 0
    assert _candidate_votes(store) == votes_before
    assert dashboard.card_flagged.value_label.text() == "1"
    assert len(review._filtered()) == 1
    assert review.table.item(0, 2).text() == "Pending Review"
    _assert_pages(store, 1)

    print("review decision checks ok")


if __name__ == "__main__":
    main()
