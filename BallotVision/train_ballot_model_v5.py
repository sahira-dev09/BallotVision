
import csv
import random
from pathlib import Path
from collections import Counter

import torch
import torch.nn as nn

from PIL import Image
from torch.utils.data import Dataset, DataLoader
from torchvision import transforms
from torchvision.models import (
    mobilenet_v2,
    MobileNet_V2_Weights
)


# ==========================================
# SETTINGS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

IMAGE_DIR = BASE_DIR / "dataset_v5" / "images"

CSV_FILE = (
    BASE_DIR / "dataset_v5" / "sample_labels.csv"
)

MODEL_DIR = BASE_DIR / "models"

MODEL_PATH = MODEL_DIR / "ballot_model_v5.pth"

CLASSES = [
    "empty",
    "cross",
    "uncertain",
    "invalid_symbol"
]

BOXES = {
    "box_1": (1966, 305, 2163, 473),
    "box_2": (1966, 585, 2163, 753),
    "box_3": (1966, 866, 2163, 1033),
}

IMAGE_WIDTH = 2488
IMAGE_HEIGHT = 1400

EPOCHS = 20
BATCH_SIZE = 32
LEARNING_RATE = 0.0001

SEED = 42

random.seed(SEED)
torch.manual_seed(SEED)


# ==========================================
# DATASET
# ==========================================

class BallotDataset(Dataset):

    def __init__(self, rows, training=False):

        self.samples = []

        transform_list = [
            transforms.Resize((224, 224))
        ]

        # Apply augmentation only to training images.

        if training:

            transform_list.append(
                transforms.RandomRotation(
                    5,
                    fill=255
                )
            )

        transform_list.extend([
            transforms.ToTensor(),

            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])

        self.transform = transforms.Compose(
            transform_list
        )

        for row in rows:

            image_path = (
                IMAGE_DIR / row["image_path"]
            )

            if not image_path.exists():

                raise FileNotFoundError(
                    image_path
                )

            for box_id, coordinates in BOXES.items():

                label = row[box_id].strip().lower()

                if label not in CLASSES:

                    raise ValueError(
                        f"Invalid label: {label}"
                    )

                self.samples.append({
                    "image_path": image_path,
                    "coordinates": coordinates,
                    "label": label
                })

        if not self.samples:

            raise ValueError(
                "No dataset samples found."
            )

        self.counts = Counter(
            sample["label"]
            for sample in self.samples
        )

        for category in CLASSES:

            if self.counts[category] < 1:

                raise ValueError(
                    f"Missing class: {category}"
                )


    def __len__(self):

        return len(self.samples)


    def __getitem__(self, index):

        sample = self.samples[index]

        with Image.open(sample["image_path"]) as source:

            image = source.convert("RGB")

        left, top, right, bottom = (
            sample["coordinates"]
        )

        scale_x = image.width / IMAGE_WIDTH
        scale_y = image.height / IMAGE_HEIGHT

        crop = image.crop((
            int(left * scale_x),
            int(top * scale_y),
            int(right * scale_x),
            int(bottom * scale_y)
        ))

        image_tensor = self.transform(crop)

        label_index = CLASSES.index(
            sample["label"]
        )

        return image_tensor, label_index


# ==========================================
# DATASET SPLITTING
# ==========================================

def prepare_datasets():

    with open(
        CSV_FILE,
        newline="",
        encoding="utf-8"
    ) as file:

        rows = list(csv.DictReader(file))

    random.shuffle(rows)

    total = len(rows)

    train_end = int(total * 0.8)

    validation_end = int(total * 0.9)

    train_rows = rows[:train_end]

    validation_rows = rows[
        train_end:validation_end
    ]

    test_rows = rows[validation_end:]

    train_dataset = BallotDataset(
        train_rows,
        training=True
    )

    validation_dataset = BallotDataset(
        validation_rows,
        training=False
    )

    test_dataset = BallotDataset(
        test_rows,
        training=False
    )

    print("\nDataset summary:")

    print(f"Total ballot images: {total}")

    print(
        f"Training images: {len(train_rows)}"
    )

    print(
        f"Validation images: {len(validation_rows)}"
    )

    print(
        f"Testing images: {len(test_rows)}"
    )

    datasets = [
        ("Training", train_dataset),
        ("Validation", validation_dataset),
        ("Testing", test_dataset)
    ]

    for name, dataset in datasets:

        print(f"\n{name} voting box samples:")

        for category in CLASSES:

            print(
                f"{category}: "
                f"{dataset.counts[category]}"
            )

    return (
        train_dataset,
        validation_dataset,
        test_dataset
    )


# ==========================================
# MODEL EVALUATION
# ==========================================

def evaluate(model, loader, criterion, device):

    model.eval()

    running_loss = 0.0
    correct = 0
    total = 0

    confusion = torch.zeros(
        (len(CLASSES), len(CLASSES)),
        dtype=torch.long
    )

    with torch.no_grad():

        for images, labels in loader:

            images = images.to(device)
            labels = labels.to(device)

            outputs = model(images)

            loss = criterion(outputs, labels)

            predictions = outputs.argmax(dim=1)

            running_loss += (
                loss.item() * labels.size(0)
            )

            total += labels.size(0)

            correct += (
                predictions == labels
            ).sum().item()

            for actual, predicted in zip(
                labels.cpu().tolist(),
                predictions.cpu().tolist()
            ):

                confusion[actual, predicted] += 1

    accuracy = 100 * correct / total

    average_loss = running_loss / total

    return average_loss, accuracy, confusion


# ==========================================
# TRAINING
# ==========================================

def train():

    print("Preparing BallotVision V5 dataset...")

    (
        train_dataset,
        validation_dataset,
        test_dataset
    ) = prepare_datasets()

    train_loader = DataLoader(
        train_dataset,
        batch_size=BATCH_SIZE,
        shuffle=True
    )

    validation_loader = DataLoader(
        validation_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False
    )

    test_loader = DataLoader(
        test_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False
    )

    device = torch.device(
        "cuda" if torch.cuda.is_available()
        else "cpu"
    )

    print("\nUsing device:", device)

    # Load pretrained MobileNetV2.

    weights = MobileNet_V2_Weights.DEFAULT

    model = mobilenet_v2(weights=weights)

    # Replace ImageNet classifier with 4 classes.

    input_features = (
        model.classifier[1].in_features
    )

    model.classifier[1] = nn.Linear(
        input_features,
        len(CLASSES)
    )

    model = model.to(device)

    criterion = nn.CrossEntropyLoss()

    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=LEARNING_RATE
    )

    MODEL_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    best_validation_accuracy = -1.0

    print("\nStarting training...\n")

    for epoch in range(EPOCHS):

        model.train()

        running_loss = 0.0
        correct = 0
        total = 0

        for images, labels in train_loader:

            images = images.to(device)
            labels = labels.to(device)

            optimizer.zero_grad()

            outputs = model(images)

            loss = criterion(outputs, labels)

            loss.backward()

            optimizer.step()

            running_loss += (
                loss.item() * labels.size(0)
            )

            predictions = outputs.argmax(dim=1)

            total += labels.size(0)

            correct += (
                predictions == labels
            ).sum().item()

        train_accuracy = (
            100 * correct / total
        )

        train_loss = running_loss / total

        # Evaluate validation dataset.

        (
            validation_loss,
            validation_accuracy,
            _
        ) = evaluate(
            model,
            validation_loader,
            criterion,
            device
        )

        print(
            f"Epoch [{epoch + 1}/{EPOCHS}] "
            f"Loss: {train_loss:.4f} | "
            f"Train: {train_accuracy:.2f}% | "
            f"Val Loss: {validation_loss:.4f} | "
            f"Validation: "
            f"{validation_accuracy:.2f}%"
        )

        # Save the best-performing model.

        if (
            validation_accuracy
            > best_validation_accuracy
        ):

            best_validation_accuracy = (
                validation_accuracy
            )

            torch.save({
                "model_state_dict": model.state_dict(),
                "classes": CLASSES,
                "validation_accuracy": (
                    best_validation_accuracy
                ),
                "epoch": epoch + 1
            }, MODEL_PATH)

            print("Best model saved.")


    # ======================================
    # FINAL TESTING
    # ======================================

    print("\nTraining completed.")

    print(
        f"Best validation accuracy: "
        f"{best_validation_accuracy:.2f}%"
    )

    checkpoint = torch.load(
        MODEL_PATH,
        map_location=device,
        weights_only=True
    )

    model.load_state_dict(
        checkpoint["model_state_dict"]
    )

    (
        test_loss,
        test_accuracy,
        confusion
    ) = evaluate(
        model,
        test_loader,
        criterion,
        device
    )

    print("\nFinal testing results:")

    print(f"Test loss: {test_loss:.4f}")

    print(
        f"Test accuracy: {test_accuracy:.2f}%"
    )

    print("\nAccuracy by class:")

    for index, category in enumerate(CLASSES):

        class_total = (
            confusion[index].sum().item()
        )

        class_correct = (
            confusion[index, index].item()
        )

        accuracy = (
            100 * class_correct / class_total
            if class_total else 0
        )

        print(
            f"{category}: "
            f"{accuracy:.2f}% "
            f"({class_correct}/{class_total})"
        )

    print("\nConfusion matrix:")

    print("Class order:", CLASSES)

    print(confusion)

    print("\nModel saved to:", MODEL_PATH)


if __name__ == "__main__":

    train()



