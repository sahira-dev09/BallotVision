"""Officer overview: constituency, workload, and the next required action."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.utils import format_number, format_percent
from app.widgets.candidate_rows import CandidateList
from app.widgets.charts import activity_chart
from app.widgets.components import Card, EmptyState, SectionTitle, StatCard, aligned_item, style_data_table
from app.widgets.location_bar import LocationBar


class DashboardPage(QWidget):
    navigate = Signal(str)

    def __init__(self, store, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self.setObjectName("pageBody")
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(12, 6, 12, 8)
        self.root.setSpacing(6)
        self.location = LocationBar()
        self.location.location_changed.connect(self.store.set_demo_location)
        self.root.addWidget(self.location)
        scope_row = QHBoxLayout()
        self.scope_label = QLabel("Selected constituency data")
        self.scope_label.setObjectName("mutedLabel")
        self.scope_switch = QPushButton("Return to selected constituency")
        self.scope_switch.setObjectName("ghostButton")
        self.scope_switch.clicked.connect(lambda: self.store.set_data_scope("legacy"))
        scope_row.addWidget(self.scope_label, 1)
        scope_row.addWidget(self.scope_switch)
        self.root.addLayout(scope_row)
        self.metrics = self._build_metrics()
        self.root.addWidget(self.metrics)
        self.root.addWidget(self._build_action_row())
        self.candidate_card = Card()
        header = QHBoxLayout()
        header.addWidget(
            SectionTitle("Candidate vote overview"),
            1,
        )
        self.results_link = QPushButton("Open full results")
        self.results_link.setObjectName("ghostButton")
        self.results_link.clicked.connect(lambda: self.navigate.emit("results"))
        header.addWidget(self.results_link, 0, Qt.AlignmentFlag.AlignRight)
        self.candidate_card.layout.addLayout(header)
        self.candidate_scope = QLabel()
        self.candidate_scope.setObjectName("mutedLabel")
        self.candidate_scope.setWordWrap(True)
        self.candidate_card.layout.addWidget(self.candidate_scope)
        self.candidate_list = CandidateList()
        self.candidate_card.layout.addWidget(self.candidate_list)
        self.root.addWidget(self.candidate_card)
        self.overview = self._build_overview()
        self.root.addLayout(self.overview, 1)
        self.empty = EmptyState(
            "No ballots for this constituency",
            "Demonstration figures exist only for Johor N.01 Buloh Kasap. "
            "Other DUN seats stay empty until you import images here.",
            "Import ballot image",
        )
        self.empty.action.clicked.connect(lambda: self.navigate.emit("scan"))
        self.empty.setVisible(False)
        self.root.addWidget(self.empty, 1)
        self.store.changed.connect(self.refresh)
        self.refresh()

    def _build_metrics(self) -> QWidget:
        wrap = QWidget()
        stats_row = QGridLayout(wrap)
        stats_row.setContentsMargins(0, 0, 0, 0)
        stats_row.setHorizontalSpacing(10)
        self.card_total = StatCard("Ledger ballots", "0", icon="layers", icon_color="#22D3EE")
        self.card_valid = StatCard("Ledger valid votes", "0", icon="shield", icon_color="#34D399")
        self.card_flagged = StatCard("Ledger pending", "0", icon="alert", icon_color="#FBBF24")
        self.card_rejected = StatCard(
            "Rejected", "0",
            icon="alert", icon_color="#FB7185"
        )
        for column, card in enumerate((
            self.card_total,
            self.card_valid,
            self.card_rejected,
            self.card_flagged
        )):
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            stats_row.addWidget(card, 0, column)
            stats_row.setColumnStretch(column, 1)
        return wrap

    def _build_action_row(self) -> QFrame:
        row = QFrame()
        row.setObjectName("compactStatus")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(10)
        self.status_note = QLabel()
        self.status_note.setObjectName("mutedLabel")
        self.status_note.setWordWrap(True)
        self.primary_action = QPushButton("Review flagged ballots")
        self.primary_action.setObjectName("primaryButton")
        self.primary_action.clicked.connect(self._run_primary)
        self.secondary_action = QPushButton("Import image")
        self.secondary_action.setObjectName("ghostButton")
        self.secondary_action.clicked.connect(lambda: self.navigate.emit("scan"))
        layout.addWidget(self.status_note, 1)
        layout.addWidget(self.secondary_action)
        layout.addWidget(self.primary_action)
        self._primary_target = "review"
        return row

    def _build_overview(self) -> QHBoxLayout:
        charts = QHBoxLayout()
        charts.setSpacing(6)
        self.activity_card = Card()
        self.activity_card.layout.addWidget(SectionTitle("Activity overview"))
        self.activity_scope = QLabel()
        self.activity_scope.setObjectName("mutedLabel")
        self.activity_scope.setWordWrap(True)
        self.activity_card.layout.addWidget(self.activity_scope)
        self.activity_holder = QVBoxLayout()
        self.activity_card.layout.addLayout(self.activity_holder, 1)
        self.events_card = Card()
        self.events_card.layout.addWidget(
            SectionTitle("Recent Activity", "Recorded work at this location")
        )
        self.events_table = QTableWidget(0, 3)
        self.events_table.setHorizontalHeaderLabels(["Event / Activity", "Officer", "Time"])
        self.events_table.setObjectName("activityTable")
        style_data_table(self.events_table)
        header = self.events_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.events_table.setColumnWidth(1, 120)
        self.events_table.setColumnWidth(2, 84)
        self.events_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.events_empty = QLabel("No events for this constituency yet.")
        self.events_empty.setObjectName("mutedLabel")
        self.events_card.layout.addWidget(self.events_table, 1)
        self.events_card.layout.addWidget(self.events_empty)
        charts.addWidget(self.activity_card, 3)
        charts.addWidget(self.events_card, 2)
        return charts

    def _run_primary(self) -> None:
        self.navigate.emit(self._primary_target)

    def _replace_chart(self, holder: QVBoxLayout, widget: QWidget) -> None:
        while holder.count():
            item = holder.takeAt(0)
            old = item.widget()
            if old is not None:
                old.deleteLater()
        holder.addWidget(widget)

    def refresh(self) -> None:
        election = self.store.data["election"]
        supervisor_scope = self.store.data.get("active_data_scope") == "supervisor_demo"
        self.location.setVisible(not supervisor_scope)
        self.scope_label.setVisible(supervisor_scope)
        self.scope_switch.setVisible(supervisor_scope)
        if supervisor_scope:
            self.scope_label.setText(
                "DEMO ELECTION · Automatically identified from the complete candidate slate · Not official SPR data"
            )
        else:
            self.location.apply_election(election)
        kind = election.get("data_kind", "none")
        has_data = supervisor_scope or kind in {"prototype_demo", "imported_session"}
        self.metrics.setVisible(has_data)
        self.candidate_card.setVisible(has_data)
        self.activity_card.setVisible(has_data)
        self.events_card.setVisible(has_data)
        self.empty.setVisible(not has_data)
        if not has_data:
            self.status_note.setText("Select Johor N.01 for the seeded demo, or import an image for this DUN.")
            self.primary_action.setText("Import ballot image")
            self._primary_target = "scan"
            self.secondary_action.setVisible(False)
            self.card_total.set_value("0")
            self.card_valid.set_value("0")
            self.card_flagged.set_value("0")
            return

        self.secondary_action.setVisible(True)
        stats = self.store.data["stats"]
        aggregate_demo = self.store.data.get("aggregate_demo")
        total = max(1, stats["total_processed"])
        pending = stats["pending_reviews"]
        self.card_total.set_value(format_number(stats["total_processed"]))
        scope_name = (
            "DEMO-DUN-01 (fictional)"
            if supervisor_scope
            else election.get("dun")
        )
        self.card_total.set_hint(f"Individual ballot ledger · {scope_name}")
        self.card_valid.set_value(format_number(stats["valid"]))
        self.card_valid.set_hint(f"{format_percent(stats['valid'] / total * 100)} of ledger ballots")
        self.card_flagged.set_value(format_number(pending))
        self.card_flagged.set_hint("Pending records in the individual ledger")
        if pending:
            self.status_note.setText(
                f"{pending} ballot(s) need a decision before results can be treated as complete for {scope_name}."
            )
            self.primary_action.setText(f"Review {pending} flagged ballot(s)")
            self._primary_target = "review"
            self.secondary_action.setText("Import image")
        else:
            self.status_note.setText(f"No flagged ballots waiting for {scope_name}.")
            self.primary_action.setText("Open vote results")
            self._primary_target = "results"
            self.secondary_action.setText("Import image")

        self.card_rejected.set_value(
            format_number(stats["rejected"])
        )
        self.card_rejected.set_label("Ledger rejected")
        self.card_rejected.set_hint("Verified rejected ballots")
        self.card_total.set_label("Ledger ballots")
        self.card_valid.set_label("Ledger valid votes")
        self.card_flagged.set_label("Ledger pending")

        if supervisor_scope:
            provisional_valid = stats.get("provisional_valid", 0)
            provisional_rejected = stats.get("provisional_rejected", 0)
            uncertain = stats.get("uncertain_pending", pending)
            verification = stats.get("verification_pending", 0)

            self.card_total.set_label("Total ballots")
            self.card_total.set_hint("Fictional DEMO records")

            self.card_valid.set_label("Provisional valid")
            self.card_valid.set_value(format_number(provisional_valid))
            self.card_valid.set_hint(
                f"Verified votes: {stats['valid']}"
            )

            self.card_rejected.set_label("Provisional rejected")
            self.card_rejected.set_value(
                format_number(provisional_rejected)
            )
            self.card_rejected.set_hint(
                f"Verified rejected: {stats['rejected']}"
            )

            self.card_flagged.set_label("Needs Review")
            self.card_flagged.set_value(format_number(uncertain))
            self.card_flagged.set_hint(
                f"Awaiting AI verification: {verification}"
            )

            self.status_note.setText(
                f"{uncertain} uncertain ballot(s). "
                f"{verification} AI prediction(s) awaiting verification."
            )

            if uncertain:
                self.primary_action.setText(
                    f"Review {uncertain} flagged ballot(s)"
                )
                self._primary_target = "review"
            else:
                self.primary_action.setText("Open vote results")
                self._primary_target = "results"

        if aggregate_demo:
            records = aggregate_demo["candidates"]
            candidate_total = aggregate_demo["stats"]["valid"]
            activity = aggregate_demo["activity"]
            self.candidate_scope.setText(aggregate_demo["label"])
            self.activity_scope.setText(
                "Illustrative aggregate activity; separate from the individual ballot ledger."
            )
        else:
            records = self.store.data["candidates"]
            candidate_total = stats["valid"]
            activity = self.store.data["activity"]
            self.candidate_scope.setText(
                "DEMO candidate totals from vote records; not official SPR data."
                if supervisor_scope
                else "Candidate totals derived from this location's individual vote records."
            )
            self.activity_scope.setText("Activity associated with this ballot processing session.")
        if supervisor_scope:
            records = []

            for candidate in self.store.data["candidates"]:
                record = dict(candidate)
                record["vote_count"] = int(
                    candidate.get("provisional_votes", 0)
                )
                record["result_status"] = "none"
                records.append(record)

            candidate_total = stats.get("provisional_valid", 0)

            self.candidate_scope.setText(
                "AI provisional DEMO tallies - not verified votes."
            )

        self.candidate_list.set_records(records, candidate_total, limit=3, compact=True)
        self._replace_chart(self.activity_holder, activity_chart(activity))
        events = self.store.data.get("processing_events", [])[:6]
        self.events_table.setVisible(bool(events))
        self.events_empty.setVisible(not events)
        self.events_table.setRowCount(len(events))
        for index, event in enumerate(events):
            activity = aligned_item(event.get("description") or "—")
            officer_name = event.get("officer") or event.get("user") or ""
            officer = aligned_item(officer_name or "Unavailable")
            if not officer_name:
                officer.setForeground(QColor("#64748B"))
                officer.setToolTip("Officer name is not recorded for this event.")
            when = aligned_item(event.get("time") or "—")
            self.events_table.setItem(index, 0, activity)
            self.events_table.setItem(index, 1, officer)
            self.events_table.setItem(index, 2, when)
        self.events_table.resizeRowsToContents()
