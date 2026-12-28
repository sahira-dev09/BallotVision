import cv2
from PIL import Image, ImageOps

from ballot_classifier_v5 import BallotClassifier

from app.services.physical_ballot import (
    extract_boxes_from_lines,
    crop_voting_boxes
)

from app.services.pen_colour import (
    detect_pen_colour
)

from app.services.physical_classification import (
    classify_physical_ballot
)

from app.services.physical_candidate_ocr import (
    recognize_physical_candidate
)


_classifier = None


def _classify_single_image(image_path):

    global _classifier

    image_path = str(image_path)

    detection = extract_boxes_from_lines(
        image_path
    )

    boxes = detection["boxes"]

    predictions = []

    if len(boxes) == 3:

        if _classifier is None:
            _classifier = BallotClassifier()

        crops = crop_voting_boxes(
            image_path,
            boxes
        )

        for index, crop in enumerate(
            crops, start=1
        ):

            colour = detect_pen_colour(crop)

            rgb = cv2.cvtColor(
                crop,
                cv2.COLOR_BGR2RGB
            )

            pil_image = Image.fromarray(rgb)

            grayscale = ImageOps.grayscale(
                pil_image
            ).convert("RGB")

            prediction = _classifier.classify_crop(
                grayscale
            )

            predictions.append({
                "row": index,
                "label": prediction["label"],
                "confidence": prediction["confidence"],
                "colour": colour["colour"]
            })

    result = classify_physical_ballot(
        predictions
    )

    candidate_result = {
        "candidate_name": None,
        "party": None,
        "candidate_id": None,
        "ocr_confidence": 0.0,
        "matched": False,
        "reason": "No confirmed valid selection."
    }

    # Identify candidate only for a valid mark prediction.

    if (
        result["status"].upper() == "VALID"
        and result["selected_row"] in (1, 2, 3)
    ):

        try:

            candidate_result = recognize_physical_candidate(
                image_path,
                boxes,
                result["selected_row"]
            )

        except Exception as error:

            candidate_result["reason"] = (
                f"Candidate OCR failed: {error}"
            )

    status = result["status"]
    reason = result["reason"]

    # Require candidate confirmation before returning
    # a complete valid prototype result.

    if (
        status.upper() == "VALID"
        and not candidate_result["matched"]
    ):

        status = "REVIEW"
        reason = candidate_result["reason"]

    return {
        "model": "MobileNetV2 V5",
        "status": status,
        "reason": reason,
        "mark_status": result["status"],
        "selected_row": result["selected_row"],
        "detected_boxes": len(boxes),
        "boxes": predictions,

        "candidate_name": candidate_result["candidate_name"],
        "party": candidate_result["party"],
        "candidate_id": candidate_result["candidate_id"],
        "ocr_confidence": candidate_result["ocr_confidence"],
        "candidate_matched": candidate_result["matched"],
        "ocr_reason": candidate_result["reason"],
        "candidate_observations": candidate_result.get(
            "observations", []
        ),

        "experimental": True
    }


def classify_physical_image(image_path):
    """Compare original and aligned DEMO ballot evidence."""

    from copy import deepcopy
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from app.services.ballot_alignment import align_ballot

    original = _classify_single_image(image_path)

    final = deepcopy(original)

    final["processing_method"] = "Original"
    final["alignment_applied"] = False
    final["alignment_reason"] = ""
    final["original_evidence"] = deepcopy(original)
    final["aligned_evidence"] = None

    try:

        alignment = align_ballot(image_path)

        final["alignment_reason"] = alignment["reason"]

        if not alignment["aligned"]:
            return final

        with TemporaryDirectory(
            prefix="ballotvision_"
        ) as folder:

            aligned_path = Path(folder) / "aligned.png"

            saved = cv2.imwrite(
                str(aligned_path),
                alignment["image"]
            )

            if not saved:

                final["alignment_reason"] = (
                    "Unable to save temporary aligned image."
                )

                return final

            aligned = _classify_single_image(
                str(aligned_path)
            )

        final["alignment_applied"] = True
        final["aligned_evidence"] = deepcopy(aligned)

    except Exception as error:

        final["alignment_reason"] = (
            f"Alignment processing failed: {error}"
        )

        return final

    original_complete = (
        original["detected_boxes"] == 3
    )

    aligned_complete = (
        aligned["detected_boxes"] == 3
    )

    # Preserve original evidence if alignment loses boxes.

    if not aligned_complete:

        final["alignment_reason"] = (
            "Aligned voting boxes not confirmed."
        )

        return final

    # A newly detected layout requires human inspection.

    if not original_complete:

        final["status"] = "REVIEW"

        final["reason"] = (
            "Voting boxes detected after alignment. "
            "Human inspection required."
        )

        final["processing_method"] = (
            "Alignment assisted review"
        )

        return final

    # Compare individual mark and colour predictions.

    original_marks = [
        (
            box["row"],
            box["label"],
            box["colour"]
        )
        for box in original["boxes"]
    ]

    aligned_marks = [
        (
            box["row"],
            box["label"],
            box["colour"]
        )
        for box in aligned["boxes"]
    ]

    same_marks = (
        original_marks == aligned_marks
        and original["mark_status"] == aligned["mark_status"]
        and original["selected_row"] == aligned["selected_row"]
    )

    same_candidate = (
        original["candidate_id"] == aligned["candidate_id"]
        and original["candidate_matched"]
        == aligned["candidate_matched"]
    )

    same_status = (
        original["status"] == aligned["status"]
    )

    if same_marks and same_candidate and same_status:

        final["processing_method"] = (
            "Original and aligned agreement"
        )

        return final

    # Never resolve disagreement by confidence alone.

    final["status"] = "REVIEW"

    final["reason"] = (
        "Original and aligned image predictions differ. "
        "Human verification required."
    )

    final["processing_method"] = (
        "Conflicting image evidence"
    )

    final["candidate_name"] = None
    final["candidate_id"] = None
    final["party"] = None
    final["candidate_matched"] = False

    return final
