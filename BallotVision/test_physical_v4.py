from pathlib import Path

import cv2
from PIL import Image

from ballot_classifier_v4 import BallotClassifier

from app.services.pen_colour import detect_pen_colour


BASE_DIR = Path(__file__).resolve().parent

CROP_DIR = (
    BASE_DIR / "debug_crops" / "line_detection"
)

EXPECTED = {
    "blank_ballot": [
        "empty", "empty", "empty"
    ],
    "marked_ballot_a": [
        "cross", "empty", "empty"
    ],
    "marked_ballot_b": [
        "empty", "cross", "empty"
    ],
    "marked_ballot_c_retake": [
        "empty", "empty", "cross"
    ],
    "black_cross": [
        "cross", "empty", "empty"
    ],
    "red_cross": [
        "cross", "empty", "empty"
    ],
    "inappropriate_mark": [
        "empty", "empty", "invalid_symbol"
    ],
    "unclear_cross": [
        "empty", "uncertain", "empty"
    ],
    "multiple_crosses": [
        "cross", "cross", "empty"
    ]
}


def test():

    print("Loading MobileNetV2 V4...")

    classifier = BallotClassifier()

    total = 0
    correct = 0
    low_confidence = 0
    missing = 0

    for sample, expected_labels in EXPECTED.items():

        print("\n" + "=" * 55)
        print("Testing:", sample)

        for index, expected in enumerate(
            expected_labels, start=1
        ):

            path = (
                CROP_DIR / f"{sample}_box_{index}.png"
            )

            image = cv2.imread(str(path))

            if image is None:
                print("Missing image:", path.name)
                missing += 1
                continue

            colour_result = detect_pen_colour(image)

            rgb = cv2.cvtColor(
                image,
                cv2.COLOR_BGR2RGB
            )

            crop = Image.fromarray(rgb)

            prediction = classifier.classify_crop(crop)

            label = prediction["label"]
            confidence = prediction["confidence"]

            matched = label == expected

            total += 1

            if matched:
                correct += 1

            if confidence < 70:
                low_confidence += 1

            result = "PASS" if matched else "FAIL"

            print(f"\nBox {index}:")
            print(f"  Expected:   {expected}")
            print(f"  Predicted:  {label}")
            print(f"  Confidence: {confidence:.2f}%")
            print(f"  Pen colour: {colour_result['colour']}")
            print(f"  Result:     {result}")

    print("\n" + "=" * 55)
    print("PHYSICAL BALLOT TEST SUMMARY")
    print("=" * 55)

    print(f"Total boxes tested: {total}")
    print(f"Correct predictions: {correct}")
    print(f"Incorrect predictions: {total - correct}")
    print(f"Low confidence predictions: {low_confidence}")
    print(f"Missing crops: {missing}")

    if total > 0:
        accuracy = correct / total * 100
        print(f"Physical box accuracy: {accuracy:.2f}%")


if __name__ == "__main__":
    test()