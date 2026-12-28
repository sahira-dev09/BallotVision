
from pathlib import Path

import torch
import torch.nn as nn
from PIL import Image
from torchvision import transforms
from torchvision.models import mobilenet_v2


# ==========================================
# SETTINGS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = (
    BASE_DIR / "models" / "ballot_model_v5.pth"
)

CLASSES = [
    "empty",
    "cross",
    "uncertain",
    "invalid_symbol"
]

CONFIDENCE_THRESHOLD = 70.0

CANDIDATES = {
    "candidate_1": {
        "name": "Muhammad Hafidzin",
        "party": "Party A",
        "box": (1520, 238, 1665, 362),
    },
    "candidate_2": {
        "name": "Muhammad Ruzaiman",
        "party": "Party B",
        "box": (1520, 455, 1665, 580),
    },
    "candidate_3": {
        "name": "Muhammad Haziq",
        "party": "Party C",
        "box": (1520, 672, 1665, 795),
    },
}

IMAGE_WIDTH = 1920
IMAGE_HEIGHT = 1080


# ==========================================
# BALLOT CLASSIFIER
# ==========================================

class BallotClassifier:

    def __init__(self):

        if not MODEL_PATH.exists():

            raise FileNotFoundError(
                f"Trained model not found: {MODEL_PATH}"
            )

        self.device = torch.device(
            "cuda" if torch.cuda.is_available()
            else "cpu"
        )

        checkpoint = torch.load(
            MODEL_PATH,
            map_location=self.device,
            weights_only=True
        )

        self.classes = checkpoint["classes"]

        if self.classes != CLASSES:

            raise ValueError(
                "Incorrect model classes. "
                "Please use ballot_model_v5.pth."
            )

        self.model = mobilenet_v2(weights=None)

        input_features = (
            self.model.classifier[1].in_features
        )

        self.model.classifier[1] = nn.Linear(
            input_features,
            len(self.classes)
        )

        self.model.load_state_dict(
            checkpoint["model_state_dict"]
        )

        self.model = self.model.to(self.device)

        self.model.eval()

        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),

            transforms.ToTensor(),

            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])


    # ======================================
    # CLASSIFY INDIVIDUAL VOTING BOX
    # ======================================

    def classify_box(self, image, coordinates):

        scale_x = image.width / IMAGE_WIDTH
        scale_y = image.height / IMAGE_HEIGHT

        left, top, right, bottom = coordinates

        crop = image.crop((
            int(left * scale_x),
            int(top * scale_y),
            int(right * scale_x),
            int(bottom * scale_y)
        ))

        return self.classify_crop(crop)


    # ======================================
    # CLASSIFY PRE-CROPPED VOTING BOX
    # ======================================

    def classify_crop(self, crop):

        crop = crop.convert("RGB")

        tensor = self.transform(crop).unsqueeze(0)

        tensor = tensor.to(self.device)

        with torch.inference_mode():

            output = self.model(tensor)

            probabilities = torch.softmax(
                output,
                dim=1
            )[0]

            confidence, predicted_index = torch.max(
                probabilities,
                dim=0
            )

        return {
            "label": self.classes[
                predicted_index.item()
            ],

            "confidence": confidence.item() * 100
        }


    # ======================================
    # CLASSIFY COMPLETE BALLOT
    # ======================================

    def classify_ballot(self, image_path):

        with Image.open(image_path) as source:

            image = source.convert("RGB")

        results = []

        for candidate_id, info in CANDIDATES.items():

            prediction = self.classify_box(
                image,
                info["box"]
            )

            results.append({
                "candidate": info["name"],
                "party": info["party"],
                "label": prediction["label"],
                "confidence": prediction["confidence"]
            })

        labels = [
            item["label"]
            for item in results
        ]

        selected_candidate = None
        selected_party = None

        low_confidence = any(
            item["confidence"] < CONFIDENCE_THRESHOLD
            for item in results
        )

        cross_count = labels.count("cross")


        # RULE 1: Low confidence

        if low_confidence:

            status = "NEEDS REVIEW"

            reason = (
                "Low AI prediction confidence."
            )


        # RULE 2: Unclear voting mark

        elif "uncertain" in labels:

            status = "NEEDS REVIEW"

            reason = (
                "Unclear or incomplete cross detected."
            )


        # RULE 3: Invalid voting symbol

        elif "invalid_symbol" in labels:

            status = "INVALID"

            reason = (
                "A symbol other than a cross was detected."
            )


        # RULE 4: Multiple crosses

        elif cross_count > 1:

            status = "INVALID"

            reason = (
                "Multiple crosses detected."
            )


        # RULE 5: No voting mark

        elif cross_count == 0:

            status = "INVALID"

            reason = (
                "No valid cross detected."
            )


        # RULE 6: Exactly one clear cross

        elif (
            cross_count == 1
            and labels.count("empty") == 2
        ):

            status = "VALID"

            reason = (
                "Exactly one clear cross detected."
            )

            selected = next(
                item for item in results
                if item["label"] == "cross"
            )

            selected_candidate = selected["candidate"]

            selected_party = selected["party"]


        # FALLBACK: Unexpected classification

        else:

            status = "NEEDS REVIEW"

            reason = (
                "Unable to determine ballot validity."
            )


        return {
            "status": status,
            "reason": reason,
            "boxes": results,
            "selected_candidate": selected_candidate,
            "selected_party": selected_party
        }



