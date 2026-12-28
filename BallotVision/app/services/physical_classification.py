def classify_physical_ballot(boxes):

    if len(boxes) != 3:
        return {
            "status": "NEEDS REVIEW",
            "reason": "Unable to detect all voting boxes.",
            "selected_row": None
        }

    def result(status, reason, row=None):

        return {
            "status": status,
            "reason": reason,
            "selected_row": row
        }

    # Low confidence predictions
    if any(
        box["confidence"] < 70
        for box in boxes
    ):
        return result(
            "NEEDS REVIEW",
            "Low AI confidence."
        )

    # Ambiguous pen colour
    if any(
        box["colour"] == "ambiguous"
        for box in boxes
    ):
        return result(
            "NEEDS REVIEW",
            "Ambiguous pen colour."
        )

    # Check for inconsistent shape and ink results
    for box in boxes:

        if (
            box["label"] == "empty"
            and box["colour"] != "undetermined"
        ):
            return result(
                "NEEDS REVIEW",
                "Ink detected in an apparently empty box."
            )

        if (
            box["label"] != "empty"
            and box["colour"] == "undetermined"
        ):
            return result(
                "NEEDS REVIEW",
                "Mark detected but pen colour is uncertain."
            )

    # Red ink - prototype rule
    if any(
        box["colour"] == "red"
        for box in boxes
    ):
        return result(
            "INVALID",
            "Red ink detected."
        )

    # Unclear marks
    if any(
        box["label"] == "uncertain"
        for box in boxes
    ):
        return result(
            "NEEDS REVIEW",
            "Unclear voting mark detected."
        )

    # Inappropriate symbols
    if any(
        box["label"] == "invalid_symbol"
        for box in boxes
    ):
        return result(
            "INVALID",
            "Inappropriate voting symbol detected."
        )

    # Identify clear crosses
    crosses = [
        index
        for index, box in enumerate(boxes, start=1)
        if box["label"] == "cross"
    ]

    if len(crosses) > 1:

        return result(
            "INVALID",
            "Multiple voting boxes marked."
        )

    if all(
        box["label"] == "empty"
        for box in boxes
    ):
        return result(
            "INVALID",
            "No voting mark detected."
        )

    # Exactly one accepted cross
    if len(crosses) == 1:

        selected = crosses[0]
        marked_box = boxes[selected - 1]

        empty_count = sum(
            box["label"] == "empty"
            for box in boxes
        )

        if (
            marked_box["colour"] in ("black", "blue")
            and empty_count == 2
        ):
            return result(
                "VALID",
                "One clear voting mark detected.",
                selected
            )

    return result(
        "NEEDS REVIEW",
        "Unable to confirm ballot classification."
    )