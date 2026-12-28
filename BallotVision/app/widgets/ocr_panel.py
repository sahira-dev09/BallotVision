"""Officer view of one image: Negeri, DUN, and the marked candidate.

The raw OCR string stays in the stored fields. It is not shown here.
"""

from PySide6.QtWidgets import QLabel, QVBoxLayout, QGridLayout, QWidget

from app.core.candidates import build_candidate_records
from app.core.constituencies import dun_applicable, find_state
from app.services.location_match import HIGH, NOT_DETECTED
from app.services.mark_recognition import (
    NOT_DETECTED as MARK_NOT_DETECTED,
)
from app.services.mark_recognition import (
    REASON_LOCATION,
    REASON_MULTIPLE,
    REASON_NONE,
    REASON_OCR,
    REASON_OTHER_DUN,
    REASON_OUTSIDE,
    REASON_UNAVAILABLE,
    REASON_UNCLEAR,
    REASON_UNMATCHED,
    STATUS_UNAVAILABLE,
    MarkResult,
    adjudicate,
)
from app.services.ocr_service import BallotReading
from app.services.supervisor_ballot import supervisor_fields
from app.widgets.components import StatusBadge

NOT_DETECTED_LABEL = "Not Detected"
_BADGE_TEXT = {
    "High confidence": "High Confidence",
    "Low confidence": "Low Confidence",
    NOT_DETECTED: "Not Detected",
}
_REASON_TEXT = {
    REASON_LOCATION: "Location could not be verified.",
    REASON_OCR: "Location could not be verified.",
    REASON_NONE: "No candidate mark detected.",
    REASON_MULTIPLE: "Multiple candidate marks detected.",
    REASON_UNMATCHED: "Candidate could not be matched to the official candidate list.",
    REASON_OTHER_DUN: "Candidate could not be matched to the official candidate list.",
    REASON_UNCLEAR: "Candidate mark recognition is uncertain.",
    REASON_OUTSIDE: "Candidate mark recognition is uncertain.",
    REASON_UNAVAILABLE: "Candidate mark recognition is uncertain.",
}


def fields_from_reading(reading: BallotReading, *, source_path: str = "") -> dict:
    """Turn one OCR reading into ballot fields. Empty text is not a successful read.

    A Negeri or DUN is stored only when that part of the match is high confidence.
    """
    text = (reading.ocr.text or "").strip() if reading.ocr.ok else ""
    if reading.ocr.ok and text:
        ocr_status = "Read"
        error = ""
        location = reading.location
        match_status = location.status
        match_reason = location.reason
        if location.status == HIGH and location.negeri_status == HIGH:
            negeri = location.negeri or ""
        else:
            negeri = ""
        if location.status == HIGH and location.dun_status == HIGH:
            dun_code = location.dun_code or ""
            dun_name = location.dun_name or ""
        else:
            dun_code = dun_name = ""
    elif reading.ocr.ok:
        ocr_status = "No text"
        error = "No text was extracted."
        match_status = NOT_DETECTED
        match_reason = error
        negeri = dun_code = dun_name = ""
    else:
        ocr_status = "Failed"
        error = reading.ocr.error or "OCR failed."
        match_status = NOT_DETECTED
        match_reason = error
        negeri = dun_code = dun_name = ""
        text = ""
    return {
        "source_path": source_path,
        "ocr_text": text,
        "ocr_status": ocr_status,
        "ocr_error": error,
        "suggested_negeri": negeri,
        "suggested_dun_code": dun_code,
        "suggested_dun_name": dun_name,
        "match_status": match_status,
        "match_reason": match_reason,
        "confirmed_negeri": "",
        "confirmed_dun_code": "",
        "confirmed_dun_name": "",
        "mark_status": "",
        "mark_confidence": "",
        "mark_reason": "",
        "mark_row_text": "",
    }


def fields_from_inspection(reading: BallotReading, mark: MarkResult, *, source_path: str = "") -> dict:
    """Location fields and mark fields stay independent."""
    if reading.supervisor is not None:
        return supervisor_fields(reading.supervisor, source_path=source_path)
    fields = fields_from_reading(reading, source_path=source_path)
    fields["mark_status"] = mark.status
    fields["mark_confidence"] = mark.confidence
    fields["mark_reason"] = mark.reason
    fields["mark_row_text"] = mark.row_text
    fields["mark_diagnosis"] = mark.diagnosis
    return fields


def officer_view(fields: dict) -> dict:
    """Labels for the panel. A candidate appears only when the marked row matches the DUN list."""
    negeri = (fields.get("suggested_negeri") or "").strip()
    dun = f"{fields.get('suggested_dun_code') or ''} {fields.get('suggested_dun_name') or ''}".strip()
    if fields.get("ocr_status") in {"", "Reading"} or not fields.get("mark_status"):
        return {"negeri": negeri, "dun": dun, "candidate": "", "reason": "", "diagnosis": ""}
    mark = MarkResult(
        status=fields.get("mark_status") or STATUS_UNAVAILABLE,
        confidence=fields.get("mark_confidence") or MARK_NOT_DETECTED,
        row_text=fields.get("mark_row_text") or "",
        box_count=0,
        marked_boxes=1 if fields.get("mark_status") == "single" else 0,
        reason=fields.get("mark_reason") or "",
    )
    state = find_state(negeri) if negeri else None
    official = []
    if negeri and fields.get("suggested_dun_code"):
        official = build_candidate_records(
            state_code=state["code"] if state else "—",
            dun_code=fields.get("suggested_dun_code") or "",
        )
    outcome = adjudicate(
        ocr_ok=fields.get("ocr_status") not in {"", "Failed"},
        location_status=fields.get("match_status") or "",
        negeri=negeri,
        dun_code=fields.get("suggested_dun_code") or "",
        dun_applicable_seat=bool(negeri) and dun_applicable(negeri),
        mark=mark,
        official=official,
    )
    candidate = outcome.candidate_name if outcome.counted else ""
    reason = "" if outcome.counted else _REASON_TEXT.get(outcome.reason, outcome.reason)
    diagnosis = outcome.diagnosis or fields.get("mark_diagnosis") or ""
    return {"negeri": negeri, "dun": dun, "candidate": candidate, "reason": reason, "diagnosis": diagnosis}


class OcrDetailPanel(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.path = ""
        self._fields: dict = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)

        negeri_caption = QLabel("Negeri")
        negeri_caption.setObjectName("fieldCaption")
        self.detected_negeri = QLabel(NOT_DETECTED_LABEL)
        self.detected_negeri.setObjectName("detectedNegeri")
        self.detected_negeri.setWordWrap(True)
        dun_caption = QLabel("DUN")
        dun_caption.setObjectName("fieldCaption")
        self.detected_dun = QLabel(NOT_DETECTED_LABEL)
        self.detected_dun.setObjectName("detectedDun")
        self.detected_dun.setWordWrap(True)
        candidate_caption = QLabel("Candidate")
        candidate_caption.setObjectName("fieldCaption")
        self.detected_candidate = QLabel(NOT_DETECTED_LABEL)
        self.detected_candidate.setObjectName("detectedCandidate")
        self.detected_candidate.setWordWrap(True)
        self.detection_reason = QLabel("")
        self.detection_reason.setObjectName("detectionReason")
        self.detection_reason.setWordWrap(True)
        self.detection_diagnosis = QLabel("")
        self.detection_diagnosis.setObjectName("detectionDiagnosis")
        self.detection_diagnosis.setWordWrap(True)
        self.supervisor_details = QLabel("")
        self.supervisor_details.setObjectName("supervisorBallotDetails")
        self.supervisor_details.setWordWrap(True)
        self.supervisor_details.setVisible(False)
        location_grid = QGridLayout()
        location_grid.setHorizontalSpacing(12)
        location_grid.setVerticalSpacing(2)

        location_grid.addWidget(negeri_caption, 0, 0)
        location_grid.addWidget(dun_caption, 0, 1)

        location_grid.addWidget(self.detected_negeri, 1, 0)
        location_grid.addWidget(self.detected_dun, 1, 1)

        location_grid.setColumnStretch(0, 1)
        location_grid.setColumnStretch(1, 1)

        layout.addLayout(location_grid)
        layout.addWidget(candidate_caption)
        layout.addWidget(self.detected_candidate)
        layout.addWidget(self.detection_reason)
        layout.addWidget(self.detection_diagnosis)
        layout.addWidget(self.supervisor_details)

        location_caption = QLabel("Location confidence")
        location_caption.setObjectName("fieldCaption")
        self.match_badge = StatusBadge("Not Detected", "neutral")
        self.match_badge.setObjectName("ocrMatch")
        mark_caption = QLabel("Candidate mark confidence")
        mark_caption.setObjectName("fieldCaption")
        self.mark_badge = StatusBadge("Not Detected", "neutral")
        self.mark_badge.setObjectName("markConfidence")
        confidence_grid = QGridLayout()
        confidence_grid.setHorizontalSpacing(12)
        confidence_grid.setVerticalSpacing(2)

        confidence_grid.addWidget(location_caption, 0, 0)
        confidence_grid.addWidget(mark_caption, 0, 1)

        confidence_grid.addWidget(self.match_badge, 1, 0)
        confidence_grid.addWidget(self.mark_badge, 1, 1)

        confidence_grid.setColumnStretch(0, 1)
        confidence_grid.setColumnStretch(1, 1)

        layout.addLayout(confidence_grid)

        self.ai_details = QLabel("")
        self.ai_details.setWordWrap(True)
        self.ai_details.setStyleSheet("color: #22D3EE;")
        self.ai_details.hide()
        layout.addWidget(self.ai_details)

    def show_ai_result(self, path, result):
        self.ai_details.clear()
        self.ai_details.hide()

        if not result:
            return

        if str(path) != str(self.path):
            return

        if result.get("model") != "MobileNetV2 V5":
            return

        lines = [
            "AI-assisted recognition (DEMO)",
            "",
            f"AI prediction: {result.get('status', 'Unknown')}"
        ]

        if result.get("candidate_matched"):
            lines.extend([
                "",
                f"Candidate: {result.get('candidate_name')}",
                f"Political party: {result.get('party')} (DEMO)",
                f"Candidate ID: {result.get('candidate_id')}",
                f"OCR confidence: {result.get('ocr_confidence', 0):.2f}%"
            ])

            selected = result.get("selected_row")

            for box in result.get("boxes", []):
                if box.get("row") == selected:
                    lines.append(
                        f"Mark confidence: {box['confidence']:.2f}%"
                    )
        else:
            lines.append("Candidate: Not confirmed")

        lines.extend([
            "",
            "Pending human verification.",
            "AI prediction only. No vote counted."
        ])

        self.ai_details.setText("\n".join(line for line in lines if line))
        self.ai_details.show()


    def load(self, path: str, fields: dict) -> None:
        if str(path) != str(self.path):
            self.ai_details.clear()
            self.ai_details.hide()

        self.path = path
        self._fields = dict(fields)
        self._show_match(fields)

    def apply_reading(self, path: str, reading: BallotReading) -> dict:
        fields = fields_from_reading(reading, source_path=path)
        if path == self.path:
            self.load(path, fields)
        return fields

    def apply_inspection(self, path: str, reading: BallotReading, mark: MarkResult) -> dict:
        fields = fields_from_inspection(reading, mark, source_path=path)
        if path == self.path:
            self.load(path, fields)
        return fields

    def snapshot(self) -> dict:
        fields = dict(self._fields)
        fields["source_path"] = self.path
        return fields

    def _show_match(self, fields: dict) -> None:
        if fields.get("ballot_profile") == "supervisor_three_row":
            rows = fields.get("candidate_rows") or []
            row_lines = [
                f"Row {row['row_position']}: {row['text'] or 'Unreadable'} "
                f"({row['confidence']:.1f}% OCR)"
                if isinstance(row.get("confidence"), (int, float))
                else f"Row {row['row_position']}: {row['text'] or 'Unreadable'} (confidence unavailable)"
                for row in rows
            ]
            election = fields.get("identified_election_id") or "Unresolved"
            negeri = fields.get("identified_negeri_code") or "Unresolved"
            dun = fields.get("identified_dun_code") or "Unresolved"
            status = fields.get("slate_match_status") or "unresolved"
            reason = fields.get("supervisor_review_reason") or fields.get("slate_match_reason") or ""
            self.detected_negeri.setText(f"{negeri} (DEMO)" if negeri != "Unresolved" else negeri)
            self.detected_dun.setText(f"{dun} (DEMO)" if dun != "Unresolved" else dun)
            self.detected_candidate.setText(
                fields.get("supervisor_candidate_name") or NOT_DETECTED_LABEL
            )
            self.detection_reason.setText(
                f"Automatically identified election: {election} · Slate: {status}"
            )
            self.detection_diagnosis.setText(reason)
            self.supervisor_details.setText("\n".join(row_lines))
            self.supervisor_details.setVisible(True)
            self.match_badge.set_kind(
                "warning" if fields.get("supervisor_review_required") else "success",
                "Manual Review Required"
                if fields.get("supervisor_review_required")
                else "DEMO Slate Matched",
            )
            mark_status = fields.get("mark_confidence") or MARK_NOT_DETECTED
            mark_kind = {"High confidence": "success", "Low confidence": "warning"}.get(mark_status, "neutral")
            self.mark_badge.set_kind(mark_kind, _BADGE_TEXT.get(mark_status, "Not Detected"))
            return
        self.supervisor_details.clear()
        self.supervisor_details.setVisible(False)
        status = fields.get("match_status") or NOT_DETECTED
        kind = {"High confidence": "success", "Low confidence": "warning"}.get(status, "neutral")
        self.match_badge.set_kind(kind, _BADGE_TEXT.get(status, "Not Detected"))
        view = officer_view(fields)
        self.detected_negeri.setText(view["negeri"] or NOT_DETECTED_LABEL)
        self.detected_dun.setText(view["dun"] or NOT_DETECTED_LABEL)
        self.detected_candidate.setText(view["candidate"] or NOT_DETECTED_LABEL)
        self.detection_reason.setText(view["reason"])
        self.detection_diagnosis.setText(view.get("diagnosis") or "")
        mark_status = fields.get("mark_confidence") or MARK_NOT_DETECTED
        mark_kind = {"High confidence": "success", "Low confidence": "warning"}.get(mark_status, "neutral")
        self.mark_badge.set_kind(mark_kind, _BADGE_TEXT.get(mark_status, "Not Detected"))
