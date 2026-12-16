"""Template profiles and normalized regions for supported ballot layouts."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QImage, QTransform


AUTO_PROFILE_ID = "auto"
SPR_LEGACY_PROFILE_ID = "spr_legacy"
SUPERVISOR_PROFILE_ID = "supervisor_three_row"


@dataclass(frozen=True)
class NormalizedRegion:
    """Half-open rectangle [left, top, right, bottom] relative to the page."""

    left: float
    top: float
    right: float
    bottom: float

    def pixel_bounds(self, width: int, height: int) -> tuple[int, int, int, int]:
        if width <= 0 or height <= 0:
            raise ValueError("Image dimensions must be positive.")
        x0 = round(self.left * width)
        y0 = round(self.top * height)
        x1 = round(self.right * width)
        y1 = round(self.bottom * height)
        return (
            max(0, min(width, x0)),
            max(0, min(height, y0)),
            max(0, min(width, x1)),
            max(0, min(height, y1)),
        )


@dataclass(frozen=True)
class BallotTemplateProfile:
    profile_id: str
    display_name: str
    candidate_name_regions: tuple[NormalizedRegion, ...] = ()
    logo_regions: tuple[NormalizedRegion, ...] = ()
    voting_box_regions: tuple[NormalizedRegion, ...] = ()


SPR_LEGACY_PROFILE = BallotTemplateProfile(
    profile_id=SPR_LEGACY_PROFILE_ID,
    display_name="SPR-style (legacy)",
)

SUPERVISOR_THREE_ROW_PROFILE = BallotTemplateProfile(
    profile_id=SUPERVISOR_PROFILE_ID,
    display_name="Supervisor-approved three-row demo",
    candidate_name_regions=(
        NormalizedRegion(0.418229, 0.217593, 0.700000, 0.337963),
        NormalizedRegion(0.418229, 0.417593, 0.700000, 0.537963),
        NormalizedRegion(0.418229, 0.618519, 0.700000, 0.737963),
    ),
    logo_regions=(
        NormalizedRegion(0.701562, 0.217593, 0.788542, 0.337963),
        NormalizedRegion(0.701562, 0.417593, 0.788542, 0.537963),
        NormalizedRegion(0.701562, 0.618519, 0.788542, 0.737963),
    ),
    voting_box_regions=(
        NormalizedRegion(0.790104, 0.217593, 0.869271, 0.337963),
        NormalizedRegion(0.790104, 0.417593, 0.869271, 0.537963),
        NormalizedRegion(0.790104, 0.618519, 0.869271, 0.737963),
    ),
)


PROFILES = {
    SPR_LEGACY_PROFILE_ID: SPR_LEGACY_PROFILE,
    SUPERVISOR_PROFILE_ID: SUPERVISOR_THREE_ROW_PROFILE,
}


def get_profile(profile_id: str) -> BallotTemplateProfile:
    try:
        return PROFILES[profile_id]
    except KeyError as exc:
        raise ValueError(f"Unknown ballot template profile: {profile_id!r}.") from exc


def normalize_supervisor_page(image: QImage) -> tuple[QImage, int, float]:
    """Try cardinal orientations, then deskew and score the measured row grid."""
    from app.services.ocr_service import prepare_ballot_image

    best_image = QImage()
    best_rotation = 0
    best_score = -1.0
    for rotation in (0, 90, 180, 270):
        oriented = image if rotation == 0 else image.transformed(
            QTransform().rotate(rotation)
        )
        prepared = prepare_ballot_image(oriented, stretch=False, deskew=True)
        score = _supervisor_grid_score(prepared)
        if score > best_score:
            best_image = prepared
            best_rotation = rotation
            best_score = score
    return best_image, best_rotation, max(0.0, best_score)


def detect_supervisor_profile(image: QImage) -> tuple[bool, int, float]:
    """Detect the measured supervisor layout cheaply, including cardinal rotations."""
    best_rotation = 0
    best_score = 0.0
    for rotation in (0, 90, 180, 270):
        oriented = image if rotation == 0 else image.transformed(
            QTransform().rotate(rotation)
        )
        score = _supervisor_grid_score(oriented, dark_threshold=220, minimum_light=230)
        if score > best_score:
            best_rotation = rotation
            best_score = score
    return best_score >= PROFILE_DETECTION_THRESHOLD, best_rotation, best_score


PROFILE_DETECTION_THRESHOLD = 0.62


def supervisor_pixel_regions(
    image: QImage,
) -> tuple[tuple[tuple[int, int, int, int], tuple[int, int, int, int]], ...]:
    """Re-anchor row crops to nearby printed rules after normalization and deskew."""
    regions = []
    for name_region, vote_region in zip(
        SUPERVISOR_THREE_ROW_PROFILE.candidate_name_regions,
        SUPERVISOR_THREE_ROW_PROFILE.voting_box_regions,
    ):
        nx0, ny0, nx1, ny1 = name_region.pixel_bounds(image.width(), image.height())
        vx0, vy0, vx1, vy1 = vote_region.pixel_bounds(image.width(), image.height())
        horizontal_search = max(2, round(image.height() * 0.01))
        vertical_search = max(2, round(image.width() * 0.006))
        top, top_score = _best_horizontal_rule(
            image, vx0, vx1, vy0 - 1, horizontal_search
        )
        bottom, bottom_score = _best_horizontal_rule(
            image, vx0, vx1, vy1, horizontal_search
        )
        left, left_score = _best_vertical_rule(
            image, vx0 - 1, vy0, vy1, vertical_search
        )
        right, right_score = _best_vertical_rule(
            image, vx1, vy0, vy1, vertical_search
        )
        row_top = top + 1 if min(top_score, bottom_score) >= 0.55 else ny0
        row_bottom = bottom if min(top_score, bottom_score) >= 0.55 else ny1
        name_left, name_left_score = _best_vertical_rule(
            image, nx0 - 1, row_top, row_bottom, vertical_search
        )
        name_right, name_right_score = _best_vertical_rule(
            image, nx1, row_top, row_bottom, vertical_search
        )
        if min(name_left_score, name_right_score) < 0.55:
            name_left, name_right = nx0 - 1, nx1
        name_rect = (
            max(0, name_left + 1),
            max(0, row_top),
            min(image.width(), name_right),
            min(image.height(), row_bottom),
        )
        if min(left_score, right_score) < 0.55:
            left, right = vx0 - 1, vx1
        vote_rect = (
            max(0, left + 1),
            max(0, row_top),
            min(image.width(), right),
            min(image.height(), row_bottom),
        )
        regions.append((name_rect, vote_rect))
    return tuple(regions)


def _supervisor_grid_score(
    image: QImage,
    *,
    dark_threshold: int = 130,
    minimum_light: int = 170,
) -> float:
    if image.isNull():
        return 0.0
    if (
        image.width() < 500
        or image.height() < 280
        or not 1.4 <= image.width() / image.height() <= 2.1
    ):
        return 0.0
    profile = SUPERVISOR_THREE_ROW_PROFILE
    light_samples = 0
    sample_count = 0
    for region in profile.voting_box_regions:
        x0, y0, x1, y1 = region.pixel_bounds(image.width(), image.height())
        for x_fraction, y_fraction in ((0.25, 0.25), (0.5, 0.5), (0.75, 0.75)):
            sample_count += 1
            if image.pixelColor(
                round(x0 + (x1 - x0) * x_fraction),
                round(y0 + (y1 - y0) * y_fraction),
            ).value() > minimum_light:
                light_samples += 1
    if light_samples / sample_count < 0.55:
        return 0.0
    edge_scores: list[float] = []
    for region in profile.voting_box_regions:
        x0, y0, x1, y1 = region.pixel_bounds(image.width(), image.height())
        horizontal_search = max(2, round(image.height() * 0.01))
        vertical_search = max(2, round(image.width() * 0.006))
        edge_scores.extend(
            (
                _horizontal_rule_score(
                    image, x0, x1, y0 - 1, horizontal_search, dark_threshold
                ),
                _horizontal_rule_score(
                    image, x0, x1, y1, horizontal_search, dark_threshold
                ),
                _vertical_rule_score(
                    image, x0 - 1, y0, y1, vertical_search, dark_threshold
                ),
                _vertical_rule_score(
                    image, x1, y0, y1, vertical_search, dark_threshold
                ),
            )
        )
    return min(edge_scores, default=0.0)


def _horizontal_rule_score(
    image: QImage,
    left: int,
    right: int,
    expected_y: int,
    search: int,
    dark_threshold: int = 130,
) -> float:
    start = max(0, left)
    stop = min(image.width(), right)
    stride = max(1, (stop - start) // 120)
    samples = list(range(start, stop, stride))
    if not samples:
        return 0.0
    hits = 0
    for x in samples:
        if any(
            0 <= y < image.height()
            and image.pixelColor(x, y).value() < dark_threshold
            for y in range(expected_y - search, expected_y + search + 1)
        ):
            hits += 1
    return hits / len(samples)


def _vertical_rule_score(
    image: QImage,
    expected_x: int,
    top: int,
    bottom: int,
    search: int,
    dark_threshold: int = 130,
) -> float:
    start = max(0, top)
    stop = min(image.height(), bottom)
    stride = max(1, (stop - start) // 120)
    samples = list(range(start, stop, stride))
    if not samples:
        return 0.0
    hits = 0
    for y in samples:
        if any(
            0 <= x < image.width()
            and image.pixelColor(x, y).value() < dark_threshold
            for x in range(expected_x - search, expected_x + search + 1)
        ):
            hits += 1
    return hits / len(samples)


def _best_horizontal_rule(
    image: QImage, left: int, right: int, expected_y: int, search: int
) -> tuple[int, float]:
    choices = [
        (
            _horizontal_rule_score(image, left, right, y, 0),
            -abs(y - expected_y),
            y,
        )
        for y in range(expected_y - search, expected_y + search + 1)
    ]
    best_choice = max(choices, default=(0.0, 0, expected_y))
    return best_choice[2], best_choice[0]


def _best_vertical_rule(
    image: QImage, expected_x: int, top: int, bottom: int, search: int
) -> tuple[int, float]:
    choices = [
        (
            _vertical_rule_score(image, x, top, bottom, 0),
            -abs(x - expected_x),
            x,
        )
        for x in range(expected_x - search, expected_x + search + 1)
    ]
    best_choice = max(choices, default=(0.0, 0, expected_x))
    return best_choice[2], best_choice[0]
