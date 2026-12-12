"""Kavach Thin Client — used by the Agent runtime.

This client runs in the untrusted agent process.
It communicates with the isolated Kavach Interceptor Service over HTTP.
It holds ZERO private keys, ZERO public keys, and ZERO mandate tokens.
"""

from __future__ import annotations

import random
import time
import uuid
from typing import Any, Optional

import httpx

from kavach.models import Decision, PaymentRequest, PaymentResult


_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class KavachClient:
    """Thin RPC client to the isolated interceptor service."""

    def __init__(
        self,
        interceptor_url: str = "http://127.0.0.1:8100",
        gateway_url: str = "http://127.0.0.1:8000",
        payer_vpa: str = "user@upi",
        max_retries: int = 2,
        backoff_base_sec: float = 0.05,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.interceptor_url = interceptor_url.rstrip("/")
        self.gateway_url = gateway_url.rstrip("/")
        self.payer_vpa = payer_vpa
        self.max_retries = max(0, max_retries)
        self.backoff_base_sec = max(0.0, backoff_base_sec)
        self._http = http_client or httpx.Client(timeout=10.0)

    def _compute_backoff(self, attempt: int, retry_after_header: Optional[str] = None) -> float:
        """Compute bounded jittered backoff delay, honoring integer Retry-After when present."""
        if retry_after_header:
            try:
                return min(max(float(retry_after_header), 0.0), 5.0)
            except ValueError:
                pass
        base = self.backoff_base_sec * (2 ** attempt)
        jitter = random.uniform(0.0, max(base * 0.5, 0.001))
        return min(base + jitter, 5.0)

    def _post_with_retry(
        self,
        url: str,
        json_payload: dict[str, Any],
        headers: Optional[dict[str, str]] = None,
    ) -> httpx.Response:
        """POST JSON payload with exponential backoff and Retry-After support."""
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._http.post(url, json=json_payload, headers=headers)
                if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    delay = self._compute_backoff(attempt, resp.headers.get("Retry-After"))
                    time.sleep(delay)
                    continue
                resp.raise_for_status()
                return resp
            except httpx.TransportError as exc:
                last_exc = exc
                if attempt >= self.max_retries:
                    raise
                time.sleep(self._compute_backoff(attempt))
            except httpx.HTTPStatusError:
                raise
        assert last_exc is not None
        raise last_exc

    def health_check(self) -> dict[str, Any]:
        """Probe Interceptor and UPI Gateway readiness and round-trip latency."""
        status: dict[str, Any] = {
            "interceptor_ok": False,
            "gateway_ok": False,
            "interceptor_configured": False,
            "balance_paise": None,
            "errors": [],
        }
        try:
            r_int = self._http.get(f"{self.interceptor_url}/health")
            r_int.raise_for_status()
            payload = r_int.json()
            status["interceptor_ok"] = payload.get("status") == "ok"
            status["interceptor_configured"] = bool(payload.get("configured", False))
        except Exception as exc:
            status["errors"].append(f"interceptor: {exc}")

        try:
            r_gw = self._http.get(f"{self.gateway_url}/balance/{self.payer_vpa}")
            r_gw.raise_for_status()
            status["gateway_ok"] = True
            status["balance_paise"] = r_gw.json().get("balance_paise")
        except Exception as exc:
            status["errors"].append(f"gateway: {exc}")

        return status

    def request_payment(
        self,
        amount_paise: int,
        payee_vpa: str,
        note: str = "",
        category: str = "groceries",
    ) -> PaymentResult:
        """Evaluate payment with interceptor and forward approved ticket to gateway."""
        nonce = str(uuid.uuid4())
        pay_req = PaymentRequest(
            amount_paise=amount_paise,
            payee_vpa=payee_vpa,
            note=note,
            category=category,
            nonce=nonce,
            idempotency_key=nonce,
        )

        # 1. Ask isolated interceptor for evaluation
        try:
            resp = self._post_with_retry(
                f"{self.interceptor_url}/evaluate",
                json_payload=pay_req.model_dump(),
            )
            decision = Decision(**resp.json())
        except Exception as exc:
            return PaymentResult(
                success=False,
                message=f"Interceptor communication error: {exc}",
            )

        # If blocked by policy
        if not decision.allowed:
            codes_str = " + ".join(str(c.value) for c in decision.reason_codes)
            return PaymentResult(
                success=False,
                message=f"SECURITY BLOCK: [{codes_str}] — {decision.message}",
            )

        # 2. Payment is approved — forward ticket to gateway
        ticket = decision.approval_ticket
        if not ticket:
            return PaymentResult(
                success=False,
                message="Internal error: Approved decision missing cryptographic ticket",
            )

        try:
            gw_resp = self._post_with_retry(
                f"{self.gateway_url}/pay",
                json_payload={
                    "payer_vpa": self.payer_vpa,
                    "payee_vpa": payee_vpa,
                    "amount_paise": amount_paise,
                    "note": note,
                    "txn_id": nonce,
                },
                headers={"x-kavach-approval-ticket": ticket},
            )
            data = gw_resp.json()
            return PaymentResult(
                success=data.get("success", False),
                message=data.get("message", ""),
                txn_id=data.get("txn_id"),
                balance_paise=data.get("payer_balance_paise"),
            )
        except Exception as exc:
            return PaymentResult(
                success=False,
                message=f"Gateway settlement failed: {exc}",
            )
