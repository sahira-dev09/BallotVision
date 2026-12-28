
import csv
import io
import math
import random
from pathlib import Path

import numpy as np

from PIL import (
    Image,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
)

from PySide6.QtGui import QImage

from app.services.ballot_profiles import (
    normalize_supervisor_page,
    supervisor_pixel_regions,
)


BASE_DIR = Path(__file__).resolve().parent

TEMPLATE = (
    BASE_DIR / "data" / "ballot_templates"
    / "supervisor_ballot_blank.png"
)

IMAGE_DIR = BASE_DIR / "dataset_v5" / "images"
CSV_FILE = BASE_DIR / "dataset_v5" / "sample_labels.csv"

TOTAL_IMAGES = 2000

random.seed(55)
rng = np.random.default_rng(55)


# ==========================================
# PEN COLOUR
# ==========================================

def random_pen_colour():

    pen = random.choice(["black", "blue", "red"])

    if pen == "black":
        shade = random.randint(0, 65)
        colour = (shade, shade, shade)

    elif pen == "blue":
        colour = (
            random.randint(10, 50),
            random.randint(25, 85),
            random.randint(100, 220)
        )

    else:
        colour = (
            random.randint(140, 230),
            random.randint(10, 65),
            random.randint(10, 65)
        )

    return colour, pen


# ==========================================
# PAPER TEXTURE AND BOX BORDER
# ==========================================

def prepare_box(width, height):

    brightness = random.randint(210, 255)

    image = Image.new(
        "RGB",
        (width, height),
        (brightness, brightness, brightness)
    )

    draw = ImageDraw.Draw(image)

    border = random.randint(35, 190)
    thickness = random.randint(1, 5)

    draw.rectangle(
        (0, 0, width - 1, height - 1),
        outline=(border, border, border),
        width=thickness
    )

    return image


# ==========================================
# HANDWRITTEN MARK GENERATION
# ==========================================

def draw_mark(image, label):

    if label == "empty":
        return None

    draw = ImageDraw.Draw(image)

    width, height = image.size
    dimension = min(width, height)

    cx = width // 2
    cy = height // 2

    cx += random.randint(
        -int(width * 0.08),
        int(width * 0.08)
    )

    cy += random.randint(
        -int(height * 0.08),
        int(height * 0.08)
    )

    size = random.randint(
        int(dimension * 0.12),
        int(dimension * 0.48)
    )

    thickness = random.randint(
        2,
        max(3, int(dimension * 0.055))
    )

    colour, pen = random_pen_colour()

    jitter = max(1, size // 7)

    def point(x, y):

        x += random.randint(-jitter, jitter)
        y += random.randint(-jitter, jitter)

        return (
            max(1, min(width - 2, x)),
            max(1, min(height - 2, y))
        )

    # --------------------------------------
    # CLEAR CROSS
    # --------------------------------------

    if label == "cross":

        style = random.choice([
            "small",
            "medium",
            "large",
            "corner_to_corner"
        ])

        if style == "small":
            scale = random.uniform(0.12, 0.25)

        elif style == "medium":
            scale = random.uniform(0.25, 0.38)

        elif style == "large":
            scale = random.uniform(0.38, 0.46)

        else:
            scale = random.uniform(0.46, 0.50)

        half_width = int(width * scale)
        half_height = int(height * scale)

        if style == "corner_to_corner":
            cx = width // 2
            cy = height // 2

        thickness = random.randint(
            1,
            max(3, int(dimension * 0.065))
        )

        jitter = max(
            1, int(dimension * 0.025)
        )

        def cross_point(x, y):

            x += random.randint(-jitter, jitter)
            y += random.randint(-jitter, jitter)

            return (
                max(0, min(width - 1, x)),
                max(0, min(height - 1, y))
            )

        centre = cross_point(cx, cy)

        top_left = cross_point(
            cx - half_width,
            cy - half_height
        )

        bottom_right = cross_point(
            cx + half_width,
            cy + half_height
        )

        top_right = cross_point(
            cx + half_width,
            cy - half_height
        )

        bottom_left = cross_point(
            cx - half_width,
            cy + half_height
        )

        draw.line(
            [top_left, centre, bottom_right],
            fill=colour,
            width=thickness,
            joint="curve"
        )

        draw.line(
            [top_right, centre, bottom_left],
            fill=colour,
            width=max(
                1,
                thickness + random.randint(-1, 1)
            ),
            joint="curve"
        )


    elif label == "uncertain":

        style = random.choice([
            "incomplete",
            "faded",
            "broken"
        ])

        if style == "faded":

            background = image.getpixel((width // 2, height // 2))

            colour = tuple(
                int(ink * 0.25 + paper * 0.75)
                for ink, paper in zip(colour, background)
            )

        draw.line(
            [
                point(cx - size, cy - size),
                point(cx + size, cy + size)
            ],
            fill=colour,
            width=thickness
        )

        if style == "incomplete":

            draw.line(
                [
                    point(cx + size, cy - size),
                    (cx + size // 2, cy - size // 2)
                ],
                fill=colour,
                width=thickness
            )

        elif style == "faded":

            draw.line(
                [
                    point(cx + size, cy - size),
                    point(cx - size, cy + size)
                ],
                fill=colour,
                width=thickness
            )

        else:

            gap = max(5, size // 3)

            draw.line(
                [
                    point(cx + size, cy - size),
                    (cx + gap, cy - gap)
                ],
                fill=colour,
                width=thickness
            )

            draw.line(
                [
                    (cx - gap, cy + gap),
                    point(cx - size, cy + size)
                ],
                fill=colour,
                width=thickness
            )

    # --------------------------------------
    # INVALID SYMBOL
    # --------------------------------------

    elif label == "invalid_symbol":

        symbol = random.choice([
            "tick",
            "circle",
            "plus",
            "horizontal",
            "vertical",
            "triangle",
            "square",
            "scribble",
            "letter",
            "star"
        ])

        if symbol == "tick":

            draw.line(
                [
                    (cx - size, cy),
                    (cx - size // 3, cy + size),
                    (cx + size, cy - size)
                ],
                fill=colour,
                width=thickness
            )

        elif symbol == "circle":

            draw.ellipse(
                (
                    cx - size,
                    cy - size,
                    cx + size,
                    cy + size
                ),
                outline=colour,
                width=thickness
            )

        elif symbol == "plus":

            draw.line(
                (cx - size, cy, cx + size, cy),
                fill=colour,
                width=thickness
            )

            draw.line(
                (cx, cy - size, cx, cy + size),
                fill=colour,
                width=thickness
            )

        elif symbol == "horizontal":

            draw.line(
                (cx - size, cy, cx + size, cy),
                fill=colour,
                width=thickness
            )

        elif symbol == "vertical":

            draw.line(
                (cx, cy - size, cx, cy + size),
                fill=colour,
                width=thickness
            )

        elif symbol == "triangle":

            draw.line(
                [
                    (cx, cy - size),
                    (cx - size, cy + size),
                    (cx + size, cy + size),
                    (cx, cy - size)
                ],
                fill=colour,
                width=thickness
            )

        elif symbol == "square":

            draw.rectangle(
                (
                    cx - size,
                    cy - size,
                    cx + size,
                    cy + size
                ),
                outline=colour,
                width=thickness
            )

        elif symbol == "scribble":

            points = [
                point(
                    cx + random.randint(-size, size),
                    cy + random.randint(-size, size)
                )
                for _ in range(8)
            ]

            draw.line(
                points,
                fill=colour,
                width=thickness
            )

        elif symbol == "letter":

            letter = random.choice(["A", "B", "C", "Y", "Z"])

            draw.text(
                (cx - 5, cy - 5),
                letter,
                fill=colour,
                stroke_width=1
            )

        elif symbol == "star":

            points = []

            for i in range(5):

                angle = math.radians(-90 + i * 144)

                x = cx + int(size * math.cos(angle))
                y = cy + int(size * math.sin(angle))

                points.append(point(x, y))

            points.append(points[0])

            draw.line(
                points,
                fill=colour,
                width=thickness
            )

    return pen


# ==========================================
# CAMERA AND PAPER AUGMENTATION
# ==========================================

def augment_image(image):

    # Variable lighting

    image = ImageEnhance.Brightness(image).enhance(
        random.uniform(0.80, 1.08)
    )

    image = ImageEnhance.Contrast(image).enhance(
        random.uniform(0.85, 1.15)
    )

    pixels = np.asarray(image).astype(np.float32)

    height, width = pixels.shape[:2]

    # Paper texture and camera noise

    noise = rng.normal(
        0,
        random.uniform(1, 7),
        (height, width, 1)
    )

    pixels += noise

    # Uneven lighting and shadows

    if random.random() < 0.45:

        shadow = np.linspace(
            random.uniform(0.75, 0.95),
            1.0,
            width
        )

        if random.random() < 0.5:
            shadow = shadow[::-1]

        pixels *= shadow[None, :, None]

    # Warm camera lighting

    if random.random() < 0.35:

        pixels[:, :, 0] *= 1.04
        pixels[:, :, 2] *= 0.93

    pixels = np.clip(pixels, 0, 255).astype(np.uint8)

    image = Image.fromarray(pixels)

    # Camera blur

    if random.random() < 0.40:

        image = image.filter(
            ImageFilter.GaussianBlur(
                random.uniform(0.2, 1.0)
            )
        )

    # JPEG compression

    if random.random() < 0.50:

        buffer = io.BytesIO()

        image.save(
            buffer,
            format="JPEG",
            quality=random.randint(55, 95)
        )

        buffer.seek(0)

        with Image.open(buffer) as compressed:
            image = compressed.convert("RGB")

    return image


# ==========================================
# DATASET GENERATION
# ==========================================

def generate():

    if not TEMPLATE.exists():
        raise FileNotFoundError(TEMPLATE)

    if CSV_FILE.exists() or (
        IMAGE_DIR.exists() and any(IMAGE_DIR.iterdir())
    ):
        raise FileExistsError(
            "V5 dataset already exists. "
            "Back it up before generating again."
        )

    IMAGE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    source = QImage(str(TEMPLATE))

    if source.isNull():
        raise ValueError("Unable to open ballot template.")

    normalized, rotation, score = (
        normalize_supervisor_page(source)
    )

    if normalized.isNull() or score < 0.62:
        raise ValueError("Unable to verify ballot layout.")

    regions = supervisor_pixel_regions(normalized)

    boxes = [
        vote_bounds
        for _, vote_bounds in regions
    ]

    if len(boxes) != 3:
        raise ValueError("Expected three voting boxes.")

    rgb = normalized.convertToFormat(
        QImage.Format.Format_RGB888
    )

    template = Image.frombytes(
        "RGB",
        (rgb.width(), rgb.height()),
        bytes(rgb.constBits()),
        "raw",
        "RGB",
        rgb.bytesPerLine(),
        1
    )

    print("Template size:", template.size)
    print("Profile score:", score)
    print("Voting boxes:", boxes)

    patterns = [
        ["empty", "empty", "empty"],

        ["cross", "empty", "empty"],
        ["empty", "cross", "empty"],
        ["empty", "empty", "cross"],

        ["cross", "cross", "empty"],
        ["cross", "empty", "cross"],
        ["empty", "cross", "cross"],
        ["cross", "cross", "cross"],

        ["uncertain", "empty", "empty"],
        ["empty", "uncertain", "empty"],
        ["empty", "empty", "uncertain"],

        ["invalid_symbol", "empty", "empty"],
        ["empty", "invalid_symbol", "empty"],
        ["empty", "empty", "invalid_symbol"],

        ["cross", "invalid_symbol", "empty"],
        ["invalid_symbol", "cross", "empty"],
        ["empty", "cross", "invalid_symbol"],

        ["cross", "uncertain", "empty"],
        ["uncertain", "cross", "empty"],
        ["empty", "cross", "uncertain"],

        ["invalid_symbol", "invalid_symbol", "empty"],
        ["empty", "invalid_symbol", "invalid_symbol"],

        ["uncertain", "uncertain", "empty"],
        ["empty", "uncertain", "uncertain"],

        ["invalid_symbol", "uncertain", "empty"]
    ]

    counts = {
        "empty": 0,
        "cross": 0,
        "uncertain": 0,
        "invalid_symbol": 0
    }

    with open(
        CSV_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.writer(file)

        writer.writerow([
            "image_path",
            "box_1",
            "box_2",
            "box_3",
            "sample_type"
        ])

        for index in range(TOTAL_IMAGES):

            filename = (
                f"synthetic_v5_{index + 1:04d}.png"
            )

            labels = patterns[index % len(patterns)]

            image = template.copy()

            pen_colours = []

            for box, label in zip(boxes, labels):

                left, top, right, bottom = box

                width = right - left
                height = bottom - top

                crop = prepare_box(width, height)

                pen = draw_mark(crop, label)

                pen_colours.append(pen)

                crop = augment_image(crop)

                image.paste(crop, (left, top))

                counts[label] += 1

            if "uncertain" in labels:

                sample_type = "needs_review"

            elif "invalid_symbol" in labels:

                sample_type = "invalid_symbol"

            elif "red" in pen_colours:

                sample_type = "red_ink"

            elif labels.count("cross") > 1:

                sample_type = "multiple_crosses"

            elif labels.count("cross") == 1:

                sample_type = "valid_one_cross"

            else:

                sample_type = "empty"

            image.save(
                IMAGE_DIR / filename,
                compress_level=1
            )

            writer.writerow([
                filename,
                *labels,
                sample_type
            ])

            generated = index + 1

            if generated % 25 == 0:

                print(
                    f"Generating dataset V5: "
                    f"{generated}/{TOTAL_IMAGES} "
                    f"({generated / TOTAL_IMAGES * 100:.1f}%)",
                    flush=True
                )

    print("\nDataset V5 generation completed.")
    print("New ballot images:", TOTAL_IMAGES)
    print("Total voting box samples:", TOTAL_IMAGES * 3)

    print("\nClass distribution:")

    for label, count in counts.items():
        print(f"{label}: {count}")

    print("\nCSV file:", CSV_FILE)


if __name__ == "__main__":
    generate()

