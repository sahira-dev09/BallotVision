import cv2
import pytesseract

from PIL import Image

from app.services.ocr_service import (
    resolve_tesseract_cmd
)

from app.core.candidate_registry import (
    load_candidate_registry
)


CONFIDENCE_THRESHOLD = 85.0


def normalize_name(name):

    import re

    cleaned = re.sub(
        r"[^\w\s]|_",
        " ",
        name.upper()
    )

    return " ".join(cleaned.split())


def recognize_physical_candidate(
    image_path,
    boxes,
    selected_row
):

    result = {
        "candidate_name": None,
        "party": None,
        "candidate_id": None,
        "ocr_confidence": 0.0,
        "matched": False,
        "reason": ""
    }

    if len(boxes) != 3 or selected_row not in (1, 2, 3):

        result["reason"] = "Voting row not confirmed."
        return result

    command = resolve_tesseract_cmd(None)

    if command is None:

        result["reason"] = "Tesseract not found."
        return result

    pytesseract.pytesseract.tesseract_cmd = command

    image = cv2.imread(str(image_path))

    if image is None:

        result["reason"] = "Unable to open image."
        return result

    observations = []

    # Extract candidate names from the uploaded ballot.

    for index, (x, y, w, h) in enumerate(
        boxes, start=1
    ):

        name_left = max(0, int(x - w * 4.70))
        name_right = max(0, int(x - w * 1.05))

        name_top = y
        name_bottom = y + h

        crop = image[
            name_top:name_bottom,
            name_left:name_right
        ].copy()

        if crop.size == 0:

            result["reason"] = "Empty candidate region."
            return result

        gray = cv2.cvtColor(
            crop,
            cv2.COLOR_BGR2GRAY
        )

        clahe = cv2.createCLAHE(
            clipLimit=2.0,
            tileGridSize=(8, 8)
        )

        enhanced = clahe.apply(gray)

        crop_h, crop_w = gray.shape

        top = round(crop_h * 0.16)
        side = round(crop_w * 0.027)

        cropped = gray[
            top:crop_h,
            side:crop_w-side
        ]

        variants = {
            "CLAHE": enhanced
        }

        if cropped.size > 0:

            padded = cv2.copyMakeBorder(
                cropped,
                20, 20, 20, 20,
                cv2.BORDER_CONSTANT,
                value=255
            )

            variants["Proportional Crop"] = padded

        readings = []

        for method, processed in variants.items():

            data = pytesseract.image_to_data(
                Image.fromarray(processed),
                lang="eng",
                config="--oem 1 --psm 6",
                output_type=pytesseract.Output.DICT,
                timeout=12
            )

            words = []
            confidences = []

            for text, raw_confidence in zip(
                data["text"], data["conf"]
            ):

                word = str(text).strip()

                try:
                    confidence = float(raw_confidence)

                except (TypeError, ValueError):
                    continue

                if word and confidence >= 0:

                    words.append(word)
                    confidences.append(confidence)

            extracted_name = " ".join(words)

            mean_confidence = (
                sum(confidences) / len(confidences)
                if confidences else 0.0
            )

            readings.append({
                "method": method,
                "name": extracted_name,
                "confidence": mean_confidence
            })

        reliable = [
            item for item in readings
            if item["confidence"] >= CONFIDENCE_THRESHOLD
            and normalize_name(item["name"])
        ]

        distinct_names = {
            normalize_name(item["name"])
            for item in reliable
        }

        best = max(
            reliable or readings,
            key=lambda item: item["confidence"]
        )

        observations.append({
            "row": index,
            "name": best["name"],
            "confidence": best["confidence"],
            "method": best["method"],
            "readings": readings,
            "conflict": len(distinct_names) > 1
        })

    selected = observations[selected_row - 1]

    result["ocr_confidence"] = selected["confidence"]
    result["extracted_name"] = selected["name"]
    result["observations"] = observations

    # Reject conflicting high-confidence OCR readings.

    if any(
        item["conflict"]
        for item in observations
    ):

        result["reason"] = "Conflicting candidate OCR readings."
        return result

    # Require sufficient OCR confidence.

    if any(
        item["confidence"] < CONFIDENCE_THRESHOLD
        for item in observations
    ):

        result["reason"] = "Low candidate OCR confidence."
        return result

    # Match all three candidate names to the demo registry.

    registry = load_candidate_registry()

    if registry.dataset_type.upper() != "DEMO":

        result["reason"] = "Demo registry required."
        return result

    matches = []

    for slate in registry.slates():

        if len(slate.candidates) != 3:
            continue

        matched = all(
            candidate.ballot_position == observation["row"]
            and normalize_name(candidate.official_name)
            == normalize_name(observation["name"])

            for candidate, observation in zip(
                slate.candidates,
                observations
            )
        )

        if matched:

            matches.append(slate)

    if len(matches) != 1:

        result["reason"] = "Candidate slate not confirmed."
        return result

    candidate = next(
        item
        for item in matches[0].candidates
        if item.ballot_position == selected_row
    )

    result.update({
        "candidate_name": candidate.official_name,
        "party": candidate.party,
        "candidate_id": candidate.candidate_id,
        "matched": True,
        "reason": "Candidate matched successfully."
    })

    return result