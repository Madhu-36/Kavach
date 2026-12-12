"""Kavach Guard Decorator — protect any payment tool in 3 lines of code.

Usage:
```python
from kavach.guard import guard

@guard(interceptor_url="http://127.0.0.1:8100", category="groceries")
def execute_payment(amount_paise: int, payee_vpa: str, note: str = ""):
    # This code executes ONLY if Kavach interceptor cryptographically approves!
    return upi_gateway.transfer(amount_paise, payee_vpa)
```
"""

from __future__ import annotations

import functools
import inspect
from typing import Any, Callable, Optional

from kavach.client import KavachClient
from kavach.models import Decision, PaymentRequest, PaymentResult, ReasonCode


def _extract_payment_args(
    fn: Callable,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    default_category: str,
) -> tuple[int, str, str, str]:
    """Bind call arguments and extract (amount_paise, payee_vpa, note, category)."""
    sig = inspect.signature(fn)
    bound = sig.bind_partial(*args, **kwargs)
    bound.apply_defaults()
    call_args = bound.arguments

    amount_paise: Optional[int] = None
    if "amount_paise" in call_args:
        amount_paise = int(call_args["amount_paise"])
    elif "amount_inr" in call_args:
        amount_paise = int(round(float(call_args["amount_inr"]) * 100))
    elif "amount" in call_args:
        val = call_args["amount"]
        amount_paise = int(val) if isinstance(val, int) else int(round(float(val) * 100))

    payee_vpa = str(call_args.get("payee_vpa") or call_args.get("payee") or "")
    note = str(call_args.get("note") or "")
    txn_category = str(call_args.get("category") or default_category)

    if amount_paise is None or not payee_vpa:
        raise ValueError("Guarded payment function must provide amount and payee_vpa")

    return amount_paise, payee_vpa, note, txn_category


def _authorize_guarded_call(
    client: KavachClient,
    amount_paise: int,
    payee_vpa: str,
    note: str,
    txn_category: str,
    auto_forward_to_gateway: bool,
) -> tuple[bool, Optional[dict[str, Any]]]:
    """Evaluate payment via KavachClient; returns (should_invoke_fn, short_circuit_response)."""
    result: PaymentResult = client.request_payment(
        amount_paise=amount_paise,
        payee_vpa=payee_vpa,
        note=note,
        category=txn_category,
    )

    if not result.success:
        return False, {
            "status": "BLOCKED",
            "allowed": False,
            "message": result.message,
        }

    if auto_forward_to_gateway and result.txn_id:
        return False, {
            "status": "SUCCESS",
            "allowed": True,
            "txn_id": result.txn_id,
            "message": result.message,
        }

    return True, None


def guard(
    interceptor_url: str = "http://127.0.0.1:8100",
    gateway_url: str = "http://127.0.0.1:8000",
    payer_vpa: str = "user@upi",
    category: str = "groceries",
    auto_forward_to_gateway: bool = True,
) -> Callable:
    """Decorator protecting sync and async payment functions/tools with Kavach micro-mandates."""

    def decorator(fn: Callable) -> Callable:
        client = KavachClient(
            interceptor_url=interceptor_url,
            gateway_url=gateway_url,
            payer_vpa=payer_vpa,
        )

        if inspect.iscoroutinefunction(fn):
            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                amount_paise, payee_vpa, note, txn_category = _extract_payment_args(
                    fn, args, kwargs, category
                )
                invoke_fn, response = _authorize_guarded_call(
                    client, amount_paise, payee_vpa, note, txn_category, auto_forward_to_gateway
                )
                if not invoke_fn:
                    return response
                return await fn(*args, **kwargs)

            return async_wrapper

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            amount_paise, payee_vpa, note, txn_category = _extract_payment_args(
                fn, args, kwargs, category
            )
            invoke_fn, response = _authorize_guarded_call(
                client, amount_paise, payee_vpa, note, txn_category, auto_forward_to_gateway
            )
            if not invoke_fn:
                return response
            return fn(*args, **kwargs)

        return wrapper

    return decorator
