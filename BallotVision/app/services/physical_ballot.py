
"""Physical ballot layout detection using OpenCV."""

from pathlib import Path

import cv2
import numpy as np


def detect_physical_ballot(image_path):
    """Detect rectangular regions in a printed ballot photograph."""

    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError("Unable to open ballot image.")

    height, width = image.shape[:2]

    # Convert image to grayscale.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Reduce image noise.
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)

    # Highlight printed lines.
    binary = cv2.adaptiveThreshold(
        blurred,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        31,
        10,
    )

    # Connect small gaps in printed borders.
    kernel = np.ones((3, 3), np.uint8)

    binary = cv2.morphologyEx(
        binary,
        cv2.MORPH_CLOSE,
        kernel,
    )

    # Detect contours.
    contours, _ = cv2.findContours(
        binary,
        cv2.RETR_LIST,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    rectangles = []

    for contour in contours:

        perimeter = cv2.arcLength(contour, True)

        polygon = cv2.approxPolyDP(
            contour,
            0.02 * perimeter,
            True,
        )

        if len(polygon) != 4:
            continue

        if not cv2.isContourConvex(polygon):
            continue

        x, y, w, h = cv2.boundingRect(polygon)

        # Ignore small objects and printed letters.
        if w < width * 0.06:
            continue

        if h < height * 0.08:
            continue

        # Ignore the outer page boundary.
        if w > width * 0.95:
            continue

        if h > height * 0.95:
            continue

        rectangles.append((x, y, w, h))

    # Sort rectangles from top to bottom.
    rectangles.sort(key=lambda rect: (rect[1], rect[0]))

    # Create a diagnostic preview.
    preview = image.copy()

    for index, (x, y, w, h) in enumerate(rectangles, start=1):

        cv2.rectangle(
            preview,
            (x, y),
            (x + w, y + h),
            (0, 255, 0),
            2,
        )

        cv2.putText(
            preview,
            str(index),
            (x + 5, y + 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 0, 255),
            2,
        )

    return {
        "width": width,
        "height": height,
        "aspect_ratio": width / height,
        "rectangles": rectangles,
        "preview": preview,
    }


def save_detection_preview(result, output_path):
    """Save the diagnostic image."""

    output_path = Path(output_path)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    if not cv2.imwrite(str(output_path), result["preview"]):
        raise IOError("Unable to save detection preview.")

    return output_path


def extract_voting_boxes(result):
    """Filter voting boxes from detected physical ballot regions."""

    width = result["width"]
    height = result["height"]

    candidates = []

    for x, y, w, h in result["rectangles"]:

        aspect_ratio = w / h

        # Voting boxes are on the right side.
        if x < width * 0.80:
            continue

        # Check relative box width.
        if not width * 0.07 <= w <= width * 0.15:
            continue

        # Check relative box height.
        if not height * 0.12 <= h <= height * 0.25:
            continue

        # Check rectangular shape.
        if not 0.8 <= aspect_ratio <= 1.6:
            continue

        candidates.append((x, y, w, h))

    candidates.sort(key=lambda rect: rect[1])

    # Remove overlapping detections from the same row.
    boxes = []

    for rect in candidates:

        x, y, w, h = rect
        center_y = y + h / 2

        duplicate = any(
            abs(center_y - (by + bh / 2))
            < height * 0.08
            for bx, by, bw, bh in boxes
        )

        if not duplicate:
            boxes.append(rect)

    return boxes


def crop_voting_boxes(image_path, boxes):
    """Extract individual voting box images."""

    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError("Unable to open ballot image.")

    if len(boxes) != 3:
        raise ValueError("Expected exactly three voting boxes.")

    crops = []

    for x, y, w, h in boxes:

        # Extract the complete voting box.
        crop = image[y:y + h, x:x + w].copy()

        if crop.size == 0:
            raise ValueError("Empty voting box crop.")

        crops.append(crop)

    return crops


def detect_printed_lines(image_path):
    """Detect horizontal and vertical printed ballot lines."""

    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError("Unable to open ballot image.")

    height, width = image.shape[:2]

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    binary = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        31,
        10,
    )

    # Detect horizontal printed lines.
    horizontal_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (max(20, width // 30), 1),
    )

    horizontal = cv2.morphologyEx(
        binary,
        cv2.MORPH_OPEN,
        horizontal_kernel,
    )

    # Detect vertical printed lines.
    vertical_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (1, max(15, height // 25)),
    )

    vertical = cv2.morphologyEx(
        binary,
        cv2.MORPH_OPEN,
        vertical_kernel,
    )

    # Combine the detected printed lines.
    grid = cv2.bitwise_or(horizontal, vertical)

    # Generate a diagnostic preview.
    preview = image.copy()

    preview[horizontal > 0] = (255, 0, 0)
    preview[vertical > 0] = (0, 255, 0)

    return {
        "horizontal": horizontal,
        "vertical": vertical,
        "grid": grid,
        "preview": preview,
    }


def extract_boxes_from_lines(image_path):
    """Detect voting boxes using reconstructed printed borders."""

    result = detect_printed_lines(image_path)

    grid = result["grid"]

    height, width = grid.shape[:2]

    # Connect small gaps between printed lines.
    kernel = np.ones((5, 5), np.uint8)

    grid = cv2.morphologyEx(
        grid,
        cv2.MORPH_CLOSE,
        kernel,
    )

    contours, _ = cv2.findContours(
        grid,
        cv2.RETR_LIST,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    rectangles = []

    for contour in contours:

        perimeter = cv2.arcLength(contour, True)

        polygon = cv2.approxPolyDP(
            contour,
            0.03 * perimeter,
            True,
        )

        if len(polygon) != 4:
            continue

        if not cv2.isContourConvex(polygon):
            continue

        x, y, w, h = cv2.boundingRect(polygon)

        rectangles.append((x, y, w, h))

    # Reuse the existing voting box filter.
    boxes = extract_voting_boxes({
        "width": width,
        "height": height,
        "rectangles": rectangles,
    })

    # Draw only the selected voting boxes.
    preview = cv2.imread(str(image_path))

    for i, (x, y, w, h) in enumerate(boxes, 1):

        cv2.rectangle(
            preview,
            (x, y),
            (x + w, y + h),
            (0, 255, 0),
            3,
        )

        cv2.putText(
            preview,
            f"Box {i}",
            (x, max(20, y - 5)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 0, 255),
            2,
        )

    return {
        "boxes": boxes,
        "preview": preview,
    }

