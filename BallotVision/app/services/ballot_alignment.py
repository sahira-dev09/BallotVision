"""Experimental perspective correction for DEMO ballots."""

import cv2
import numpy as np


def order_points(points):

    points = np.asarray(
        points,
        dtype=np.float32
    ).reshape(4, 2)

    ordered = np.zeros((4, 2), dtype=np.float32)

    sums = points.sum(axis=1)
    differences = np.diff(points, axis=1).ravel()

    ordered[0] = points[np.argmin(sums)]
    ordered[2] = points[np.argmax(sums)]
    ordered[1] = points[np.argmin(differences)]
    ordered[3] = points[np.argmax(differences)]

    if len(np.unique(ordered, axis=0)) != 4:
        raise ValueError("Ambiguous corner positions.")

    return ordered


def align_ballot(image_path):

    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError("Unable to open ballot image.")

    height, width = image.shape[:2]

    gray = cv2.cvtColor(
        image,
        cv2.COLOR_BGR2GRAY
    )

    blurred = cv2.GaussianBlur(
        gray,
        (5, 5),
        0
    )

    edges = cv2.Canny(
        blurred,
        50,
        150
    )

    kernel = np.ones((5, 5), np.uint8)

    edges = cv2.morphologyEx(
        edges,
        cv2.MORPH_CLOSE,
        kernel
    )

    contours, _ = cv2.findContours(
        edges,
        cv2.RETR_LIST,
        cv2.CHAIN_APPROX_SIMPLE
    )

    contours = sorted(
        contours,
        key=cv2.contourArea,
        reverse=True
    )

    image_area = width * height

    for contour in contours:

        area = cv2.contourArea(contour)

        if area < image_area * 0.35:
            continue

        perimeter = cv2.arcLength(
            contour,
            True
        )

        polygon = cv2.approxPolyDP(
            contour,
            0.02 * perimeter,
            True
        )

        if len(polygon) != 4:
            continue

        if not cv2.isContourConvex(polygon):
            continue

        try:
            corners = order_points(polygon)
        except ValueError:
            continue

        tl, tr, br, bl = corners

        target_width = int(max(
            np.linalg.norm(tr - tl),
            np.linalg.norm(br - bl)
        ))

        target_height = int(max(
            np.linalg.norm(bl - tl),
            np.linalg.norm(br - tr)
        ))

        if target_width < 300 or target_height < 200:
            continue

        destination = np.array([
            [0, 0],
            [target_width - 1, 0],
            [target_width - 1, target_height - 1],
            [0, target_height - 1]
        ], dtype=np.float32)

        matrix = cv2.getPerspectiveTransform(
            corners,
            destination
        )

        aligned = cv2.warpPerspective(
            image,
            matrix,
            (target_width, target_height)
        )

        preview = image.copy()

        cv2.polylines(
            preview,
            [corners.astype(np.int32)],
            True,
            (0, 255, 0),
            3
        )

        return {
            "aligned": True,
            "image": aligned,
            "preview": preview,
            "reason": "Possible ballot boundary detected."
        }

    return {
        "aligned": False,
        "image": image,
        "preview": image.copy(),
        "reason": "Ballot boundary not confirmed."
    }