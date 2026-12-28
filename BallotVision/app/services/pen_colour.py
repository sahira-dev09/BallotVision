import cv2
import numpy as np


def detect_pen_colour(image):
    if image is None or image.size == 0:
        raise ValueError("Invalid voting box image.")

    height, width = image.shape[:2]

    margin_x = max(1, int(width * 0.06))
    margin_y = max(1, int(height * 0.06))

    crop = image[
        margin_y:height - margin_y,
        margin_x:width - margin_x
    ]

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)

    # Blue ink
    blue = cv2.inRange(
        hsv,
        np.array([95, 65, 30]),
        np.array([145, 255, 255])
    )

    # Red ink
    red1 = cv2.inRange(
        hsv,
        np.array([0, 110, 30]),
        np.array([10, 255, 255])
    )

    red2 = cv2.inRange(
        hsv,
        np.array([165, 110, 30]),
        np.array([179, 255, 255])
    )

    red = cv2.bitwise_or(red1, red2)

    # Black ink
    black = cv2.inRange(
        hsv,
        np.array([0, 0, 0]),
        np.array([179, 90, 120])
    )

    total = crop.shape[0] * crop.shape[1]

    blue_percentage = (
        cv2.countNonZero(blue) / total * 100
    )

    red_percentage = (
        cv2.countNonZero(red) / total * 100
    )

    black_percentage = (
        cv2.countNonZero(black) / total * 100
    )

    # Experimental minimum coverage thresholds
    candidates = {}

    if blue_percentage >= 0.5:
        candidates["blue"] = blue_percentage

    if red_percentage >= 3.0:
        candidates["red"] = red_percentage

    if black_percentage >= 0.5:
        candidates["black"] = black_percentage

    if len(candidates) == 1:
        colour = next(iter(candidates))

    elif len(candidates) > 1:
        colour = "ambiguous"

    else:
        colour = "undetermined"

    return {
        "colour": colour,
        "blue_percentage": round(blue_percentage, 2),
        "red_percentage": round(red_percentage, 2),
        "black_percentage": round(black_percentage, 2)
    }
