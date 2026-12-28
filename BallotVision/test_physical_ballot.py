
from pathlib import Path

import cv2
from PIL import Image

from ballot_classifier_v3 import BallotClassifier

from app.services.physical_ballot import (
    detect_physical_ballot,
    extract_voting_boxes,
    crop_voting_boxes,
)


BASE_DIR = Path(__file__).resolve().parent
TEST_DIR = BASE_DIR / "physical_test_samples"
DEBUG_DIR = BASE_DIR / "debug_crops"

DEBUG_DIR.mkdir(exist_ok=True)

FILES = [
    "blank_ballot.jpg",
    "marked_ballot_a.jpg",
    "marked_ballot_b.jpg",
    "marked_ballot_c.jpg",
]


print("Loading MobileNetV2 V3...")
model = BallotClassifier()

for filename in FILES:

    print("\n" + "=" * 50)
    print("Testing:", filename)
    print("=" * 50)

    image_path = TEST_DIR / filename

    if not image_path.exists():
        print("Image not found.")
        continue

    try:

        result = detect_physical_ballot(image_path)

        debug_path = DEBUG_DIR / f"detection_{filename}"

        saved = cv2.imwrite(
            str(debug_path),
            result["preview"],
        )

        if saved:
            print("Diagnostic image saved:", debug_path)
        else:
            print("Unable to save diagnostic image.")

        boxes = extract_voting_boxes(result)

        print("Detected voting boxes:", len(boxes))

        if len(boxes) != 3:
            print("Layout detection failed.")
            continue

        crops = crop_voting_boxes(image_path, boxes)

        for i, crop in enumerate(crops, start=1):

            rgb = cv2.cvtColor(
                crop,
                cv2.COLOR_BGR2RGB,
            )

            pil_image = Image.fromarray(rgb)

            prediction = model.classify_crop(pil_image)

            label = prediction["label"]
            confidence = prediction["confidence"]

            print(
                f"Voting Box {i}: "
                f"{label} ({confidence:.2f}%)"
            )

    except Exception as error:
        print("Testing failed:", error)


print("\nPhysical ballot testing completed.")
