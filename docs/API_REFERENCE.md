# Kavach Developer API Reference

## 1. Core Models & Currency (`kavach.models`)

- **`MandateSpec`**: Pydantic model (`extra="forbid"`) specifying `purpose`, `allowed_payees`, `allowed_categories`, `per_txn_limit_paise`, `total_budget_paise`, and `max_txn_count`.
- **`MakePaymentInput`**: Strict agent tool input model validating positive integer `amount_paise` (rejecting `bool`, `float`, NaN, Inf) and NPCI VPA format via `validate_upi_vpa`.
- **`is_valid_upi_vpa(vpa: str) -> bool` / `validate_upi_vpa(vpa: str) -> str`**: Enforces `MAX_UPI_VPA_LENGTH = 255`, whitespace/consecutive-dot rejection, and `^[a-zA-Z0-9][a-zA-Z0-9.\-_]{1,254}@[a-zA-Z]{2,64}$`.
- **`CurrencyConversion.rupees_to_paise(amount: int | str | Decimal) -> int`**: Exact `Decimal` conversion to integer paise rejecting floats and booleans.
- **`CurrencyConversion.paise_to_inr(paise: int) -> str`**: Formats integer paise as `₹X,XXX.YY`.

## 2. Interceptor & Policy Engine (`kavach.interceptor`, `kavach.policy`)

- **`KavachInterceptor(public_key, mandate_token, ledger=None, audit_log=None, revoked_jtis=None, interceptor_private_key=None, root_mandate_token=None, root_user_public_key=None, velocity_limit_paise=None, velocity_window_seconds=60.0)`**
  - `.evaluate(request: PaymentRequest, auto_commit: bool = True) -> tuple[Decision, Optional[MandateClaims]]`: Evaluates signature/algorithm (`EdDSA`), validity window, revocation, strict VPA match, category match, amount bounds, per-transaction cap, sliding-window velocity cap, cumulative ledger budget, transaction count, and nonce replay.
- **`check_velocity_limit(amount_paise, recent_txns, velocity_limit_paise, window_seconds=60.0, now=None)`**: Enforces rolling time-window spend limits and returns `ReasonCode.VELOCITY_LIMIT_EXCEEDED` on breach.

## 3. Agent Client, Guard & Tool Schemas (`kavach.client`, `kavach.guard`, `kavach.tool_specs`)

- **`KavachClient(interceptor_url, gateway_url, payer_vpa="user@upi", max_retries=2, backoff_base_sec=0.05, http_client=None)`**
  - `.health_check() -> dict[str, Any]`: Probes Interceptor `/health` and Gateway `/balance/{payer_vpa}`.
  - `.request_payment(amount_paise, payee_vpa, note="", category="groceries") -> PaymentResult`: Sends idempotent RPCs with jittered exponential backoff and `Retry-After` handling on transient `429`/`5xx`/transport failures.
- **`@guard(...)`**: Decorator supporting both synchronous functions and `async def` coroutines, extracting payment fields safely and blocking underlying execution if Interceptor denies.
- **`export_openai_tools()` / `export_autogen_tools()` / `export_langchain_tool_specs()`**: Export strict schemas with `additionalProperties: False` and zero credential leakage.

## 4. Audit, Ledger, Consent & Delegation

- **`AuditLog.seal_chain(hmac_key)` / `verify_seal(signature, hmac_key)`**: HMAC-SHA256 non-repudiation seals over chain tip hashes.
- **`Ledger.create_checkpoint(path)` / `restore_checkpoint(path)`**: Crash-safe atomic `os.replace` snapshots protected by SHA-256 checksums.
- **`build_escalation_qr_payload(challenge)` / `parse_escalation_qr_payload(uri)`**: NPCI `upi://pay` QR URI roundtripping for out-of-band step-up consent.
- **`verify_multi_hop_chain(tokens, public_keys, max_depth=3)`**: Verifies signatures, `parent_jti` links, depth bounds, and monotonic scope narrowing across delegation hops.

## 5. Voice Listener (`kavach.voice_listener`) & CLI (`kavach.cli`)

- **`VoiceListener`**: Implements transient despiking, 85–7500 Hz Butterworth bandpass filtering, STFT spectral subtraction, `-22 dB` downward noise gate, acoustic `estimate_snr_db`, peak-limited `normalize_speech_level`, `benchmark_latency`, and hotword/wake-word filtering.
- **CLI Commands**:
  - `kavach keygen`, `kavach issue`, `kavach revoke`, `kavach verify-log`
  - `kavach export-audit <log_file> --format [csv|json] --output <file>`
  - `kavach voice --engine [auto|whisper|google] --model base.en`
  - `kavach voice-check --duration 3.0`
  - `kavach benchmark-voice --duration 1.0`
