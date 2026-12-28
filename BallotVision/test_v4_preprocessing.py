from pathlib import Path

import cv2
from PIL import Image

from ballot_classifier_v4 import BallotClassifier
from test_physical_v4 import EXPECTED


BASE_DIR = Path(__file__).resolve().parent

CROP_DIR = (
    BASE_DIR / "debug_crops" / "line_detection"
)

MARGINS = [0.00, 0.03, 0.06, 0.09]


def remove_border(image, margin):

    height, width = image.shape[:2]

    mx = int(width * margin)
    my = int(height * margin)

    return image[
        my:height - my,
        mx:width - mx
    ].copy()


def classify(classifier, image):

    rgb = cv2.cvtColor(
        image,
        cv2.COLOR_BGR2RGB
    )

    crop = Image.fromarray(rgb)

    return classifier.classify_crop(crop)


def test():

    classifier = BallotClassifier()

    for margin in MARGINS:

        print("\n" + "=" * 55)
        print(f"Border removal: {margin * 100:.0f}%")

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

                cleaned = remove_border(
                    image,
                    margin
                )

                prediction = classify(
                    classifier,
                    cleaned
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