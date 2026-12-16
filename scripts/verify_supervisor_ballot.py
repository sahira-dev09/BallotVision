"""Regression checks for the supervisor-approved three-row DEMO ballot flow."""

import os
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageFilter
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QTransform
from PySide6.QtWidgets import QApplication

from app.core.candidate_registry import CandidateRegistry, load_candidate_registry
from app.core.store import Store
from app.pages.dashboard_page import DashboardPage
from app.pages.results_page import ResultsPage
from app.pages.review_page import ReviewPage
from app.pages.scan_page import ImportBallotDialog, InspectWorker, ScanPage
from app.services.ballot_profiles import (
    SUPERVISOR_THREE_ROW_PROFILE,
    detect_supervisor_profile,
)
from app.services.candidate_match import (
    CandidateNameObservation,
    SlateMatchStatus,
    match_candidate_slate,
)
from app.services.export_service import (
    export_audit_csv,
    export_results_csv,
    export_results_summary,
)
from app.services.supervisor_ballot import (
    inspect_supervisor_ballot,
    supervisor_fields,
)
from app.widgets.ocr_panel import OcrDetailPanel, fields_from_inspection

_TEMPLATES = Path("data") / "ballot_templates"
_BLANK = _TEMPLATES / "supervisor_ballot_blank.png"
_MARKED = _TEMPLATES / "supervisor_ballot_marked.png"
_NAMES = (
    "MUHAMMAD HAFIDZIN BIN MOHAMAD",
    "MUHAMMAD RUZAIMAN BIN BADRUL ZAMAN",
    "MUHAMMAD HAZIQ BIN ROHAIZAN",
)


def _process(store: Store, path: Path, fields: dict | None = None) -> str:
    reading = fields or supervisor_fields(
        inspect_supervisor_ballot(path),
        source_path=str(path),
    )
    store.add_imported([str(path)], scope="supervisor_demo", notify=False)
    return store.complete_import_processing(
        1,
        source_paths=[str(path)],
        reading=reading,
        notify=False,
    )


def _multiple_mark_image(path: Path) -> None:
    image = QImage(str(_MARKED))
    bounds = [
        region.pixel_bounds(image.width(), image.height())
        for region in SUPERVISOR_THREE_ROW_PROFILE.voting_box_regions
    ]
    x0, y0, x1, y1 = bounds[0]
    x2, y2 = bounds[1][:2]
    margin_x = max(8, (x1 - x0) // 8)
    margin_y = max(8, (y1 - y0) // 8)
    mark = image.copy(
        x0 + margin_x,
        y0 + margin_y,
        x1 - x0 - 2 * margin_x,
        y1 - y0 - 2 * margin_y,
    )
    painter = QPainter(image)
    painter.drawImage(x2 + margin_x, y2 + margin_y, mark)
    painter.end()
    assert image.save(str(path))


def _second_row_mark_image(path: Path) -> None:
    image = QImage(str(_MARKED))
    bounds = [
        region.pixel_bounds(image.width(), image.height())
        for region in SUPERVISOR_THREE_ROW_PROFILE.voting_box_regions
    ]
    x0, y0, x1, y1 = bounds[0]
    x2, y2 = bounds[1][:2]
    margin_x = max(8, (x1 - x0) // 8)
    margin_y = max(8, (y1 - y0) // 8)
    mark = image.copy(
        x0 + margin_x,
        y0 + margin_y,
        x1 - x0 - 2 * margin_x,
        y1 - y0 - 2 * margin_y,
    )
    painter = QPainter(image)
    painter.fillRect(
        x0 + margin_x,
        y0 + margin_y,
        x1 - x0 - 2 * margin_x,
        y1 - y0 - 2 * margin_y,
        Qt.GlobalColor.white,
    )
    painter.drawImage(x2 + margin_x, y2 + margin_y, mark)
    painter.end()
    assert image.save(str(path))


def _check_exact_slate_and_mark_regions() -> None:
    blank = inspect_supervisor_ballot(_BLANK)
    assert tuple(row.text for row in blank.rows) == _NAMES
    assert all(row.confidence is not None and row.confidence >= 85 for row in blank.rows)
    assert blank.slate_match.status == SlateMatchStatus.MATCHED
    assert blank.slate_match.slate is not None
    assert blank.slate_match.slate.key == (
        "DEMO-ELECTION-001",
        "DEMO-NEGERI-01",
        "DEMO-DUN-01",
    )
    assert blank.mark.status == "none"
    assert blank.review_required

    marked = inspect_supervisor_ballot(_MARKED)
    assert marked.slate_match.status == SlateMatchStatus.MATCHED
    assert marked.mark.status == "single"
    assert marked.mark.marked_row_position == 1
    assert marked.countable_candidate_id == "DEMO-CAND-001"
    assert not marked.review_required

    detected, _, score = detect_supervisor_profile(QImage(str(_BLANK)))
    assert detected and score >= 0.62
    dark_page = QImage(80, 48, QImage.Format.Format_RGB32)
    dark_page.fill(0x1B2940)
    assert not detect_supervisor_profile(dark_page)[0]


def _check_scan_worker_and_display(app: QApplication) -> None:
    worker = InspectWorker(str(_MARKED))
    payloads = []
    worker.completed.connect(payloads.append)
    worker.start()
    deadline = time.monotonic() + 90
    while worker.isRunning() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert not worker.isRunning()
    assert len(payloads) == 1
    reading, mark = payloads[0]
    assert reading.supervisor is not None
    fields = fields_from_inspection(reading, mark, source_path=str(_MARKED))
    panel = OcrDetailPanel()
    panel.load(str(_MARKED), fields)
    assert "DEMO-ELECTION-001" in panel.detection_reason.text()
    assert "DEMO-DUN-01" in panel.detected_dun.text()
    assert not panel.supervisor_details.isHidden()
    assert "MUHAMMAD HAFIDZIN BIN MOHAMAD" in panel.supervisor_details.text()
    assert "92." in panel.supervisor_details.text()


def _check_import_dialog_end_to_end(app: QApplication) -> None:
    store = Store()
    election_before = dict(store.data["election"])
    dialog = ImportBallotDialog(store, str(_MARKED))
    dialog._start()
    if dialog._outcome == "waiting":
        assert not dialog.timer.isActive()
        assert not store.data["imported"]
    _wait_for(app, dialog.timer.isActive)
    assert dialog.inspection_fields["ballot_profile"] == "supervisor_three_row"
    assert "DEMO-ELECTION-001" in dialog.ocr_panel.detection_reason.text()
    dialog._progress = 98
    dialog._tick()
    assert dialog._outcome == "completed"
    assert store.data["active_data_scope"] == "supervisor_demo"
    assert store.data["election"] == election_before
    assert store.data["stats"]["valid"] == 1
    assert store.data["supervisor_demo_session"]["vote_records"][0]["candidate_id"] == "DEMO-CAND-001"


def _check_scope_aware_import_clearing(app: QApplication, folder: Path) -> None:
    store = Store()
    legacy_path = str(folder / "legacy-selection.png")
    demo_path = str(folder / "old-demo-selection.png")
    store.add_imported([legacy_path], scope="legacy", notify=False)
    store.add_imported([demo_path], scope="supervisor_demo", notify=False)
    legacy_session = store._session_for(store.current_location_key())
    demo_session = store.data["supervisor_demo_session"]
    legacy_selection = list(legacy_session["imported"])

    class IdleSignal:
        def connect(self, _callback) -> None:
            return None

    class IdleImportDialog:
        def __init__(self, _store, _path, _parent=None) -> None:
            self._outcome = "idle"
            self.inspection_fields = None
            self.ocr_worker = None
            self.inspection_ready = IdleSignal()

        def exec(self) -> int:
            return 0

    page = ScanPage(store)
    with patch("app.pages.scan_page.ImportBallotDialog", IdleImportDialog):
        page._open_single(str(_BLANK))
    assert legacy_session["imported"] == legacy_selection
    assert demo_session["imported"] == []

    store.add_imported([demo_path], scope="supervisor_demo", notify=False)
    legacy_stats = dict(legacy_session["stats"])
    page.start_batch([str(_MARKED)])
    _wait_for(app, lambda: not page._batch_running)
    assert [row["status"] for row in page._batch_rows] == ["Completed"]
    assert legacy_session["imported"] == legacy_selection
    assert legacy_session["stats"] == legacy_stats
    assert len(demo_session["vote_records"]) == 1
    assert demo_session["imported"][0]["path"] == str(_MARKED)

    store.set_data_scope("legacy")
    store.clear_imported()
    assert legacy_session["imported"] == []
    assert demo_session["imported"][0]["path"] == str(_MARKED)
    page.close()


def _check_cross_scope_duplicate_protection(folder: Path) -> None:
    alias_dir = folder / "path-alias"
    alias_dir.mkdir()

    legacy_pending_path = folder / "legacy-pending.png"
    assert QImage(str(_MARKED)).save(str(legacy_pending_path))
    legacy_pending_alias = alias_dir / ".." / legacy_pending_path.name
    legacy_store = Store()
    legacy_session = legacy_store._session_for(legacy_store.current_location_key())
    legacy_pending = next(
        ballot for ballot in legacy_session["ballots"]
        if ballot.get("outcome") == "pending"
    )
    legacy_pending["source_path"] = str(legacy_pending_path)
    legacy_pending_id = legacy_pending["id"]
    legacy_stats = dict(legacy_session["stats"])
    legacy_votes = list(legacy_session["vote_records"])
    assert _process(legacy_store, legacy_pending_alias) == "duplicate"
    assert legacy_pending["outcome"] == "pending"
    assert legacy_session["stats"] == legacy_stats
    assert legacy_session["vote_records"] == legacy_votes
    assert legacy_store.data["supervisor_demo_session"]["ballots"] == []
    legacy_duplicate_audit = next(
        event for event in legacy_store.data["audit"]
        if event.get("action") == "Ignored duplicate supervisor DEMO ballot"
    )
    assert legacy_duplicate_audit["related"] == legacy_pending_id
    assert legacy_duplicate_audit["data_scope"] == "supervisor_demo"

    review_path = folder / "review-confirm-cross-scope.png"
    assert QImage(str(_MARKED)).save(str(review_path))
    review_fields = supervisor_fields(
        inspect_supervisor_ballot(review_path),
        source_path=str(review_path),
    )
    review_fields["candidate_rows"][0]["confidence"] = 42.0
    review_store = Store()
    assert _process(review_store, review_path, review_fields) == "review"
    legacy_session = review_store._session_for(review_store.current_location_key())
    legacy_pending = next(
        ballot for ballot in legacy_session["ballots"]
        if ballot.get("outcome") == "pending"
    )
    legacy_pending["source_path"] = str(review_path)
    review_ballot = review_store.data["supervisor_demo_session"]["flagged"][0]
    review_session = review_store.data["supervisor_demo_session"]
    review_stats = dict(review_session["stats"])
    review_votes = list(review_session["vote_records"])
    review_candidate_totals = [
        candidate["vote_count"] for candidate in review_session["candidates"]
    ]
    review_decision = review_ballot.get("decision")
    review_record = dict(review_ballot.get("review_record", {}))
    review_history = list(review_ballot.get("review_history", []))
    messages = []
    review_store.message.connect(lambda text, level: messages.append((text, level)))
    assert not review_store.submit_review(
        review_ballot["id"],
        "Confirm Detected Mark",
        "Candidate visually verified.",
    )
    assert review_ballot["outcome"] == "pending"
    assert review_ballot["status"] == "Pending Review"
    assert review_ballot.get("decision") == review_decision
    assert review_ballot.get("review_record", {}) == review_record
    assert review_ballot.get("review_history", []) == review_history
    assert review_session["stats"] == review_stats
    assert review_session["vote_records"] == review_votes
    assert [
        candidate["vote_count"] for candidate in review_session["candidates"]
    ] == review_candidate_totals
    assert messages[-1] == (
        "Cannot confirm this ballot: the same image is already recorded in the other ballot ledger. "
        "The ballot remains pending.",
        "error",
    )

    rejected_demo_path = folder / "rejected-demo.png"
    assert QImage(str(_BLANK)).save(str(rejected_demo_path))
    rejected_demo_alias = alias_dir / ".." / rejected_demo_path.name
    rejected_store = Store()
    assert _process(rejected_store, rejected_demo_path) == "review"
    rejected_demo = rejected_store.data["flagged"][0]
    assert rejected_store.submit_review(
        rejected_demo["id"],
        "Mark as Rejected",
        "Rejected for duplicate-scope regression.",
    )
    demo_votes = list(rejected_store.data["supervisor_demo_session"]["vote_records"])
    legacy_session = rejected_store._session_for(rejected_store.current_location_key())
    legacy_pending = next(
        ballot for ballot in legacy_session["ballots"]
        if ballot.get("outcome") == "pending"
    )
    legacy_pending["source_path"] = str(rejected_demo_path)
    rejected_store.set_data_scope("legacy")
    assert rejected_store._candidate_for_confirmed_mark(legacy_pending) is None
    legacy_ballot_ids = [ballot["id"] for ballot in legacy_session["ballots"]]
    legacy_stats = dict(legacy_session["stats"])
    rejected_store.add_imported([str(rejected_demo_alias)], scope="legacy", notify=False)
    assert rejected_store.complete_import_processing(
        1,
        source_paths=[str(rejected_demo_alias)],
        notify=False,
        reading={},
    ) == "duplicate"
    assert [ballot["id"] for ballot in legacy_session["ballots"]] == legacy_ballot_ids
    assert legacy_session["stats"] == legacy_stats
    assert rejected_demo["outcome"] == "rejected"
    assert rejected_store.data["supervisor_demo_session"]["vote_records"] == demo_votes
    legacy_duplicate_audit = next(
        event for event in rejected_store.data["audit"]
        if event.get("action") == "Ignored duplicate ballot"
    )
    assert legacy_duplicate_audit["related"] == rejected_demo["id"]
    assert legacy_duplicate_audit["data_scope"] == "legacy"

    counted_demo_path = folder / "counted-demo.png"
    assert QImage(str(_MARKED)).save(str(counted_demo_path))
    counted_demo_alias = alias_dir / ".." / counted_demo_path.name
    counted_store = Store()
    assert _process(counted_store, counted_demo_path) == "counted"
    demo_session = counted_store.data["supervisor_demo_session"]
    legacy_session = counted_store._session_for(counted_store.current_location_key())
    legacy_ballot_ids = [ballot["id"] for ballot in legacy_session["ballots"]]
    legacy_stats = dict(legacy_session["stats"])
    legacy_votes = list(legacy_session["vote_records"])
    counted_store.add_imported([str(counted_demo_alias)], scope="legacy", notify=False)
    assert counted_store.complete_import_processing(
        1,
        source_paths=[str(counted_demo_alias)],
        notify=False,
        reading={},
    ) == "duplicate"
    assert [ballot["id"] for ballot in legacy_session["ballots"]] == legacy_ballot_ids
    assert legacy_session["stats"] == legacy_stats
    assert legacy_session["vote_records"] == legacy_votes
    assert len(demo_session["vote_records"]) == 1


def _wait_for(app: QApplication, condition, timeout: float = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("timed out waiting for ballot scan workflow")


def _check_unresolved_and_ambiguous_evidence(folder: Path) -> None:
    registry = load_candidate_registry()
    incorrect = match_candidate_slate(
        tuple(
            CandidateNameObservation(index, name, 95)
            for index, name in enumerate(
                (_NAMES[0], "UNREGISTERED CANDIDATE", _NAMES[2]),
                start=1,
            )
        ),
        registry,
    )
    assert incorrect.status == SlateMatchStatus.UNRESOLVED

    missing = match_candidate_slate(
        (
            CandidateNameObservation(1, _NAMES[0], 95),
            CandidateNameObservation(2, "", None),
            CandidateNameObservation(3, _NAMES[2], 95),
        ),
        registry,
    )
    assert missing.status == SlateMatchStatus.UNRESOLVED
    assert "could not be read" in missing.reason

    duplicate_election_records = tuple(
        replace(
            record,
            candidate_id=f"DEMO-ALT-{index:03d}",
            election_id="DEMO-ELECTION-002",
        )
        for index, record in enumerate(registry.records, start=1)
    )
    ambiguous_registry = CandidateRegistry(
        registry.records + duplicate_election_records,
        dataset_type="DEMO",
        description="Ambiguous fixture used only for regression testing.",
    )
    ambiguous = inspect_supervisor_ballot(_MARKED, registry=ambiguous_registry)
    assert ambiguous.slate_match.status == SlateMatchStatus.AMBIGUOUS
    assert ambiguous.review_required
    assert ambiguous.countable_candidate_id == ""

    low_confidence_fields = supervisor_fields(
        inspect_supervisor_ballot(_MARKED),
        source_path="low-confidence.png",
    )
    low_confidence_fields["candidate_rows"][2]["confidence"] = 42.0
    store = Store()
    candidate, reason = store._supervisor_candidate_for_reading(
        low_confidence_fields,
        require_ocr_threshold=True,
    )
    assert candidate is None
    assert "confidence threshold" in reason
    wrong_dun = dict(low_confidence_fields)
    wrong_dun["identified_dun_code"] = "DEMO-DUN-OTHER"
    candidate, _ = store._supervisor_candidate_for_reading(
        wrong_dun,
        require_ocr_threshold=False,
    )
    assert candidate is None

    low_confidence_path = folder / "low-confidence.png"
    assert QImage(str(_MARKED)).save(str(low_confidence_path))
    low_confidence_fields["source_path"] = str(low_confidence_path)
    assert _process(store, low_confidence_path, low_confidence_fields) == "review"
    pending = store.data["flagged"][0]
    assert pending["outcome"] == "pending"
    assert store.data["stats"]["valid"] == 0
    assert store.data["stats"]["pending_reviews"] == 1
    assert store.submit_review(pending["id"], "Confirm Detected Mark", "Visually verified by officer.")
    assert pending["outcome"] == "valid"
    assert len(store.data["supervisor_demo_session"]["vote_records"]) == 1
    assert store.data["stats"]["valid"] == 1
    assert store.data["stats"]["pending_reviews"] == 0


def _check_rotated_blurred_and_multiple_marks(folder: Path) -> None:
    source = QImage(str(_MARKED))
    for angle, expected_rotation in ((90, 270), (180, 180), (270, 90)):
        path = folder / f"rotated-{angle}.png"
        assert source.transformed(QTransform().rotate(angle)).save(str(path))
        inspection = inspect_supervisor_ballot(path)
        assert inspection.rotation_degrees == expected_rotation
        assert inspection.mark.status == "single"
        assert inspection.countable_candidate_id == "DEMO-CAND-001"

    blurred_path = folder / "blurred.png"
    Image.open(_MARKED).filter(ImageFilter.GaussianBlur(radius=4)).save(blurred_path)
    assert detect_supervisor_profile(QImage(str(blurred_path)))[0]
    blurred = inspect_supervisor_ballot(blurred_path)
    assert blurred.review_required
    assert blurred.countable_candidate_id == ""

    multiple_path = folder / "multiple-marks.png"
    _multiple_mark_image(multiple_path)
    multiple = inspect_supervisor_ballot(multiple_path)
    assert multiple.mark.status == "multiple"
    assert multiple.mark.marked_row_positions == (1, 2)
    assert multiple.review_required
    assert multiple.countable_candidate_id == ""

    second_row_path = folder / "second-row-mark.png"
    _second_row_mark_image(second_row_path)
    second_row = inspect_supervisor_ballot(second_row_path)
    assert second_row.mark.status == "single"
    assert second_row.mark.marked_row_position == 2
    assert second_row.countable_candidate_id == "DEMO-CAND-002"


def _check_isolated_store_review_and_exports(folder: Path) -> None:
    store = Store()
    legacy_election = dict(store.data["election"])
    legacy_session = store._session_for(store.current_location_key())
    legacy_stats = dict(legacy_session["stats"])
    legacy_votes = list(legacy_session["vote_records"])

    blank_path = _BLANK.resolve()
    assert _process(store, blank_path) == "review"
    assert store.data["active_data_scope"] == "supervisor_demo"
    assert store.data["election"] == legacy_election
    assert store.data["stats"]["total_processed"] == 1
    assert store.data["stats"]["valid"] == 0
    assert store.data["stats"]["pending_reviews"] == 1
    assert store.data["supervisor_demo_session"]["vote_records"] == []

    dashboard = DashboardPage(store)
    review = ReviewPage(store)
    results = ResultsPage(store)
    assert dashboard.card_flagged.value_label.text() == "1"
    assert "1 pending" in review.queue_heading.text()
    assert results.total.value_label.text() == "1"
    assert review.location.isHidden()
    assert "DEMO ELECTION" in review.scope_label.text()

    pending = store.data["flagged"][0]
    assert store.submit_review(pending["id"], "Send for Further Review", "Inspect again.")
    assert pending["status"] == "Pending Review"
    assert store.data["stats"]["pending_reviews"] == 1
    assert store.data["stats"]["valid"] == 0
    assert dashboard.card_flagged.value_label.text() == "1"
    assert "1 pending" in review.queue_heading.text()

    assert store.submit_review(pending["id"], "Mark as Rejected", "No clear mark.")
    assert pending["outcome"] == "rejected"
    assert store.data["stats"]["rejected"] == 1
    assert store.data["stats"]["pending_reviews"] == 0
    assert store.data["supervisor_demo_session"]["vote_records"] == []

    marked_path = _MARKED.resolve()
    assert _process(store, marked_path) == "counted"
    assert _process(store, marked_path) == "duplicate"
    demo = store.data["supervisor_demo_session"]
    assert store.data["stats"]["total_processed"] == 2
    assert store.data["stats"]["valid"] == 1
    assert store.data["stats"]["rejected"] == 1
    assert store.data["stats"]["pending_reviews"] == 0
    assert len(demo["vote_records"]) == 1
    assert demo["vote_records"][0]["candidate_id"] == "DEMO-CAND-001"
    assert sum(item["vote_count"] for item in store.data["candidates"]) == 1
    assert len({ballot["id"] for ballot in demo["ballots"]}) == len(demo["ballots"])
    assert store.data["stats"]["total_processed"] == (
        store.data["stats"]["valid"]
        + store.data["stats"]["rejected"]
        + store.data["stats"]["pending_reviews"]
    )
    assert legacy_session["stats"] == legacy_stats
    assert legacy_session["vote_records"] == legacy_votes
    assert store.data["election"] == legacy_election
    demo_audit = next(
        event
        for event in store.data["audit"]
        if event.get("related") == demo["vote_records"][0]["ballot_id"]
    )
    assert demo_audit["data_scope"] == "supervisor_demo"

    csv_path = folder / "demo-results.csv"
    summary_path = folder / "demo-summary.txt"
    audit_path = folder / "demo-audit.csv"
    export_results_csv(str(csv_path), dict(store.data))
    export_results_summary(str(summary_path), dict(store.data))
    export_audit_csv(str(audit_path), [demo_audit], "24-hour")
    csv_text = csv_path.read_text(encoding="utf-8")
    summary_text = summary_path.read_text(encoding="utf-8")
    assert "Supervisor-approved fictional DEMO election ledger" in csv_text
    assert "DEMO-CAND-001" in csv_text
    assert "Illustrative aggregate total" not in csv_text
    assert "SUPERVISOR-APPROVED FICTIONAL DEMO ELECTION" in summary_text
    assert "MUHAMMAD HAFIDZIN BIN MOHAMAD" in summary_text.upper()
    assert "Data scope" in audit_path.read_text(encoding="utf-8")
    assert "Supervisor DEMO" in audit_path.read_text(encoding="utf-8")

    store.set_data_scope("legacy")
    assert store.data["stats"] == legacy_stats
    assert store.data["election"] == legacy_election


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    _check_exact_slate_and_mark_regions()
    _check_scan_worker_and_display(app)
    _check_import_dialog_end_to_end(app)
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        _check_unresolved_and_ambiguous_evidence(folder)
        _check_rotated_blurred_and_multiple_marks(folder)
        _check_scope_aware_import_clearing(app, folder)
        _check_cross_scope_duplicate_protection(folder)
        _check_isolated_store_review_and_exports(folder)
    app.processEvents()
    print("supervisor ballot checks ok")


if __name__ == "__main__":
    main()
