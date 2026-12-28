from pathlib import Path

import cv2
from PIL import Image, ImageOps

from ballot_classifier_v4 import BallotClassifier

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


BASE_DIR = Path(__file__).resolve().parent

TEST_DIR = BASE_DIR / "physical_test_samples"


def test():

    print("Loading MobileNetV2 V4...")

    classifier = BallotClassifier()

    images = sorted(TEST_DIR.glob("*.jpg"))

    summary = {
        "VALID": 0,
        "INVALID": 0,
        "NEEDS REVIEW": 0
    }

    for image_path in images:

        print("\n" + "=" * 60)
        print("Ballot:", image_path.name)

        try:

            detection = extract_boxes_from_lines(
            str(image_path)
            )

            boxes = detection["boxes"]
            preview = detection["preview"]

            print("Voting boxes detected:", len(boxes))

            if len(boxes) != 3:

                result = classify_physical_ballot([])

            else:

                crops = crop_voting_boxes(
                    str(image_path),
                    boxes
                )

                predictions = []

                for index, crop in enumerate(
                    crops, start=1
                ):

                    # Detect original pen colour
                    colour = detect_pen_colour(crop)

                    # Convert to grayscale for AI
                    rgb = cv2.cvtColor(
                        crop,
                        cv2.COLOR_BGR2RGB
                    )

                    pil_image = Image.fromarray(rgb)

                    grayscale = ImageOps.grayscale(
                        pil_image
                    ).convert("RGB")

                    prediction = classifier.classify_crop(
                        grayscale
                    )

                    box_result = {
                        "label": prediction["label"],
                        "confidence": prediction["confidence"],
                        "colour": colour["colour"]
                    }

                    predictions.append(box_result)

                    print(f"\nBox {index}:")
                    print(
                        "  Shape:",
                        box_result["label"]
                    )
                    print(
                        f"  Confidence: "
                        f"{box_result['confidence']:.2f}%"
                    )
                    print(
                        "  Pen colour:",
                        box_result["colour"]
                    )

                result = classify_physical_ballot(
                    predictions
                )

        except Exception as error:

            result = {
                "status": "NEEDS REVIEW",
                "reason": str(error),
                "selected_row": None
            }

        summary[result["status"]] += 1

        print("\nFINAL CLASSIFICATION")
        print("Status:", result["status"])
        print("Reason:", result["reason"])
        print("Selected row:", result["selected_row"])

    print("\n" + "=" * 60)
    print("PHYSICAL BALLOT PIPELINE SUMMARY")
    print("=" * 60)

    print("Total ballots:", len(images))
    print("Valid:", summary["VALID"])
    print("Invalid:", summary["INVALID"])
    print("Needs review:", summary["NEEDS REVIEW"])


if __name__ == "__main__":
    test()