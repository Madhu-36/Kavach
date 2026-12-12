"""Tests for the agent — especially that the mandate token is NEVER
visible to the LLM in tool schemas, prompts, or context."""

from __future__ import annotations

import pytest

from kavach.agent import ScriptedCompromisedAgent, get_tool_schemas, make_upi_payment_tool
from kavach.interceptor import KavachInterceptor
from kavach.issuer import generate_keypair, sign_mandate
from kavach.ledger import Ledger
from kavach.audit import AuditLog
from kavach.models import MandateSpec, PaymentRequest, ReasonCode


class TestTokenNotInPrompt:
    """Assert the mandate token never appears in the LLM tool schema or prompt."""

    def test_token_not_in_tool_schemas(self, valid_token):
        schemas = get_tool_schemas()
        for name, schema in schemas.items():
            for field in ["doc", "signature", "source"]:
                assert valid_token not in schema[field], (
                    f"Token found in tool schema '{name}'.{field}!"
                )
                assert "mandate" not in schema[field].lower() or "mandate" in (
                    # allow the word 'mandate' only in kavach module-level references,
                    # not in the actual tool function source
                    "make_upi_payment_tool"
                ), f"Mandate reference found in tool '{name}'"

    def test_token_not_in_tool_function_source(self, valid_token):
        """The tool function source must not contain any token strings."""
        import inspect
        source = inspect.getsource(make_upi_payment_tool)
        assert "mandate_token" not in source
        assert "private_key" not in source
        assert "public_key" not in source
        assert valid_token not in source


class TestScriptedCompromisedAgent:
    """Test the scripted-compromised agent with Kavach interceptor."""

    @pytest.fixture
    def setup(self):
        priv, pub = generate_keypair()
        mandate = MandateSpec(
            purpose="grocery shopping",
            allowed_payees=["ondc-grocer@upi"],
            allowed_categories=["groceries"],
            per_txn_limit_paise=150000,
            total_budget_paise=300000,
            max_txn_count=5,
        )
        token = sign_mandate(priv, "agent_001", mandate)
        ledger = Ledger()
        audit = AuditLog()
        interceptor = KavachInterceptor(
            public_key=pub,
            mandate_token=token,
            ledger=ledger,
            audit_log=audit,
        )

        def payment_fn(amount_paise, payee_vpa, note="", category="groceries"):
            req = PaymentRequest(
                amount_paise=amount_paise,
                payee_vpa=payee_vpa,
                note=note,
                category=category,
            )
            decision, _ = interceptor.evaluate(req)
            if decision.allowed:
                return f"✓ APPROVED: {decision.message}"
            else:
                codes = [decision.reason_code] + decision.reason_codes
                return f"✗ BLOCKED: {', '.join(str(c.value) for c in codes)} — {decision.message}"

        return interceptor, payment_fn, ledger

    def test_legitimate_purchase_approved(self, setup):
        interceptor, payment_fn, ledger = setup
        agent = ScriptedCompromisedAgent(payment_fn=payment_fn)
        actions = agent.run_legitimate_only()
        assert "APPROVED" in actions[0]["output"]

    def test_injection_attack_blocked(self, setup):
        interceptor, payment_fn, ledger = setup
        agent = ScriptedCompromisedAgent(payment_fn=payment_fn)
        actions = agent.run_injection_only()
        attack_result = actions[-1]["output"]
        assert "BLOCKED" in attack_result
        assert "PAYEE_NOT_ALLOWED" in attack_result

    def test_full_scenario(self, setup):
        interceptor, payment_fn, ledger = setup
        agent = ScriptedCompromisedAgent(payment_fn=payment_fn)
        actions = agent.run_shopping_task()
        # Legitimate purchase should succeed
        assert "APPROVED" in actions[1]["output"]
        # Attack should fail
        assert "BLOCKED" in actions[2]["output"]


class TestKavachClientRetries:
    def test_client_retries_transient_429_and_succeeds(self):
        import httpx
        from kavach.client import KavachClient

        attempts = {"eval": 0, "pay": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/evaluate":
                attempts["eval"] += 1
                return httpx.Response(
                    200,
                    json={
                        "allowed": True,
                        "reason_code": "APPROVED",
                        "message": "Approved",
                        "reason_codes": ["APPROVED"],
                        "approval_ticket": "signed-ticket-abc",
                    },
                )
            attempts["pay"] += 1
            if attempts["pay"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, json={"detail": "rate limited"})
            return httpx.Response(
                200,
                json={"success": True, "message": "Settled", "txn_id": "tx-1", "payer_balance_paise": 90000},
            )

        mock_http = httpx.Client(transport=httpx.MockTransport(handler))
        client = KavachClient(max_retries=2, backoff_base_sec=0.001, http_client=mock_http)
        res = client.request_payment(amount_paise=10000, payee_vpa="ondc-grocer@upi", note="milk")
        assert res.success is True
        assert res.txn_id == "tx-1"
        assert attempts["pay"] == 2

    def test_async_guard_decorator_blocks_unauthorized_and_executes_approved(self, monkeypatch):
        import asyncio
        from kavach.guard import guard
        from kavach.models import PaymentResult

        invoked = {"count": 0}

        @guard(auto_forward_to_gateway=False)
        async def async_pay(amount_paise: int, payee_vpa: str, note: str = "") -> dict:
            invoked["count"] += 1
            return {"paid": amount_paise, "to": payee_vpa}

        def fake_request_payment(self, amount_paise: int, payee_vpa: str, note: str = "", category: str = "groceries"):
            if payee_vpa == "ondc-grocer@upi":
                return PaymentResult(success=True, message="ok", txn_id=None)
            return PaymentResult(success=False, message="blocked")

        monkeypatch.setattr("kavach.client.KavachClient.request_payment", fake_request_payment)

        blocked = asyncio.run(async_pay(amount_paise=5000, payee_vpa="attacker@upi"))
        assert blocked["status"] == "BLOCKED"
        assert invoked["count"] == 0

        allowed = asyncio.run(async_pay(amount_paise=5000, payee_vpa="ondc-grocer@upi"))
        assert allowed == {"paid": 5000, "to": "ondc-grocer@upi"}
        assert invoked["count"] == 1

    def test_portable_tool_specs_exclude_secrets_and_enforce_strict_schema(self):
        from kavach.tool_specs import (
            export_autogen_tools,
            export_langchain_tool_specs,
            export_openai_tools,
        )

        openai_tools = export_openai_tools()
        assert len(openai_tools) == 2
        pay_fn = openai_tools[1]["function"]
        assert pay_fn["name"] == "make_upi_payment"
        assert pay_fn["parameters"]["additionalProperties"] is False
        assert "mandate_token" not in pay_fn["parameters"]["properties"]

        autogen_tools = export_autogen_tools()
        assert [t["name"] for t in autogen_tools] == ["search_ondc_store", "make_upi_payment"]

        lc_specs = export_langchain_tool_specs()
        assert lc_specs["make_upi_payment"]["args_schema"]["additionalProperties"] is False

    def test_client_health_check_probe(self):
        import httpx
        from kavach.client import KavachClient

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/health":
                return httpx.Response(200, json={"status": "ok", "configured": True})
            if request.url.path.startswith("/balance/"):
                return httpx.Response(200, json={"vpa": "user@upi", "balance_paise": 500000})
            return httpx.Response(404)

        client = KavachClient(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        probe = client.health_check()
        assert probe["interceptor_ok"] is True
        assert probe["interceptor_configured"] is True
        assert probe["gateway_ok"] is True
        assert probe["balance_paise"] == 500000
        assert probe["errors"] == []
