"""Tests for atomic ledger checkpoint snapshots and recovery verification."""

from __future__ import annotations

import json

import pytest

from kavach.ledger import Ledger


class TestLedgerCheckpoints:
    def test_checkpoint_create_and_restore(self, tmp_path):
        db_file = tmp_path / "ledger.json"
        snap_file = tmp_path / "checkpoints" / "snap.json"

        ledger = Ledger(persist_path=db_file)
        ledger.record_txn("jti-a", 45000)
        ledger.record_txn("jti-b", 12000)

        env = ledger.create_checkpoint(snap_file)
        assert snap_file.exists()
        assert len(env["sha256"]) == 64

        ledger.reset()
        assert ledger.get_spent("jti-a") == 0

        ledger.restore_checkpoint(snap_file)
        assert ledger.get_spent("jti-a") == 45000
        assert ledger.get_count("jti-a") == 1
        assert ledger.get_spent("jti-b") == 12000

    def test_tampered_checkpoint_fails_closed(self, tmp_path):
        snap_file = tmp_path / "snap.json"
        ledger = Ledger()
        ledger.record_txn("jti-x", 25000)
        ledger.create_checkpoint(snap_file)

        payload = json.loads(snap_file.read_text(encoding="utf-8"))
        payload["data"]["jti-x"]["spent_paise"] = 0
        snap_file.write_text(json.dumps(payload), encoding="utf-8")

        with pytest.raises(ValueError, match="checksum mismatch"):
            ledger.restore_checkpoint(snap_file)
