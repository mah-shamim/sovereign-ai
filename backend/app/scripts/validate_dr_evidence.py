"""Validate a completed synthetic DR drill evidence bundle.

This tool checks evidence completeness and consistency. It never certifies DR,
sets an accepted status, or substitutes for an independent reviewer.
"""
import argparse
import hashlib
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


REQUIRED_CHECKS = (
    "tenant_rls",
    "ledger_invariants",
    "audit_chain",
    "object_references",
    "application_smoke",
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit timezone")
    return parsed


def _positive_number(value: Any, field: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    try:
        numeric = float(value)
    except OverflowError:
        raise ValueError(f"{field} must be a finite number") from None
    if not math.isfinite(numeric):
        raise ValueError(f"{field} must be a finite number")
    if numeric < 0 or (numeric == 0 and not allow_zero):
        raise ValueError(f"{field} must be {'non-negative' if allow_zero else 'positive'}")
    return numeric


def _non_negative_integer(value: Any, field: str, *, allow_zero: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{field} must be {'a non-negative integer' if allow_zero else 'a positive integer'}")
    return value


def validate_evidence(report: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(report, dict):
        raise ValueError("Evidence report must be a JSON object")
    required = (
        "drill_id", "status", "environment", "git_sha", "started_at",
        "completed_at", "backup_completed_at", "restore_started_at",
        "restore_completed_at", "last_committed_transaction_at",
        "last_restored_transaction_at", "dataset_rows", "last_committed_sequence",
        "restored_sequence", "image_digests", "checks", "load_metrics",
        "operator", "approver", "independent_reviewer", "evidence_artifacts",
    )
    missing = [key for key in required if key not in report]
    if missing:
        raise ValueError("Missing required fields: " + ", ".join(missing))
    if report["status"] != "executed":
        raise ValueError("status must be 'executed'; planned or simulated drills are not evidence")
    if report["environment"] != "isolated-synthetic":
        raise ValueError("environment must be 'isolated-synthetic'")
    if not isinstance(report["drill_id"], str) or not report["drill_id"].strip():
        raise ValueError("drill_id must be non-empty")
    if not isinstance(report["git_sha"], str) or not GIT_SHA_RE.fullmatch(report["git_sha"]):
        raise ValueError("git_sha must be a full 40-character commit SHA")

    times = {key: _timestamp(report[key], key) for key in (
        "started_at", "completed_at", "backup_completed_at", "restore_started_at",
        "restore_completed_at", "last_committed_transaction_at",
        "last_restored_transaction_at",
    )}
    if not (times["started_at"] <= times["backup_completed_at"] <= times["restore_started_at"]
            <= times["restore_completed_at"] <= times["completed_at"]):
        raise ValueError("Drill/backup/restore timestamps are out of order")
    if times["last_restored_transaction_at"] > times["last_committed_transaction_at"]:
        raise ValueError("Restored transaction timestamp cannot be newer than the source checkpoint")

    for field in ("dataset_rows", "last_committed_sequence", "restored_sequence"):
        _non_negative_integer(report[field], field, allow_zero=(field != "dataset_rows"))
    if report["dataset_rows"] < 1:
        raise ValueError("dataset_rows must be greater than zero")
    if report["restored_sequence"] > report["last_committed_sequence"]:
        raise ValueError("Restored sequence cannot exceed the source committed sequence")

    digests = report["image_digests"]
    if not isinstance(digests, dict) or not digests:
        raise ValueError("image_digests must be a non-empty object")
    for name, digest in digests.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError("Every image digest must be an immutable sha256 digest")

    checks = report["checks"]
    if not isinstance(checks, dict):
        raise ValueError("checks must be an object")
    failed = [name for name in REQUIRED_CHECKS if checks.get(name) is not True]
    if failed:
        raise ValueError("Required integrity checks are missing or failed: " + ", ".join(failed))

    metrics = report["load_metrics"]
    if not isinstance(metrics, dict):
        raise ValueError("load_metrics must be an object")
    for field in ("concurrency", "duration_seconds", "request_count", "p50_ms", "p95_ms", "p99_ms", "error_count"):
        if field not in metrics:
            raise ValueError(f"load_metrics.{field} is required")
    _non_negative_integer(metrics["concurrency"], "load_metrics.concurrency")
    _non_negative_integer(metrics["request_count"], "load_metrics.request_count")
    _non_negative_integer(metrics["error_count"], "load_metrics.error_count", allow_zero=True)
    _positive_number(metrics["duration_seconds"], "load_metrics.duration_seconds")
    for field in ("p50_ms", "p95_ms", "p99_ms"):
        _positive_number(metrics[field], f"load_metrics.{field}", allow_zero=True)
    if metrics["request_count"] < 1:
        raise ValueError("load_metrics.request_count must be greater than zero")
    if metrics["error_count"] > metrics["request_count"]:
        raise ValueError("error_count cannot exceed request_count")
    if not (metrics["p50_ms"] <= metrics["p95_ms"] <= metrics["p99_ms"]):
        raise ValueError("Latency percentiles must satisfy p50 <= p95 <= p99")

    people = [report[key] for key in ("operator", "approver", "independent_reviewer")]
    if any(not isinstance(person, str) or not person.strip() for person in people):
        raise ValueError("operator, approver and independent_reviewer must be named")
    if len({person.strip().casefold() for person in people}) != 3:
        raise ValueError("Operator, approver and independent reviewer must be three distinct people")

    artifacts = report["evidence_artifacts"]
    if not isinstance(artifacts, list) or not artifacts:
        raise ValueError("evidence_artifacts must be a non-empty array")
    for artifact in artifacts:
        if not isinstance(artifact, dict) or not isinstance(artifact.get("name"), str) or not artifact["name"].strip():
            raise ValueError("Each evidence artifact requires a name")
        if not isinstance(artifact.get("sha256"), str) or not SHA256_RE.fullmatch(artifact["sha256"]):
            raise ValueError("Each evidence artifact requires a lowercase SHA-256 digest")

    rpo_seconds = (times["last_committed_transaction_at"] - times["last_restored_transaction_at"]).total_seconds()
    rto_seconds = (times["restore_completed_at"] - times["restore_started_at"]).total_seconds()
    return {
        "operation": "synthetic-dr-evidence-validation",
        "status": "complete_for_independent_review",
        "eligible_for_independent_review": True,
        "accepted": False,
        "drill_id": report["drill_id"],
        "calculated_rpo_seconds": rpo_seconds,
        "calculated_rto_seconds": rto_seconds,
        "required_checks_passed": list(REQUIRED_CHECKS),
        "evidence_artifact_count": len(artifacts),
        "warning": "Completeness validation only; independent reviewer must verify raw evidence and formally accept or reject.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Path to completed DR evidence JSON")
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        result = validate_evidence(report)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
