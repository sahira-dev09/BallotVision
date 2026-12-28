from pathlib import Path

from PIL import Image, ImageOps
from PySide6.QtGui import QImage

from ballot_classifier_v3 import BallotClassifier

from app.services.ballot_profiles import (
    normalize_supervisor_page,
    supervisor_pixel_regions,
)


BASE_DIR = Path(__file__).resolve().parent

TEMPLATE_DIR = BASE_DIR / "data" / "ballot_templates"

OUTPUT_DIR = BASE_DIR / "debug_crops"
OUTPUT_DIR.mkdir(exist_ok=True)

classifier = BallotClassifier()

print("MobileNetV2 V3 loaded successfully.")

for filename in [
    "supervisor_ballot_blank.png",
    "supervisor_ballot_marked.png",
]:

    print("\n" + "=" * 50)
    print("Testing:", filename)
    print("=" * 50)

    image = QImage(str(TEMPLATE_DIR / filename))

    if image.isNull():
        print("Unable to open image.")
        continue

    normalized, rotation, score = (
        normalize_supervisor_page(image)
    )

    if normalized.isNull():
        print("Unable to normalize image.")
        continue

    print("Profile score:", round(score, 3))
    print("Rotation:", rotation)

    rgb = normalized.convertToFormat(
        QImage.Format.Format_RGB888
    )

    pil_image = Image.frombytes(
        "RGB",
        (rgb.width(), rgb.height()),
        bytes(rgb.constBits()),
        "raw",
        "RGB",
        rgb.bytesPerLine(),
        1
    )

    regions = supervisor_pixel_regions(normalized)

    for position, (_, vote_bounds) in enumerate(
        regions, start=1
    ):

        crop = pil_image.crop(vote_bounds)

        crop.save(
            OUTPUT_DIR /
            f"{Path(filename).stem}_row_{position}.png"
        )

        # Remove voting box borders

        width, height = crop.size

        margin_x = int(width * 0.06)
        margin_y = int(height * 0.06)

        clean_crop = crop.crop((
            margin_x,
            margin_y,
            width - margin_x,
            height - margin_y
        ))

        # Save cleaned voting box

        clean_crop.save(
            OUTPUT_DIR /
            f"{Path(filename).stem}_row_{position}_clean.png"
        )

        # Compare original and cleaned predictions

        original = classifier.classify_crop(crop)
        cleaned = classifier.classify_crop(clean_crop)

        gray = ImageOps.grayscale(clean_crop)

        standardized = ImageOps.autocontrast(
            gray,
            cutoff=1
        ).convert("RGB")

        enhanced = classifier.classify_crop(
            standardized
        )

        print(
            f"  Enhanced: {enhanced['label']} | "
            f"{enhanced['confidence']:.2f}%"
        )