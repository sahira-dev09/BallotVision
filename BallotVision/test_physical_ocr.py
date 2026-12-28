from pathlib import Path

import pytesseract
from PIL import Image

from app.services.ocr_service import resolve_tesseract_cmd


BASE_DIR = Path(__file__).resolve().parent

CROP_DIR = (
    BASE_DIR / "debug_crops" / "physical_ocr"
)

CONFIDENCE_THRESHOLD = 85.0

EXPECTED = [
    "MUHAMMAD HAFIDZIN BIN MOHAMAD",
    "MUHAMMAD RUZAIMAN BIN BADRUL ZAMAN",
    "MUHAMMAD HAZIQ BIN ROHAIZAN"
]


def test():

    command = resolve_tesseract_cmd(None)

    if command is None:
        print("Tesseract OCR was not found.")
        return

    pytesseract.pytesseract.tesseract_cmd = command

    print("Starting physical ballot OCR test...")
    print("Tesseract:", command)

    passed = 0

    for index, expected in enumerate(
        EXPECTED, start=1
    ):

        path = CROP_DIR / f"candidate_{index}.png"

        print("\n" + "=" * 55)
        print(f"Candidate row {index}")

        if not path.exists():
            print("Missing image:", path.name)
            continue

        with Image.open(path) as image:

            data = pytesseract.image_to_data(
                image.convert("RGB"),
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

        extracted = " ".join(words)

        mean_confidence = (
            sum(confidences) / len(confidences)
            if confidences else 0.0
        )

        matched = (
            extracted.upper() == expected.upper()
        )

        accepted = (
            matched
            and mean_confidence >= CONFIDENCE_THRESHOLD
        )

        if accepted:
            passed += 1

        print("Expected:", expected)
        print("Extracted:", extracted)
        print(f"OCR confidence: {mean_confidence:.2f}%")
        print("Name matched:", matched)
        print("Result:", "PASS" if accepted else "REVIEW")

    print("\n" + "=" * 55)
    print("PHYSICAL OCR TEST SUMMARY")
    print(f"Candidates passed: {passed}/3")


if __name__ == "__main__":
    test()