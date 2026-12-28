from pathlib import Path

import cv2
from PIL import Image, ImageOps

from ballot_classifier_v4 import BallotClassifier
from test_physical_v4 import EXPECTED


BASE_DIR = Path(__file__).resolve().parent

CROP_DIR = (
    BASE_DIR / "debug_crops" / "line_detection"
)

METHODS = [
    "original",
    "grayscale",
    "autocontrast",
    "grayscale_autocontrast"
]


def preprocess(image, method):

    rgb = cv2.cvtColor(
        image,
        cv2.COLOR_BGR2RGB
    )

    crop = Image.fromarray(rgb)

    if method == "grayscale":

        crop = ImageOps.grayscale(crop)
        crop = crop.convert("RGB")

    elif method == "autocontrast":

        crop = ImageOps.autocontrast(
            crop,
            cutoff=1
        )

    elif method == "grayscale_autocontrast":

        crop = ImageOps.grayscale(crop)

        crop = ImageOps.autocontrast(
            crop,
            cutoff=1
        )

        crop = crop.convert("RGB")

    return crop


def test():

    classifier = BallotClassifier()

    for method in METHODS:

        print("\n" + "=" * 55)
        print("Method:", method)

        total = 0
        correct = 0
        low_confidence = 0

        for sample, labels in EXPECTED.items():

            for index, expected in enumerate(
                labels, start=1
            ):

                path = (
                    CROP_DIR /
                    f"{sample}_box_{index}.png"
                )

                image = cv2.imread(str(path))

                if image is None:
                    print("Missing:", path.name)
                    continue

                crop = preprocess(image, method)

                prediction = classifier.classify_crop(
                    crop
                )

                label = prediction["label"]
                confidence = prediction["confidence"]

                total += 1

                if confidence < 70:
                    low_confidence += 1

                if label == expected:

                    correct += 1

                else:

                    print(
                        f"FAIL: {path.name} | "
                        f"Expected: {expected} | "
                        f"Predicted: {label} | "
                        f"Confidence: {confidence:.2f}%"
                    )

        print("\nSummary:")
        print(f"Correct: {correct}/{total}")
        print(f"Incorrect: {total - correct}")
        print(f"Low confidence: {low_confidence}")

        if total > 0:

            print(
                f"Accuracy: "
                f"{correct / total * 100:.2f}%"
            )


if __name__ == "__main__":
    test()