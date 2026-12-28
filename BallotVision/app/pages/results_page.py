"""Constituency-scoped unofficial candidate results."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.core.candidates import leading_record
from app.core.utils import format_number, format_percent
from app.services.export_service import export_results_csv, export_results_summary
from app.widgets.candidate_rows import CandidateList, sort_candidates
from app.widgets.charts import candidate_bar_chart
from app.widgets.components import Card, EmptyState, NoticeBar, SectionTitle, StatCard
from app.widgets.location_bar import LocationBar


class ResultsPage(QWidget):
    navigate = Signal(str)

    def __init__(self, store, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self.setObjectName("pageBody")
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(12, 6, 12, 8)
        self.root.setSpacing(6)

        self.scope_notice = NoticeBar("", "error")
        self.root.addWidget(self.scope_notice)
        scope_row = QHBoxLayout()
        self.scope_label = QLabel("")
        self.scope_label.setObjectName("mutedLabel")
        self.scope_switch = QPushButton("Return to selected constituency")
        self.scope_switch.setObjectName("ghostButton")
        self.scope_switch.clicked.connect(lambda: self.store.set_data_scope("legacy"))
        scope_row.addWidget(self.scope_label, 1)
        scope_row.addWidget(self.scope_switch)
        self.root.addLayout(scope_row)
        self.location = LocationBar()
        self.location.location_changed.connect(self.store.set_demo_location)
        self.root.addWidget(self.location)

        self.empty = EmptyState(
            "No results for this constituency",
            "Totals are not copied between DUN seats. Open Johor N.01 Buloh Kasap for the seeded demo, or import ballots here.",
            "Import ballot image",
        )
        self.empty.action.clicked.connect(lambda: self.navigate.emit("scan"))
        self.root.addWidget(self.empty)

        self.content = QWidget()
        content = QVBoxLayout(self.content)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(6)

        self.stats_wrap = QWidget()
        stats = QGridLayout(self.stats_wrap)
        stats.setContentsMargins(0, 0, 0, 0)
        stats.setHorizontalSpacing(6)
        stats.setVerticalSpacing(0)
        self.total = StatCard("Scope total", "0", "This constituency only", icon="layers")
        self.valid = StatCard("Valid votes", "0", "Used for percentages", icon="shield", icon_color="#34D399")
        self.rejected = StatCard("Rejected", "0", "Not in percentages", icon="alert", icon_color="#FB7185")
        self.candidate_count = StatCard("Candidates", "0", "Fictional demo roster", icon="about")
        self.leader = StatCard("Leading", "—", "Unofficial only", icon="shield", icon_color="#22D3EE")
        for column, card in enumerate((self.total, self.valid, self.rejected, self.candidate_count, self.leader)):
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            card.layout.setContentsMargins(10, 8, 10, 8)
            card.layout.setSpacing(4)
            stats.addWidget(card, 0, column)
        content.addWidget(self.stats_wrap)

        self.provisional_card = Card()
        self.provisional_card.layout.addWidget(
            SectionTitle(
                "AI Provisional Results",
                "Physical DEMO only - not verified votes"
            )
        )

        self.provisional_summary = QLabel("")
        self.provisional_summary.setWordWrap(True)
        self.provisional_card.layout.addWidget(
            self.provisional_summary
        )

        self.provisional_candidates = QLabel("")
        self.provisional_candidates.setWordWrap(True)
        self.provisional_card.layout.addWidget(
            self.provisional_candidates
        )

        content.addWidget(self.provisional_card)


        self.review_row = QWidget()
        actions = QHBoxLayout(self.review_row)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(6)
        self.review_action = QPushButton("Review remaining flags")
        self.review_action.clicked.connect(lambda: self.navigate.emit("review"))
        actions.addWidget(self.review_action, 0)
        actions.addStretch(1)
        content.addWidget(self.review_row)

        split = QHBoxLayout()
        split.setSpacing(6)
        list_card = Card()
        list_card.layout.setContentsMargins(10, 8, 10, 8)
        list_card.layout.setSpacing(4)
        list_card.layout.addWidget(
            SectionTitle("Candidates", "Highest votes first · fictional names · % of valid votes")
        )
        self.candidate_list = CandidateList(scrollable=True, dense=True)
        list_card.layout.addWidget(self.candidate_list, 1)
        split.addWidget(list_card, 3)
        self.bar_card = Card()
        self.bar_card.layout.setContentsMargins(10, 8, 10, 8)
        self.bar_card.layout.setSpacing(4)
        self.bar_card.layout.addWidget(SectionTitle("Vote comparison", "Updates when Negeri or DUN changes"))
        self.bar_holder = QVBoxLayout()
        self.bar_holder.setContentsMargins(0, 0, 0, 0)
        self.bar_holder.setSpacing(0)
        self.bar_card.layout.addLayout(self.bar_holder, 1)
        split.addWidget(self.bar_card, 2)
        content.addLayout(split, 1)

        export_row = QHBoxLayout()
        export_row.setContentsMargins(0, 4, 0, 0)
        export_row.setSpacing(8)
        note = QLabel("Exports stay unofficial. No official winner is declared.")
        note.setObjectName("mutedLabel")
        note.setWordWrap(True)
        export_summary = QPushButton("Export summary")
        export_summary.clicked.connect(self._export_summary)
        export_csv = QPushButton("Export CSV")
        export_csv.setObjectName("primaryButton")
        export_csv.clicked.connect(self._export_csv)
        export_row.addWidget(note, 1)
        export_row.addWidget(export_summary, 0, Qt.AlignmentFlag.AlignVCenter)
        export_row.addWidget(export_csv, 0, Qt.AlignmentFlag.AlignVCenter)
        content.addLayout(export_row)
        self.root.addWidget(self.content, 1)

        self.store.changed.connect(self.refresh)
        self.refresh()

    def _replace(self, holder: QVBoxLayout, widget: QWidget) -> None:
        while holder.count():
            item = holder.takeAt(0)
            old = item.widget()
            if old is not None:
                old.deleteLater()
        holder.addWidget(widget)

    def refresh(self) -> None:
        election = self.store.data.get("election", {})
        supervisor_scope = self.store.data.get("active_data_scope") == "supervisor_demo"
        self.location.setVisible(not supervisor_scope)
        self.scope_label.setVisible(supervisor_scope)
        self.scope_switch.setVisible(supervisor_scope)
        if supervisor_scope:
            self.scope_label.setText(
                "DEMO ELECTION · DEMO-NEGERI-01 / DEMO-DUN-01 · Fictional assignments only"
            )
        else:
            self.location.apply_election(election)
        kind = election.get("data_kind", "none")
        has_data = supervisor_scope or kind in {"prototype_demo", "imported_session"}
        self.empty.setVisible(not has_data)
        self.content.setVisible(has_data)
        if not has_data:
            return
        stats = self.store.data["stats"]

        self.provisional_card.setVisible(supervisor_scope)

        if supervisor_scope:
            self.provisional_summary.setText(
                f"AI-predicted valid: {stats.get('provisional_valid', 0)}"
                f"  |  AI-predicted rejected: "
                f"{stats.get('provisional_rejected', 0)}"
            )

            lines = []

            for candidate in self.store.data["candidates"]:
                name = candidate["candidate_name"]
                votes = candidate.get("provisional_votes", 0)
                lines.append(f"{name}: {votes}")

            self.provisional_candidates.setText(
                "\n".join(lines)
            )
        else:
            self.provisional_summary.clear()
            self.provisional_candidates.clear()

        aggregate_demo = self.store.data.get("aggregate_demo")
        pending = stats["pending_reviews"]
        if aggregate_demo:
            result_stats = aggregate_demo["stats"]
            records = sort_candidates(aggregate_demo["candidates"])
            total = result_stats["aggregate_total"]
            valid = result_stats["valid"]
            rejected = result_stats["rejected"]
            notice = aggregate_demo["label"] + " Percentages use aggregate valid votes; this is not an SPR return."
            self.total.set_hint("Illustrative aggregate sum; not an individual ballot count")
            self.valid.set_hint("Illustrative aggregate only")
            self.rejected.set_hint("Illustrative aggregate only")
            leader = leading_record(records)
        else:
            records = sort_candidates(self.store.data["candidates"])
            total = stats["total_processed"]
            valid = stats["valid"]
            rejected = stats["rejected"]
            notice = (
                "DEMO individual ballot ledger results. Percentages use validated DEMO vote records; "
                "these fictional assignments are not SPR data."
                if supervisor_scope
                else "Individual ballot ledger results. Percentages use vote records; "
                "this is not an SPR return."
            )
            self.total.set_hint(
                "Distinct supervisor DEMO ballot records"
                if supervisor_scope
                else "Distinct ballot records in this constituency"
            )
            self.valid.set_hint("Derived from individual vote records")
            self.rejected.set_hint("Rejected ballot records")
            leader = leading_record(records) if pending == 0 else None
        notice_label = self.scope_notice.findChild(QLabel, "noticeText")
        if notice_label:
            notice_label.setText(notice)
        self.total.set_value(format_number(total))
        self.valid.set_value(format_number(valid))
        self.rejected.set_value(format_number(rejected))
        self.candidate_count.set_value(str(len(records)))
        self.review_row.setVisible(pending > 0)
        self.review_action.setText(f"Review {pending} flagged ballot(s)")
        if leader:
            share = leader["vote_count"] / valid * 100 if valid else 0
            self.leader.set_value(leader["candidate_name"])
            self.leader.set_hint(f"{format_percent(share)} of valid votes · unofficial")
        elif pending:
            self.leader.set_value("Not declared")
            self.leader.set_hint("Reviews outstanding")
        else:
            self.leader.set_value("Not declared")
            self.leader.set_hint("Incomplete or tied")
        if supervisor_scope:
            provisional_valid = stats.get("provisional_valid", 0)
            provisional_rejected = stats.get("provisional_rejected", 0)
            uncertain = stats.get("uncertain_pending", pending)
            verification = stats.get("verification_pending", 0)

            self.total.set_label("Total ballots")
            self.total.set_hint("Fictional DEMO records")

            self.valid.set_label("Provisional valid")
            self.valid.set_value(format_number(provisional_valid))
            self.valid.set_hint(f"Verified votes: {valid}")

            self.rejected.set_label("Provisional rejected")
            self.rejected.set_value(format_number(provisional_rejected))
            self.rejected.set_hint(f"Verified rejected: {rejected}")

            self.leader.set_label("Needs Review")
            self.leader.set_value(str(uncertain))
            self.leader.set_hint(
                f"Awaiting AI verification: {verification}"
            )

            self.review_row.setVisible(pending > 0)

            if uncertain > 0:
                self.review_action.setText(
                    f"Review {uncertain} uncertain ballot(s)"
                )
            else:
                self.review_action.setText(
                    f"Verify {verification} AI prediction(s)"
                )

            display_records = []

            for candidate in self.store.data["candidates"]:
                record = dict(candidate)
                record["vote_count"] = int(
                    candidate.get("provisional_votes", 0)
                )
                record["result_status"] = "none"
                display_records.append(record)

            display_records = sort_candidates(display_records)

            provisional_valid = stats.get("provisional_valid", 0)

            self.candidate_list.set_records(
                display_records, provisional_valid
            )

            self._replace(
                self.bar_holder,
                candidate_bar_chart(display_records)
            )

            if notice_label:
                notice_label.setText(
                    "Fictional DEMO: candidate list and chart show "
                    "unverified AI provisional tallies. "
                    "Top statistics show provisional predictions with verified totals shown separately."
                )
        else:
            self.total.set_label("Scope total")
            self.valid.set_label("Valid votes")
            self.rejected.set_label("Rejected")
            self.leader.set_label("Leading")

            self.candidate_list.set_records(records, valid)
            self._replace(
                self.bar_holder, candidate_bar_chart(records)
            )

    def _export_csv(self) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self,
            "Export unofficial results",
            "ballotvision_simulated_results.csv",
            "CSV files (*.csv)",
        )
        if not path:
            return
        data = dict(self.store.data)
        data["candidates"] = sort_candidates(self.store.data["candidates"])
        if self.store.data.get("active_data_scope") == "supervisor_demo":
            data["aggregate_demo"] = None
            data["election"] = {
                "name": "Supervisor-approved DEMO Election",
                "negeri": "DEMO-NEGERI-01",
                "dun": "DEMO-DUN-01",
                "dun_code": "DEMO-DUN-01",
                "data_kind": "supervisor_demo",
            }
        export_results_csv(path, data)
        self.store.record_export("results CSV", path)

    def _export_summary(self) -> None:
        path, _filter = QFileDialog.getSaveFileName(
            self,
            "Export unofficial summary",
            "ballotvision_simulated_summary.txt",
            "Text files (*.txt)",
        )
        if not path:
            return
        data = dict(self.store.data)
        data["candidates"] = sort_candidates(self.store.data["candidates"])
        if self.store.data.get("active_data_scope") == "supervisor_demo":
            data["aggregate_demo"] = None
            data["election"] = {
                "name": "Supervisor-approved DEMO Election",
                "negeri": "DEMO-NEGERI-01",
                "dun": "DEMO-DUN-01",
                "dun_code": "DEMO-DUN-01",
                "data_kind": "supervisor_demo",
            }
        export_results_summary(path, data)
        self.store.record_export("results summary", path)
