
import cv2
import numpy as np


def detect_pen_colour(image):

    if image is None or image.size == 0:
        raise ValueError("Invalid voting box image.")

    height, width = image.shape[:2]

    # Exclude printed borders.
    mx = max(1, int(width * 0.06))
    my = max(1, int(height * 0.06))

    crop = image[my:height-my, mx:width-mx]

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)

    # Blue and blue-violet ink.
    blue = cv2.inRange(
        hsv,
        np.array([95, 65, 30]),
        np.array([145, 255, 255]),
    )

    # Red ink has two HSV hue ranges.
    red1 = cv2.inRange(
        hsv,
        np.array([0, 65, 30]),
        np.array([10, 255, 255]),
    )

    red2 = cv2.inRange(
        hsv,
        np.array([165, 65, 30]),
        np.array([179, 255, 255]),
    )

    red = cv2.bitwise_or(red1, red2)

    # Dark, low-saturation ink.
    black = cv2.inRange(
        hsv,
        np.array([0, 0, 0]),
        np.array([179, 90, 100]),
    )

    total = crop.shape[0] * crop.shape[1]

    ratios = {
        "blue": cv2.countNonZero(blue) / total,
        "red": cv2.countNonZero(red) / total,
        "black": cv2.countNonZero(black) / total,
    }

    colour = max(ratios, key=ratios.get)

    if ratios[colour] < 0.005:
        colour = "undetermined"

    return {
        "colour": colour,
        "blue_percentage": round(ratios["blue"] * 100, 2),
        "red_percentage": round(ratios["red"] * 100, 2),
        "black_percentage": round(ratios["black"] * 100, 2),
    }
