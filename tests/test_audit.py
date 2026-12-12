"""Tests for the hash-chained audit log."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kavach.audit import AuditLog
from kavach.models import Decision, PaymentRequest, ReasonCode


@pytest.fixture
def log_path(tmp_path) -> Path:
    return tmp_path / "audit.jsonl"


@pytest.fixture
def populated_log(log_path) -> AuditLog:
    """An audit log with 5 entries."""
    log = AuditLog(path=log_path)
    for i in range(5):
        log.log_decision(
            mandate_jti=f"jti-{i}",
            payment=PaymentRequest(
                amount_paise=10000 * (i + 1),
                payee_vpa="ondc-grocer@upi",
                category="groceries",
                nonce=f"audit-nonce-{i}",
            ),
            decision=Decision.approve(f"Payment {i} approved"),
        )
    return log


class TestAuditLogIntegrity:
    def test_valid_log_passes_verification(self, populated_log, log_path):
        is_valid, msg = AuditLog.verify(log_path)
        assert is_valid is True
        assert "5 entries verified" in msg

    def test_tampered_amount_detected(self, populated_log, log_path):
        """Modify an amount in the middle of the log — should be detected."""
        lines = log_path.read_text().strip().splitlines()
        entry = json.loads(lines[2])
        entry["payment"]["amount_paise"] = 999999  # tamper!
        lines[2] = json.dumps(entry)
        log_path.write_text("\n".join(lines) + "\n")

        is_valid, msg = AuditLog.verify(log_path)
        assert is_valid is False
        assert "Hash mismatch" in msg or "Chain broken" in msg

    def test_deleted_entry_detected(self, populated_log, log_path):
        """Delete an entry from the middle — should break the chain."""
        lines = log_path.read_text().strip().splitlines()
        del lines[2]  # Remove entry at index 2
        log_path.write_text("\n".join(lines) + "\n")

        is_valid, msg = AuditLog.verify(log_path)
        assert is_valid is False

    def test_reordered_entries_detected(self, populated_log, log_path):
        """Swap two entries — should break the chain."""
        lines = log_path.read_text().strip().splitlines()
        lines[1], lines[2] = lines[2], lines[1]
        log_path.write_text("\n".join(lines) + "\n")

        is_valid, msg = AuditLog.verify(log_path)
        assert is_valid is False

    def test_empty_log_valid(self, tmp_path):
        empty_path = tmp_path / "empty.jsonl"
        empty_path.write_text("")
        is_valid, msg = AuditLog.verify(empty_path)
        assert is_valid is True

    def test_hash_chain_continuity(self, populated_log):
        """Each entry's prev_hash should match the previous entry's entry_hash."""
        entries = populated_log.entries
        for i in range(1, len(entries)):
            assert entries[i].prev_hash == entries[i - 1].entry_hash


class TestAuditLogAppend:
    def test_entries_have_sequential_seq(self, populated_log):
        for i, entry in enumerate(populated_log.entries):
            assert entry.seq == i

    def test_denied_decisions_logged(self, log_path):
        log = AuditLog(path=log_path)
        log.log_decision(
            mandate_jti="jti-denied",
            payment=PaymentRequest(
                amount_paise=500000,
                payee_vpa="attacker_wallet@upi",
                category="groceries",
            ),
            decision=Decision.deny(
                ReasonCode.PAYEE_NOT_ALLOWED, "Payee not allowed"
            ),
        )
        assert len(log.entries) == 1
        assert log.entries[0].decision.allowed is False

    def test_hmac_integrity_seal_and_tamper_detection(self, populated_log, log_path):
        secret = b"kavach-audit-hmac-secret-v1"
        seal = populated_log.seal_chain(hmac_key=secret)
        assert len(seal) == 64
        assert populated_log.verify_seal(seal, hmac_key=secret) is True
        assert populated_log.verify_seal(seal, hmac_key=b"wrong-key") is False

        # Tampering the log breaks both chain verification and seal
        lines = log_path.read_text(encoding="utf-8").splitlines()
        entry = json.loads(lines[0])
        entry["payment"]["amount_paise"] = 1
        lines[0] = json.dumps(entry)
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        reloaded = AuditLog(path=log_path, hmac_key=secret)
        assert reloaded.verify_seal(seal) is False

    def test_cli_export_audit_csv_and_tamper_refusal(self, populated_log, log_path, tmp_path):
        from typer.testing import CliRunner
        from kavach.cli import app

        runner = CliRunner()
        out_csv = tmp_path / "compliance.csv"
        res = runner.invoke(app, ["export-audit", str(log_path), "--format", "csv", "-o", str(out_csv)])
        assert res.exit_code == 0
        csv_text = out_csv.read_text(encoding="utf-8")
        assert "seq,timestamp,mandate_jti" in csv_text
        assert "ondc-grocer@upi" in csv_text

        # Tamper log and confirm export refuses by default
        lines = log_path.read_text(encoding="utf-8").splitlines()
        row = json.loads(lines[0])
        row["payment"]["amount_paise"] = 123456
        lines[0] = json.dumps(row)
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        res_bad = runner.invoke(app, ["export-audit", str(log_path)])
        assert res_bad.exit_code == 1
