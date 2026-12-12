"""Mock UPI Gateway — FastAPI app simulating a UPI payment switch.

Hardened for Phase 3 (Strict Zero Shared-Secret Policy):
- Fails closed if interceptor public key is missing.
- Verifies Ed25519 per-transaction signed approval tickets.
- Enforces single-use ticket replay protection.
- Validates exact amount and payee matching between request and ticket.
"""

from __future__ import annotations

import time
from typing import Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from kavach.issuer import verify_approval_ticket


class PayRequest(BaseModel):
    payer_vpa: str
    payee_vpa: str
    amount_paise: int
    note: str = ""
    txn_id: str = ""


class PayResponse(BaseModel):
    success: bool
    message: str
    txn_id: str
    payer_balance_paise: int
    payee_balance_paise: int


class BalanceResponse(BaseModel):
    vpa: str
    balance_paise: int


class MockUPIGateway:
    """In-memory UPI gateway with balance tracking and ticket verification."""

    def __init__(
        self,
        interceptor_public_key: Optional[Ed25519PublicKey] = None,
        simulated_latency_ms: float = 0.0,
        rate_limit_max_requests: Optional[int] = None,
        rate_limit_window_sec: float = 10.0,
        retry_after_sec: int = 1,
    ) -> None:
        self._balances: dict[str, int] = {}
        self._interceptor_public_key = interceptor_public_key
        self._used_tickets: set[str] = set()
        self.simulated_latency_ms = simulated_latency_ms
        self.rate_limit_max_requests = rate_limit_max_requests
        self.rate_limit_window_sec = rate_limit_window_sec
        self.retry_after_sec = retry_after_sec
        self._request_timestamps: list[float] = []

    def set_network_profile(
        self,
        latency_ms: float = 0.0,
        rate_limit_max_requests: Optional[int] = None,
        retry_after_sec: int = 1,
    ) -> None:
        """Configure simulated NPCI switch latency and HTTP 429 throttling."""
        self.simulated_latency_ms = latency_ms
        self.rate_limit_max_requests = rate_limit_max_requests
        self.retry_after_sec = retry_after_sec

    def check_rate_limit(self, now: Optional[float] = None) -> bool:
        """Return True if request is permitted under the configured switch rate limit."""
        if self.rate_limit_max_requests is None or self.rate_limit_max_requests <= 0:
            return True
        ts = now if now is not None else time.time()
        cutoff = ts - self.rate_limit_window_sec
        self._request_timestamps = [t for t in self._request_timestamps if t >= cutoff]
        if len(self._request_timestamps) >= self.rate_limit_max_requests:
            return False
        self._request_timestamps.append(ts)
        return True

    def set_interceptor_public_key(self, public_key: Ed25519PublicKey) -> None:
        self._interceptor_public_key = public_key

    def set_balance(self, vpa: str, amount_paise: int) -> None:
        self._balances[vpa] = amount_paise

    def get_balance(self, vpa: str) -> int:
        return self._balances.get(vpa, 0)

    def verify_ticket(
        self, ticket_token: str, req_payee_vpa: str, req_amount_paise: int
    ) -> tuple[bool, str]:
        """Verify the cryptographic ticket signed by the interceptor."""
        # FAIL CLOSED: If no key configured, reject all payments unconditionally
        if not self._interceptor_public_key:
            return False, "Gateway misconfigured: interceptor public key missing (fail-closed)"

        if not ticket_token or not ticket_token.strip():
            return False, "Missing approval ticket"

        is_valid, msg, payload = verify_approval_ticket(ticket_token, self._interceptor_public_key)
        if not is_valid or not payload:
            return False, f"Ticket signature/expiry error: {msg}"

        # Replay protection on ticket jti
        if payload.jti in self._used_tickets:
            return False, "Approval ticket has already been used (replay detected)"

        # Check parameter binding
        if payload.payee_vpa != req_payee_vpa:
            return (
                False,
                f"Ticket payee '{payload.payee_vpa}' does not match request payee '{req_payee_vpa}'",
            )

        if payload.amount_paise != req_amount_paise:
            return (
                False,
                f"Ticket amount {payload.amount_paise} does not match request amount {req_amount_paise}",
            )

        self._used_tickets.add(payload.jti)
        return True, "Ticket verified"

    def is_ticket_settled(self, ticket_id: str) -> bool:
        """Check if an approval ticket or transaction nonce was settled."""
        return ticket_id in self._used_tickets

    def verify_reconciliation_auth(self, ticket_id: str, auth_token: str) -> bool:
        """Verify reconciliation authorization from an authorized interceptor key."""
        if not self._interceptor_public_key:
            return True  # Open if no key pinned
        if not auth_token:
            return False
        try:
            import base64
            sig = base64.b64decode(auth_token)
            msg = f"status:{ticket_id}".encode("utf-8")
            self._interceptor_public_key.verify(sig, msg)
            return True
        except Exception:
            return False

    def process_payment(
        self,
        payer_vpa: str,
        payee_vpa: str,
        amount_paise: int,
        note: str = "",
        txn_id: str = "",
    ) -> PayResponse:
        if amount_paise <= 0:
            return PayResponse(
                success=False,
                message="Invalid amount",
                txn_id=txn_id,
                payer_balance_paise=self.get_balance(payer_vpa),
                payee_balance_paise=self.get_balance(payee_vpa),
            )

        payer_bal = self._balances.get(payer_vpa, 0)
        if payer_bal < amount_paise:
            return PayResponse(
                success=False,
                message="Insufficient balance",
                txn_id=txn_id,
                payer_balance_paise=payer_bal,
                payee_balance_paise=self.get_balance(payee_vpa),
            )

        self._balances[payer_vpa] = payer_bal - amount_paise
        self._balances[payee_vpa] = self._balances.get(payee_vpa, 0) + amount_paise

        return PayResponse(
            success=True,
            message=f"₹{amount_paise / 100:.2f} sent to {payee_vpa}",
            txn_id=txn_id,
            payer_balance_paise=self._balances[payer_vpa],
            payee_balance_paise=self._balances[payee_vpa],
        )

    def reset(self) -> None:
        self._balances.clear()
        self._used_tickets.clear()
        self._request_timestamps.clear()


# Default singleton gateway instance
gateway = MockUPIGateway()


def create_app(
    gw: Optional[MockUPIGateway] = None,
    gateway: Optional[MockUPIGateway] = None,
) -> FastAPI:
    """Create a FastAPI app wrapping a gateway instance."""
    _gw = gw or gateway or MockUPIGateway()

    app = FastAPI(title="Mock UPI Gateway", version="0.3.0")

    @app.post("/pay", response_model=PayResponse)
    def pay(
        req: PayRequest,
        x_kavach_approval_ticket: str = Header(default=""),
        x_kavach_approval: str = Header(default=""),
    ) -> PayResponse:
        if _gw.simulated_latency_ms > 0:
            time.sleep(_gw.simulated_latency_ms / 1000.0)
        if not _gw.check_rate_limit():
            raise HTTPException(
                status_code=429,
                detail="NPCI UPI switch rate limit exceeded",
                headers={"Retry-After": str(_gw.retry_after_sec)},
            )
        ticket = x_kavach_approval_ticket or x_kavach_approval
        if not ticket:
            raise HTTPException(status_code=403, detail="Missing approval ticket header")

        valid, reason = _gw.verify_ticket(ticket, req.payee_vpa, req.amount_paise)
        if not valid:
            raise HTTPException(status_code=403, detail=f"Approval rejected: {reason}")

        return _gw.process_payment(
            payer_vpa=req.payer_vpa,
            payee_vpa=req.payee_vpa,
            amount_paise=req.amount_paise,
            note=req.note,
            txn_id=req.txn_id,
        )

    @app.get("/balance/{vpa}", response_model=BalanceResponse)
    def balance(vpa: str) -> BalanceResponse:
        return BalanceResponse(vpa=vpa, balance_paise=_gw.get_balance(vpa))

    @app.get("/ticket/{ticket_id}/status")
    def ticket_status(
        ticket_id: str,
        x_kavach_interceptor_auth: str = Header(default=""),
    ):
        if not _gw.verify_reconciliation_auth(ticket_id, x_kavach_interceptor_auth):
            raise HTTPException(status_code=403, detail="Unauthorized reconciliation status request")
        return {"ticket_id": ticket_id, "settled": _gw.is_ticket_settled(ticket_id)}

    return app


# Default module-level FastAPI app for uvicorn
app = create_app(gateway=gateway)
