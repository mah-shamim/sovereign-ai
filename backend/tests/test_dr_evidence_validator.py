import copy
import hashlib

import pytest

from app.scripts.validate_dr_evidence import validate_evidence


def valid_report():
    return {
        "drill_id": "synthetic-demo-2026-001",
        "status": "executed",
        "environment": "isolated-synthetic",
        "git_sha": "a" * 40,
        "started_at": "2026-12-07T10:00:00Z",
        "completed_at": "2026-12-07T10:30:00Z",
        "backup_completed_at": "2026-12-07T10:05:00Z",
        "restore_started_at": "2026-12-07T10:10:00Z",
        "restore_completed_at": "2026-12-07T10:20:00Z",
        "last_committed_transaction_at": "2026-12-07T10:04:00Z",
        "last_restored_transaction_at": "2026-12-07T10:03:30Z",
        "dataset_rows": 100,
        "last_committed_sequence": 500,
        "restored_sequence": 499,
        "image_digests": {"api": "sha256:" + "b" * 64, "web": "sha256:" + "c" * 64},
        "checks": {
            "tenant_rls": True,
            "ledger_invariants": True,
            "audit_chain": True,
            "object_references": True,
            "application_smoke": True,
        },
        "load_metrics": {
            "concurrency": 5,
            "duration_seconds": 60,
            "request_count": 100,
            "error_count": 0,
            "p50_ms": 20,
            "p95_ms": 50,
            "p99_ms": 80,
        },
        "operator": "operator-a",
        "approver": "approver-b",
        "independent_reviewer": "reviewer-c",
        "evidence_artifacts": [
            {"name": "restore-log.txt", "sha256": hashlib.sha256(b"synthetic log").hexdigest()}
        ],
    }


def test_complete_evidence_is_only_eligible_for_independent_review():
    result = validate_evidence(valid_report())
    assert result["status"] == "complete_for_independent_review"
    assert result["eligible_for_independent_review"] is True
    assert result["accepted"] is False
    assert result["calculated_rpo_seconds"] == 30
    assert result["calculated_rto_seconds"] == 600


@pytest.mark.parametrize("field,value", [
    ("status", "planned"),
    ("environment", "production"),
    ("git_sha", "main"),
])
def test_rejects_unexecuted_or_unverifiable_context(field, value):
    report = valid_report()
    report[field] = value
    with pytest.raises(ValueError):
        validate_evidence(report)


def test_rejects_missing_integrity_check():
    report = valid_report()
    report["checks"]["audit_chain"] = False
    with pytest.raises(ValueError, match="audit_chain"):
        validate_evidence(report)


def test_rejects_same_operator_and_independent_reviewer():
    report = valid_report()
    report["independent_reviewer"] = report["operator"]
    with pytest.raises(ValueError, match="three distinct"):
        validate_evidence(report)


def test_rejects_mutable_image_tag_instead_of_digest():
    report = valid_report()
    report["image_digests"]["api"] = "latest"
    with pytest.raises(ValueError, match="immutable sha256"):
        validate_evidence(report)


def test_rejects_timezone_naive_timestamp():
    report = valid_report()
    report["restore_completed_at"] = "2026-12-07T10:20:00"
    with pytest.raises(ValueError, match="explicit timezone"):
        validate_evidence(report)


def test_rejects_percentiles_out_of_order():
    report = valid_report()
    report["load_metrics"]["p95_ms"] = 10
    with pytest.raises(ValueError, match="p50 <= p95 <= p99"):
        validate_evidence(report)


def test_rejects_restored_sequence_ahead_of_source():
    report = valid_report()
    report["restored_sequence"] = 501
    with pytest.raises(ValueError, match="cannot exceed"):
        validate_evidence(report)


def test_rejects_missing_artifact_hash():
    report = valid_report()
    report["evidence_artifacts"][0]["sha256"] = "not-a-hash"
    with pytest.raises(ValueError, match="SHA-256"):
        validate_evidence(report)


@pytest.mark.parametrize("field,value", [
    ("duration_seconds", float("nan")),
    ("p95_ms", float("inf")),
    ("p99_ms", float("-inf")),
])
def test_rejects_non_finite_latency_and_duration(field, value):
    report = valid_report()
    report["load_metrics"][field] = value
    with pytest.raises(ValueError, match="finite"):
        validate_evidence(report)


@pytest.mark.parametrize("field,value", [
    ("concurrency", 2.5),
    ("request_count", float("nan")),
    ("error_count", 0.5),
])
def test_rejects_non_integer_load_counters(field, value):
    report = valid_report()
    report["load_metrics"][field] = value
    with pytest.raises(ValueError, match="integer"):
        validate_evidence(report)


@pytest.mark.parametrize("field,value", [
    ("dataset_rows", 1.5),
    ("last_committed_sequence", float("inf")),
    ("restored_sequence", True),
])
def test_rejects_non_integer_restore_counters(field, value):
    report = valid_report()
    report[field] = value
    with pytest.raises(ValueError, match="integer"):
        validate_evidence(report)


def test_rejects_integer_too_large_for_finite_metric_representation():
    report = valid_report()
    report["load_metrics"]["duration_seconds"] = 10 ** 10000
    with pytest.raises(ValueError, match="finite"):
        validate_evidence(report)
