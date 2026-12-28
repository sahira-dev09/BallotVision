from pathlib import Path

import cv2

from app.services.physical_ballot import (
    extract_boxes_from_lines
)


BASE_DIR = Path(__file__).resolve().parent

TEST_DIR = BASE_DIR / "physical_test_samples"

DEBUG_DIR = (
    BASE_DIR / "debug_crops" / "physical_ocr"
)

DEBUG_DIR.mkdir(parents=True, exist_ok=True)


def test():

    image_path = TEST_DIR / "marked_ballot_a.jpg"

    image = cv2.imread(str(image_path))

    if image is None:
        print("Unable to open ballot image.")
        return

    detection = extract_boxes_from_lines(
        image_path
    )

    boxes = detection["boxes"]

    print("Voting boxes detected:", len(boxes))

    if len(boxes) != 3:
        print("Layout detection failed.")
        return

    preview = image.copy()

    for index, (x, y, w, h) in enumerate(
        boxes, start=1
    ):

        # Estimate candidate name region
        name_left = max(
            0, int(x - w * 4.70)
        )

        name_right = max(
            0, int(x - w * 1.05)
        )

        name_top = y
        name_bottom = y + h

        crop = image[
            name_top:name_bottom,
            name_left:name_right
        ].copy()

        if crop.size == 0:
            print("Empty candidate crop:", index)
            continue

        output_path = (
            DEBUG_DIR /
            f"candidate_{index}.png"
        )

        cv2.imwrite(str(output_path), crop)

        # Candidate name region: blue
        cv2.rectangle(
            preview,
            (name_left, name_top),
            (name_right, name_bottom),
            (255, 0, 0),
            3
        )

        # Voting box region: green
        cv2.rectangle(
            preview,
            (x, y),
            (x + w, y + h),
            (0, 255, 0),
            3
        )

        print(f"\nCandidate {index}:")
        print("Crop dimensions:", crop.shape)
        print("Saved:", output_path.name)

    preview_path = (
        DEBUG_DIR / "ocr_regions_preview.jpg"
    )

    cv2.imwrite(str(preview_path), preview)

    print("\nRegion detection completed.")
    print("Preview saved:", preview_path)


if __name__ == "__main__":
    test()