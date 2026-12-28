from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QApplication,
    QComboBox,
    QProgressBar
)

from app.services.ai_recognition import (
    classify_ballot_image
)

from app.services.physical_ai_recognition import (
    classify_physical_image
)


class ClassificationWorker(QThread):

    completed = Signal(str, dict, str)

    def __init__(self, path, model_index, parent=None):
        super().__init__(parent)
        self.path = path
        self.model_index = model_index

    def run(self):
        try:
            if self.model_index == 0:
                result = classify_physical_image(self.path)
            else:
                result = classify_ballot_image(self.path)

            self.completed.emit(str(self.path), result, "")

        except Exception as error:
            self.completed.emit(str(self.path), {}, str(error))


class AiClassificationPanel(QWidget):

    classification_ready = Signal(str, dict)

    def __init__(self, parent=None):

        super().__init__(parent)

        self.image_path = None
        self._worker = None
        self._image_generation = 0
        self._job_generation = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Panel title

        title = QLabel("AI Image Classification")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        # Ballot type selection

        self.ballot_type = QComboBox()

        self.ballot_type.addItems([
            "Physical Ballot (V5)",
            "Digital Ballot (V3)"
        ])

        layout.addWidget(self.ballot_type)

        # Model information

        self.model_label = QLabel(
            "Model: MobileNetV2 V5"
        )

        layout.addWidget(self.model_label)

        self.ballot_type.currentIndexChanged.connect(
            self.update_model
        )

        # Prototype warning

        warning = QLabel(
            "Prototype AI predictions only. "
            "Human verification required. No automatic counting."
        )

        warning.setWordWrap(True)
        warning.setStyleSheet("color: #F59E0B;")

        layout.addWidget(warning)

        # Classification button

        self.classify_button = QPushButton(
            "Classify Image"
        )

        self.classify_button.setObjectName(
            "primaryButton"
        )

        self.classify_button.setEnabled(False)

        self.classify_button.clicked.connect(
            self.classify
        )

        layout.addWidget(self.classify_button)

        self.loading_bar = QProgressBar()
        self.loading_bar.setRange(0, 0)
        self.loading_bar.setTextVisible(False)
        self.loading_bar.setFixedHeight(10)

        self.loading_bar.setStyleSheet(
            "QProgressBar {"
            "background: #223044;"
            "border: none;"
            "border-radius: 5px;"
            "}"
            "QProgressBar::chunk {"
            "background: #22D3EE;"
            "border-radius: 5px;"
            "}"
        )

        self.loading_bar.hide()
        layout.addWidget(self.loading_bar)

        self.loading_label = QLabel(
            "Please wait. AI and OCR are processing..."
        )
        self.loading_label.setWordWrap(True)
        self.loading_label.setStyleSheet("color: #94A3B8;")
        self.loading_label.hide()
        layout.addWidget(self.loading_label)

        # Ballot status

        self.status_label = QLabel(
            "No image selected."
        )

        self.status_label.setWordWrap(True)

        layout.addWidget(self.status_label)

        # Candidate name

        self.candidate_label = QLabel("")

        self.candidate_label.setWordWrap(True)

        self.candidate_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self.candidate_label.setStyleSheet(
            "color: #22D3EE;"
            "font-weight: bold;"
            "font-size: 14px;"
        )

        self.candidate_label.hide()

        layout.addWidget(self.candidate_label)

        # Political party

        self.party_label = QLabel("")

        self.party_label.setWordWrap(True)

        self.party_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self.party_label.setStyleSheet(
            "font-weight: bold;"
            "font-size: 14px;"
        )

        self.party_label.hide()

        layout.addWidget(self.party_label)

        # OCR information

        self.ocr_label = QLabel("")

        self.ocr_label.setWordWrap(True)

        self.ocr_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        self.ocr_label.hide()

        layout.addWidget(self.ocr_label)

        # AI predictions

        self.results_label = QLabel(
            "No AI classification performed yet."
        )

        self.results_label.setWordWrap(True)

        self.results_label.setTextFormat(
            Qt.TextFormat.PlainText
        )

        layout.addWidget(self.results_label)

    def clear_candidate(self):

        self.candidate_label.clear()
        self.party_label.clear()
        self.ocr_label.clear()

        self.candidate_label.hide()
        self.party_label.hide()
        self.ocr_label.hide()

    def update_model(self, index):

        if index == 0:

            self.model_label.setText(
                "Model: MobileNetV2 V5"
            )

        else:

            self.model_label.setText(
                "Model: MobileNetV2 V3"
            )

        self.set_image(self.image_path)

    def set_image(self, image_path):

        self._image_generation += 1
        self.image_path = image_path
        self.classification_ready.emit(str(image_path or ''), {})

        self.clear_candidate()

        self.classify_button.setEnabled(
            bool(image_path) and self._worker is None
        )

        self.status_label.setStyleSheet("")

        if image_path:

            self.status_label.setText(
                "Ready for AI classification."
            )

            self.results_label.setText(
                "Click Classify Image to analyze "
                "the voting boxes."
            )

        else:

            self.status_label.setText(
                "No image selected."
            )

            self.results_label.setText(
                "No AI classification performed yet."
            )

    def classify(self):

        if not self.image_path or self._worker is not None:
            return

        self.classify_button.setEnabled(False)
        self.ballot_type.setEnabled(False)

        self.clear_candidate()

        self.status_label.setText(
            "Analyzing ballot image..."
        )

        self.status_label.setStyleSheet(
            "color: #22D3EE;"
        )

        self.results_label.setText("")

        self.classify_button.setText("Classifying Image...")
        self.loading_bar.show()
        self.loading_label.show()

        self._job_generation = self._image_generation

        self._worker = ClassificationWorker(
            self.image_path,
            self.ballot_type.currentIndex(),
            self
        )

        self._worker.completed.connect(self._show_result)
        self._worker.finished.connect(self._finish_loading)
        self._worker.start()

    def _show_result(self, path, result, error):

        if (
            path != str(self.image_path)
            or self._job_generation != self._image_generation
        ):
            return

        self.loading_bar.hide()
        self.loading_label.hide()

        try:
            if error:
                raise RuntimeError(error)

            self.model_label.setText(
                f"Model: {result['model']}"
            )

            status = result["status"].upper()

            colors = {
                "VALID": "#34D399",
                "INVALID": "#FB7185",
                "REVIEW": "#FBBF24",
                "NEEDS REVIEW": "#FBBF24"
            }

            color = colors.get(
                status,
                "#94A3B8"
            )

            self.status_label.setText(
                f"AI Prediction: {status}"
            )

            self.status_label.setStyleSheet(
                f"color: {color};"
                "font-weight: bold;"
                "font-size: 15px;"
            )

            # Display confirmed demo candidate

            if (
                status == "VALID"
                and result.get("candidate_matched")
            ):

                candidate = result.get(
                    "candidate_name"
                ) or "Unknown"

                party = result.get(
                    "party"
                ) or "Unknown"

                ocr_confidence = result.get(
                    "ocr_confidence", 0.0
                )

                candidate_id = result.get(
                    "candidate_id", "Unknown"
                )

                self.candidate_label.setText(
                    f"Candidate: "
                    f"{candidate}"
                )

                self.party_label.setText(
                    f"Political party: {party} (DEMO)"
                )

                self.ocr_label.setText(
                    f"ID: {candidate_id} | "
                    f"OCR confidence: "
                    f"{ocr_confidence:.2f}%"
                )

                self.ocr_label.setStyleSheet(
                    "color: #34D399;"
                )

                self.candidate_label.show()
                self.party_label.show()
                self.ocr_label.show()

            elif "candidate_matched" in result:

                self.candidate_label.setText(
                    "Selected candidate: Not confirmed"
                )

                self.party_label.setText(
                    "Political party: Not confirmed"
                )

                self.ocr_label.setText(
                    result.get(
                        "ocr_reason",
                        "Candidate not confirmed."
                    )
                )

                self.ocr_label.setStyleSheet(
                    "color: #FBBF24;"
                )

                self.candidate_label.show()
                self.party_label.show()
                self.ocr_label.show()

            # Display classification details

            lines = [
                f"Reason: {result['reason']}"
            ]

            if "detected_boxes" in result:

                lines.append(
                    f"Voting boxes detected: "
                    f"{result['detected_boxes']}"
                )


            for box in result["boxes"]:

                label = box["label"].replace(
                    "_", " "
                ).title()

                confidence = box["confidence"]

                lines.append(
                    f"Box {box['row']}: "
                    f"{label} ({confidence:.2f}%)"
                )

                if "colour" in box:

                    colour = box["colour"]

                    if colour != "undetermined":

                        lines[-1] += (
                            f" | {colour.title()} ink"
                        )


            selected = result["selected_row"]

            if selected is not None:

                lines.append(
                    f"Predicted candidate row: "
                    f"{selected}"
                )

            else:

                lines.append(
                    "Predicted candidate row: "
                    "Not confirmed"
                )

            self.results_label.setText(
                "\n".join(lines)
            )

            self.classification_ready.emit(str(self.image_path), result)

        except Exception as error:

            self.classification_ready.emit(str(self.image_path), {})

            self.clear_candidate()

            self.status_label.setText(
                "AI classification failed."
            )

            self.status_label.setStyleSheet(
                "color: #FB7185;"
            )

            self.results_label.setText(
                str(error)
            )

    def _finish_loading(self):

        worker = self._worker
        self._worker = None

        self.loading_bar.hide()
        self.loading_label.hide()

        self.classify_button.setText("Classify Image")
        self.classify_button.setEnabled(bool(self.image_path))
        self.ballot_type.setEnabled(True)

        if worker is not None:
            worker.deleteLater()

