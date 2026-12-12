"""Deterministic property & boundary fuzz tests for integer-paise currency parsing."""

from __future__ import annotations

import random
from decimal import Decimal

import pytest

from kavach.models import CurrencyConversion
from kavach.policy import check_amount


class TestCurrencyFuzzInvariants:
    """Verify exact decimal-to-paise roundtrips and adversarial rejection across 250+ cases."""

    def test_seeded_decimal_roundtrip_fuzz(self):
        rng = random.Random(20261211)
        for _ in range(250):
            rupees = rng.randint(0, 999_999)
            paise_rem = rng.randint(0, 99)
            total_paise = rupees * 100 + paise_rem
            if total_paise == 0 or total_paise > CurrencyConversion.MAX_PAISE:
                continue

            raw_str = f"{rupees}.{paise_rem:02d}"
            assert CurrencyConversion.rupees_to_paise(raw_str) == total_paise
            formatted = CurrencyConversion.paise_to_inr(total_paise)
            assert CurrencyConversion.rupees_to_paise(formatted) == total_paise
            assert CurrencyConversion.rupees_to_paise(Decimal(raw_str)) == total_paise

    @pytest.mark.parametrize(
        "bad_input",
        [
            0,
            -1,
            -500,
            True,
            False,
            0.01,
            19.99,
            float("nan"),
            float("inf"),
            float("-inf"),
            "0",
            "-12.00",
            "12.345",
            "NaN",
            "Infinity",
            "abc",
            "",
            "10000000.01",
        ],
    )
    def test_adversarial_currency_inputs_rejected(self, bad_input):
        with pytest.raises(ValueError):
            CurrencyConversion.rupees_to_paise(bad_input)  # type: ignore[arg-type]

    def test_check_amount_matches_max_bounds(self):
        assert check_amount(1) is None
        assert check_amount(CurrencyConversion.MAX_PAISE) is None
        assert check_amount(CurrencyConversion.MAX_PAISE + 1) is not None
        assert check_amount(True) is not None
        assert check_amount(False) is not None
