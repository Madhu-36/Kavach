# Kavach System Architecture & Cryptographic Threat Flow

Kavach isolates untrusted AI agent reasoning from financial credentials, spending policy enforcement, and settlement infrastructure across three physically separated security tiers.

## 1. End-to-End Request Sequence

```mermaid
sequenceDiagram
    autonumber
    participant User as User Device (Local Trust)
    participant Mic as VoiceListener (DSP + Whisper)
    participant Agent as Untrusted Agent (:8200)
    participant Interceptor as Kavach Interceptor (:8100)
    participant Ledger as SQLite / Checkpoint Ledger
    participant Gateway as Mock UPI Gateway (:8000)

    User->>Interceptor: Provision Ed25519 public key + signed Mandate JWT
    Mic->>Mic: Despike -> Butterworth 85-7500Hz -> STFT Denoise -> Gate -> AGC
    Mic-->>Agent: Structured SpokenPaymentIntent (no private keys)
    Agent->>Interceptor: POST /evaluate (amount_paise, payee_vpa, nonce, idempotency_key)
    Interceptor->>Interceptor: Pin alg=EdDSA, check time/revocation/VPA/amount/velocity
    Interceptor->>Ledger: BEGIN IMMEDIATE reserve (jti, amount_paise, idempotency_key)
    alt Policy Violated or Budget Exhausted
        Interceptor-->>Agent: Decision(allowed=False, reason_codes=[...])
        Note over Agent,Gateway: Short-circuited before settlement; gateway never called
    else Policy Approved
        Interceptor-->>Agent: Decision(allowed=True, approval_ticket=EdDSA JWT)
        Agent->>Gateway: POST /pay + header x-kavach-approval-ticket
        Gateway->>Gateway: Verify EdDSA ticket, amount/payee binding, single-use jti
        Gateway-->>Agent: PayResponse(success=True, txn_id)
    end
```

## 2. Voice Acoustic DSP Pipeline

```mermaid
flowchart LR
    Raw["16kHz PCM Capture + 500ms Pre-Speech Ring"] --> Despike["Transient Despiker (4.5 sigma median)"]
    Despike --> BP["4th-Order Butterworth Bandpass (85Hz - 7500Hz)"]
    BP --> STFT["STFT Spectral Subtraction (alpha 1.1..2.2 + floor)"]
    STFT --> Gate["Downward Noise Gate (-22 dB inter-word pause)"]
    Gate --> PreEmp["Formant Pre-Emphasis (alpha=0.95) & Peak-Limited AGC"]
    PreEmp --> ASR["Local Whisper ASR / Google Web Speech Fallback"]
    ASR --> Intent["Hotword Check + NPCI VPA & Rupee/Hinglish Parser"]
```

## 3. Hierarchical Delegation & Dual-Drawdown

- **Monotonic Attenuation**: Child sub-mandates (`SubMandateSpec`) signed by parent agents cannot widen `allowed_payees`, `allowed_categories`, `per_txn_limit_paise`, `total_budget_paise`, `max_txn_count`, or `exp`.
- **Bounded Chain Depth**: `verify_multi_hop_chain` enforces explicit hop limits (`MAX_DELEGATION_DEPTH = 3`) and verifies every signature and `parent_jti` link from root user authority to leaf worker.
- **Dual Ledger Drawdown**: Every delegated transaction reserves budget simultaneously against both the leaf child `jti` and the root parent `parent_jti`, rolling back child reservations atomically if the parent ceiling is reached.

## 4. Tamper-Evident Audit & Step-Up Consent

- **Hash-Chained JSONL + HMAC Seals**: `AuditLog` chains each entry via `SHA-256(prev_hash | canonical_payload)` and supports HMAC-SHA256 tip seals (`seal_chain` / `verify_seal`).
- **Out-of-Band Escalation**: `consent.py` generates NPCI `upi://pay?...` URIs (`build_escalation_qr_payload`) and validates short-lived Ed25519 step-up tickets (`verify_escalation_ticket`) bound to exact payee and integer-paise amount.
