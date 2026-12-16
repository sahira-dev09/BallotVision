"""Write demonstration CSV and summary files. These are not official returns."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path


NOTICE = "SIMULATED RESULTS — NOT OFFICIAL"


def _write_candidate_rows(writer, candidates: list[dict], valid: int) -> None:
    writer.writerow(["Candidate ID", "Candidate", "Party", "Votes", "Percentage of valid votes"])
    for item in candidates:
        votes = int(item.get("vote_count", item.get("votes", 0)))
        percent = (votes / valid * 100) if valid else 0
        writer.writerow(
            [
                item.get("candidate_id", ""),
                item.get("candidate_name", item.get("name", "")),
                item.get("party_name", ""),
                votes,
                f"{percent:.1f}%",
            ]
        )


def export_results_csv(path: str, store_data: dict) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        election = store_data.get("election", {})
        writer.writerow(["NOTICE", NOTICE])
        writer.writerow(["Generated", datetime.now().isoformat(timespec="seconds")])
        writer.writerow(["Election", election.get("name", "")])
        writer.writerow(["Negeri", election.get("negeri", "")])
        writer.writerow(["DUN", election.get("dun", "")])
        writer.writerow(["Dataset", election.get("data_kind", "simulated")])
        writer.writerow([])
        if store_data.get("active_data_scope") == "supervisor_demo":
            writer.writerow(
                [
                    "SCOPE",
                    "Supervisor-approved fictional DEMO election ledger; separate from selected constituency and aggregate figures.",
                ]
            )
            writer.writerow([])
        aggregate = store_data.get("aggregate_demo")
        if aggregate:
            aggregate_stats = aggregate["stats"]
            writer.writerow(["SCOPE", aggregate["label"]])
            _write_candidate_rows(writer, aggregate["candidates"], aggregate_stats["valid"])
            writer.writerow(["Illustrative aggregate total (valid + rejected)", aggregate_stats["aggregate_total"]])
            writer.writerow(["Illustrative aggregate valid votes", aggregate_stats["valid"]])
            writer.writerow(["Illustrative aggregate rejected ballots", aggregate_stats["rejected"]])
            writer.writerow([])

        stats = store_data["stats"]
        writer.writerow(["SCOPE", "Individual ballot processing ledger"])
        _write_candidate_rows(writer, store_data["candidates"], stats["valid"])
        writer.writerow(["Distinct ledger ballot records", stats["total_processed"]])
        writer.writerow(["Ledger valid votes", stats["valid"]])
        writer.writerow(["Ledger rejected ballots", stats["rejected"]])
        writer.writerow(["Ledger pending reviews", stats["pending_reviews"]])


def export_results_summary(path: str, store_data: dict) -> None:
    stats = store_data["stats"]
    lines = [
        "BallotVision — Simulated Vote Summary",
        NOTICE,
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
        f"Election: {store_data.get('election', {}).get('name', '')}",
        f"Negeri: {store_data.get('election', {}).get('negeri', '')}",
        f"DUN: {store_data.get('election', {}).get('dun', '')}",
        f"Dataset: {store_data.get('election', {}).get('data_kind', '')}",
    ]
    if store_data.get("active_data_scope") == "supervisor_demo":
        lines.extend(
            [
                "",
                "SUPERVISOR-APPROVED FICTIONAL DEMO ELECTION",
                "This ledger is separate from the selected constituency and aggregate demonstration figures.",
            ]
        )
    aggregate = store_data.get("aggregate_demo")
    if aggregate:
        aggregate_stats = aggregate["stats"]
        lines.extend(
            [
                "",
                "ILLUSTRATIVE AGGREGATE DEMONSTRATION STATISTICS",
                aggregate["label"],
                f"Aggregate total (valid + rejected): {aggregate_stats['aggregate_total']}",
                f"Aggregate valid votes: {aggregate_stats['valid']}",
                f"Aggregate rejected ballots: {aggregate_stats['rejected']}",
                "Candidate totals (fictional names; aggregate-only):",
            ]
        )
        _append_candidate_summary(lines, aggregate["candidates"], aggregate_stats["valid"])

    lines.extend(
        [
            "",
            "INDIVIDUAL BALLOT PROCESSING LEDGER",
            f"Distinct ballot records: {stats['total_processed']}",
            f"Valid votes: {stats['valid']}",
            f"Rejected ballots: {stats['rejected']}",
            f"Pending reviews: {stats['pending_reviews']}",
            "Candidate totals from individual vote records:",
        ]
    )
    _append_candidate_summary(lines, store_data["candidates"], stats["valid"])
    lines.append("")
    lines.append("This file is a UI prototype export. It is not an official election result.")
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def _append_candidate_summary(lines: list[str], candidates: list[dict], valid: int) -> None:
    for item in candidates:
        votes = int(item.get("vote_count", item.get("votes", 0)))
        percent = (votes / valid * 100) if valid else 0
        lines.append(
            f"- {item.get('candidate_name', item.get('name', ''))}: {votes} ({percent:.1f}%)"
        )


def export_audit_csv(path: str, events: list[dict], time_format: str) -> None:
    from app.core.utils import format_timestamp

    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["NOTICE", "PROTOTYPE AUDIT LOG — NOT TAMPER-PROOF"])
        writer.writerow(
            [
                "Timestamp",
                "Activity ID",
                "User",
                "Action",
                "Related",
                "Type",
                "Status",
                "Data scope",
                "Detail",
            ]
        )
        for event in events:
            writer.writerow(
                [
                    format_timestamp(event["time"], time_format),
                    event["id"],
                    event["user"],
                    event["action"],
                    event["related"],
                    event["type"],
                    event["status"],
                    "Supervisor DEMO"
                    if event.get("data_scope") == "supervisor_demo"
                    else "Selected constituency",
                    event["detail"],
                ]
            )
