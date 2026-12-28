
from pathlib import Path

import cv2

from app.services.physical_ballot import (
    extract_boxes_from_lines,
    crop_voting_boxes,
)


BASE_DIR = Path(__file__).resolve().parent
TEST_DIR = BASE_DIR / "physical_test_samples"
DEBUG_DIR = BASE_DIR / "debug_crops" / "line_detection"

DEBUG_DIR.mkdir(parents=True, exist_ok=True)

files = sorted(TEST_DIR.glob("*.jpg"))

for image_path in files:

    print("\n" + "=" * 50)
    print("Testing:", image_path.name)

    try:

        result = extract_boxes_from_lines(image_path)
        boxes = result["boxes"]

        print("Voting boxes detected:", len(boxes))

        cv2.imwrite(
            str(DEBUG_DIR / f"lines_{image_path.name}"),
            result["preview"],
        )

        if len(boxes) != 3:
            print("Layout detection failed.")
            continue

        crops = crop_voting_boxes(image_path, boxes)

        for i, crop in enumerate(crops, start=1):

            output_path = (
                DEBUG_DIR /
                f"{image_path.stem}_box_{i}.png"
            )

            cv2.imwrite(str(output_path), crop)

            print(f"Box {i} extracted:", crop.shape)

        print("Extraction completed. Verify crops visually.")

    except Exception as error:
        print("Error:", error)


print("\nTesting completed.")
