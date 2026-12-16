"""Inspection pipeline for the supervisor-approved three-row demo ballot."""

from __future__ import annotations

import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from app.core.candidate_registry import CandidateRegistry, load_candidate_registry
from app.services import ocr_service
from app.services.ballot_profiles import (
    SUPERVISOR_THREE_ROW_PROFILE,
    normalize_supervisor_page,
    supervisor_pixel_regions,
)
from app.services.candidate_match import (
    CandidateNameObservation,
    CandidateSlateMatch,
    SlateMatchStatus,
    match_candidate_slate,
)
from app.services.mark_recognition import MarkResult, _mark_in_box
from app.services.ocr_service import INSPECTION_LIMIT_SECONDS, resolve_tesseract_cmd
from app.services.location_match import NOT_DETECTED, LocationMatch
from app.services.ocr_service import BallotReading, OcrResult

OCR_CONFIDENCE_THRESHOLD = 85.0
PROFILE_SCORE_THRESHOLD = 0.62


@dataclass(frozen=True)
class CandidateRowOCR:
    row_position: int
    text: str
    confidence: float | None
    issue: str = ""


@dataclass(frozen=True)
class SupervisorMarkResult:
    status: str
    confidence: str
    marked_row_position: int | None
    marked_row_positions: tuple[int, ...]
    reason: str


@dataclass(frozen=True)
class SupervisorBallotInspection:
    profile_id: str
    normalized_image: QImage
    rotation_degrees: int
    profile_score: float
    rows: tuple[CandidateRowOCR, ...]
    slate_match: CandidateSlateMatch
    mark: SupervisorMarkResult
    countable_candidate_id: str
    countable_candidate_name: str
    review_required: bool
    review_reason: str
    dataset_type: str


def inspect_supervisor_ballot(
    image_path: str | Path,
    *,
    registry: CandidateRegistry | None = None,
    tesseract_cmd: str | None = None,
    deadline: float | None = None,
) -> SupervisorBallotInspection:
    """Inspect one approved-layout ballot without writing to Store or counting votes."""
    if deadline is None:
        deadline = time.monotonic() + INSPECTION_LIMIT_SECONDS
    image = QImage(str(image_path))
    if image.isNull():
        return _unreadable_inspection("The image could not be opened.")

    normalized, rotation, profile_score = normalize_supervisor_page(image)
    if normalized.isNull():
        return _unreadable_inspection("The image could not be normalized.")

    rows = _read_candidate_rows(
        normalized,
        deadline=deadline,
        tesseract_cmd=tesseract_cmd,
    )
    observations = tuple(
        CandidateNameObservation(
            row_position=row.row_position,
            text=row.text,
            ocr_confidence=row.confidence,
        )
        for row in rows
    )
    candidate_registry = registry or load_candidate_registry()
    slate_match = match_candidate_slate(observations, candidate_registry, expected_rows=3)
    mark = _recognize_supervisor_mark(normalized)
    low_confidence_rows = [
        row.row_position
        for row in rows
        if row.confidence is None or row.confidence < OCR_CONFIDENCE_THRESHOLD
    ]

    reason = ""
    candidate_id = ""
    candidate_name = ""
    if profile_score < PROFILE_SCORE_THRESHOLD:
        reason = "The supervisor ballot row layout could not be verified confidently."
    elif any(row.issue for row in rows):
        reason = next(row.issue for row in rows if row.issue)
    elif low_confidence_rows:
        positions = ", ".join(str(position) for position in low_confidence_rows)
        reason = (
            f"OCR confidence is below {OCR_CONFIDENCE_THRESHOLD:.0f}% for candidate row(s) "
            f"{positions}; officer review is required."
        )
    elif slate_match.status != SlateMatchStatus.MATCHED or slate_match.slate is None:
        reason = slate_match.reason
    elif mark.status != "single" or mark.marked_row_position is None:
        reason = mark.reason
    else:
        position = mark.marked_row_position
        candidate = next(
            (
                item
                for item in slate_match.slate.candidates
                if item.ballot_position == position
            ),
            None,
        )
        if candidate is None or not candidate.candidate_id.strip():
            reason = "The marked row has no unique registered candidate ID."
        else:
            candidate_id = candidate.candidate_id
            candidate_name = candidate.official_name

    return SupervisorBallotInspection(
        profile_id=SUPERVISOR_THREE_ROW_PROFILE.profile_id,
        normalized_image=normalized,
        rotation_degrees=rotation,
        profile_score=profile_score,
        rows=rows,
        slate_match=slate_match,
        mark=mark,
        countable_candidate_id=candidate_id,
        countable_candidate_name=candidate_name,
        review_required=bool(reason),
        review_reason=reason,
        dataset_type=candidate_registry.dataset_type,
    )


def supervisor_reading(
    inspection: SupervisorBallotInspection,
) -> tuple[BallotReading, MarkResult]:
    """Adapt profile inspection to the established scan-worker payload shape."""
    extracted_text = "\n".join(row.text for row in inspection.rows if row.text)
    confidence_values = [
        row.confidence for row in inspection.rows if row.confidence is not None
    ]
    ocr_ok = len(inspection.rows) == 3 and all(row.text for row in inspection.rows)
    ocr = OcrResult(
        ok=ocr_ok,
        text=extracted_text,
        languages=("eng",),
        mean_confidence=(
            sum(confidence_values) / len(confidence_values) if confidence_values else None
        ),
        error=inspection.review_reason if not ocr_ok else "",
        error_code="" if ocr_ok else "candidate_row_ocr_incomplete",
        thread_id=threading.get_ident(),
    )
    location = LocationMatch(
        negeri=(
            inspection.slate_match.slate.negeri_code
            if inspection.slate_match.slate is not None
            else None
        ),
        negeri_code=(
            inspection.slate_match.slate.negeri_code
            if inspection.slate_match.slate is not None
            else None
        ),
        dun_code=(
            inspection.slate_match.slate.dun_code
            if inspection.slate_match.slate is not None
            else None
        ),
        dun_name=(
            inspection.slate_match.slate.dun_code
            if inspection.slate_match.slate is not None
            else None
        ),
        status=NOT_DETECTED,
        negeri_status=NOT_DETECTED,
        dun_status=NOT_DETECTED,
        reason=inspection.review_reason or inspection.slate_match.reason,
    )
    mark_status = inspection.mark.status
    mark = MarkResult(
        status=mark_status,
        confidence=inspection.mark.confidence,
        row_text=(
            next(
                (
                    row.text
                    for row in inspection.rows
                    if row.row_position == inspection.mark.marked_row_position
                ),
                "",
            )
        ),
        box_count=3,
        marked_boxes=len(inspection.mark.marked_row_positions),
        reason=inspection.mark.reason or inspection.review_reason,
        diagnosis="Supervisor profile voting-area recognition.",
    )
    return BallotReading(ocr=ocr, location=location, supervisor=inspection), mark


def supervisor_fields(
    inspection: SupervisorBallotInspection,
    *,
    source_path: str = "",
) -> dict:
    """Return display and Store fields without representing DEMO data as SPR data."""
    slate = inspection.slate_match.slate
    return {
        "source_path": source_path,
        "ocr_text": "\n".join(row.text for row in inspection.rows),
        "ocr_status": (
            "Read" if len(inspection.rows) == 3 and all(row.text for row in inspection.rows)
            else "Failed"
        ),
        "ocr_error": inspection.review_reason if inspection.review_required else "",
        "suggested_negeri": slate.negeri_code if slate else "",
        "suggested_dun_code": slate.dun_code if slate else "",
        "suggested_dun_name": slate.dun_code if slate else "",
        "match_status": (
            "Automatically identified (DEMO)"
            if slate is not None
            else "Not detected"
        ),
        "match_reason": inspection.slate_match.reason,
        "confirmed_negeri": "",
        "confirmed_dun_code": "",
        "confirmed_dun_name": "",
        "mark_status": inspection.mark.status,
        "mark_confidence": inspection.mark.confidence,
        "mark_reason": inspection.mark.reason or inspection.review_reason,
        "mark_row_text": (
            next(
                (
                    row.text
                    for row in inspection.rows
                    if row.row_position == inspection.mark.marked_row_position
                ),
                "",
            )
        ),
        "mark_diagnosis": "Voting marks were inspected only inside the designated voting boxes.",
        "ballot_profile": inspection.profile_id,
        "candidate_rows": [
            {
                "row_position": row.row_position,
                "text": row.text,
                "confidence": row.confidence,
                "issue": row.issue,
            }
            for row in inspection.rows
        ],
        "slate_match_status": inspection.slate_match.status.value,
        "slate_match_reason": inspection.slate_match.reason,
        "slate_match_score": inspection.slate_match.match_score,
        "slate_matching_keys": [
            list(key) for key in inspection.slate_match.matching_slate_keys
        ],
        "identified_election_id": slate.election_id if slate else "",
        "identified_negeri_code": slate.negeri_code if slate else "",
        "identified_dun_code": slate.dun_code if slate else "",
        "identified_dataset_type": inspection.dataset_type,
        "profile_score": inspection.profile_score,
        "rotation_degrees": inspection.rotation_degrees,
        "supervisor_marked_row": inspection.mark.marked_row_position,
        "supervisor_marked_rows": list(inspection.mark.marked_row_positions),
        "supervisor_candidate_id": inspection.countable_candidate_id,
        "supervisor_candidate_name": inspection.countable_candidate_name,
        "supervisor_review_required": inspection.review_required,
        "supervisor_review_reason": inspection.review_reason,
    }


def _read_candidate_rows(
    image: QImage,
    *,
    deadline: float,
    tesseract_cmd: str | None,
) -> tuple[CandidateRowOCR, ...]:
    try:
        import pytesseract
    except ImportError:
        return tuple(
            CandidateRowOCR(position, "", None, "The pytesseract package is not installed.")
            for position in range(1, 4)
        )

    command = resolve_tesseract_cmd(tesseract_cmd)
    if command is None or not Path(command).is_file():
        return tuple(
            CandidateRowOCR(position, "", None, "Tesseract OCR was not found.")
            for position in range(1, 4)
        )

    rows: list[CandidateRowOCR] = []
    regions = supervisor_pixel_regions(image)
    with ocr_service._LOCK:
        pytesseract.pytesseract.tesseract_cmd = command
        for position, (name_bounds, _) in enumerate(regions, start=1):
            if ocr_service._seconds_left(deadline, 12) < 1:
                rows.append(
                    CandidateRowOCR(position, "", None, "OCR timed out before all rows were read.")
                )
                continue
            x0, y0, x1, y1 = name_bounds
            crop = image.copy(x0, y0, x1 - x0, y1 - y0)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
                crop_path = Path(handle.name)
            try:
                if not crop.save(str(crop_path)):
                    rows.append(
                        CandidateRowOCR(position, "", None, "Could not prepare the candidate row for OCR.")
                    )
                    continue
                data = pytesseract.image_to_data(
                    str(crop_path),
                    lang="eng",
                    config="--oem 1 --psm 6",
                    output_type=pytesseract.Output.DICT,
                    timeout=ocr_service._seconds_left(deadline, 12),
                )
                words: list[str] = []
                confidences: list[float] = []
                for text, raw_confidence in zip(data["text"], data["conf"]):
                    word = str(text).strip()
                    try:
                        confidence = float(raw_confidence)
                    except (TypeError, ValueError):
                        continue
                    if word and confidence >= 0:
                        words.append(word)
                        confidences.append(confidence)
                rows.append(
                    CandidateRowOCR(
                        position,
                        " ".join(words),
                        sum(confidences) / len(confidences) if confidences else None,
                        "" if words else f"OCR could not read candidate row {position}.",
                    )
                )
            except pytesseract.TesseractNotFoundError:
                rows.append(
                    CandidateRowOCR(position, "", None, "Tesseract OCR could not be started.")
                )
            except pytesseract.TesseractError as exc:
                message = getattr(exc, "message", "") or str(exc)
                rows.append(
                    CandidateRowOCR(position, "", None, f"OCR failed for candidate row {position}: {message}")
                )
            except RuntimeError as exc:
                rows.append(
                    CandidateRowOCR(position, "", None, f"OCR failed for candidate row {position}: {exc}")
                )
            finally:
                crop_path.unlink(missing_ok=True)
    return tuple(rows)


def _recognize_supervisor_mark(image: QImage) -> SupervisorMarkResult:
    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    clear_rows: list[int] = []
    uncertain_rows: list[int] = []
    for position, (_, vote_bounds) in enumerate(
        supervisor_pixel_regions(gray), start=1
    ):
        x0, y0, x1, y1 = vote_bounds
        kind = _mark_in_box(gray, QRect(x0, y0, x1 - x0, y1 - y0))
        if kind == "clear":
            clear_rows.append(position)
        elif kind in {"faint", "partial"}:
            uncertain_rows.append(position)
    marked_rows = tuple(sorted((*clear_rows, *uncertain_rows)))
    if len(clear_rows) == 1 and not uncertain_rows:
        return SupervisorMarkResult(
            "single",
            "High confidence",
            clear_rows[0],
            marked_rows,
            "",
        )
    if len(marked_rows) > 1:
        return SupervisorMarkResult(
            "multiple",
            "Low confidence",
            None,
            marked_rows,
            "More than one voting area contains a clear or uncertain mark.",
        )
    if uncertain_rows:
        return SupervisorMarkResult(
            "unclear",
            "Low confidence",
            None,
            marked_rows,
            "The mark in the voting area is unclear.",
        )
    return SupervisorMarkResult(
        "none",
        "Not detected",
        None,
        (),
        "No clear X mark was detected in a designated voting area.",
    )


def _unreadable_inspection(reason: str) -> SupervisorBallotInspection:
    empty_match = match_candidate_slate((), CandidateRegistry(()), expected_rows=3)
    return SupervisorBallotInspection(
        profile_id=SUPERVISOR_THREE_ROW_PROFILE.profile_id,
        normalized_image=QImage(),
        rotation_degrees=0,
        profile_score=0.0,
        rows=(),
        slate_match=empty_match,
        mark=SupervisorMarkResult(
            "unavailable",
            "Not detected",
            None,
            (),
            reason,
        ),
        countable_candidate_id="",
        countable_candidate_name="",
        review_required=True,
        review_reason=reason,
        dataset_type="unavailable",
    )
