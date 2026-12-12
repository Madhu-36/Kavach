# Changelog

All notable changes to **Kavach** are documented in this file.

## [1.1.0] - 2026-12-12

### Added
- **Voice Interface & DSP Hardening (`kavach.voice_listener`, `kavach.cli`)**:
  - Added hotword/wake-word filtering (`hotwords`, `wake_word_required`) and custom domain vocabulary prompt biasing (`custom_vocabulary`).
  - Added `VoiceListener.benchmark_latency()` and CLI command `kavach benchmark-voice` for per-stage DSP latency and Real-Time Factor (RTF) profiling.
  - Added `estimate_snr_db()` acoustic SNR estimator and peak-limited `normalize_speech_level()` AGC.
- **Policy, Security & Models (`kavach.models`, `kavach.policy`, `kavach.interceptor`)**:
  - Added strict NPCI UPI VPA validation helpers (`is_valid_upi_vpa`, `validate_upi_vpa`) enforced on `MakePaymentInput` and `check_payee`.
  - Added rolling time-window spend velocity enforcement (`check_velocity_limit`, `ReasonCode.VELOCITY_LIMIT_EXCEEDED`).
  - Added `CurrencyConversion` utilities (`rupees_to_paise`, `paise_to_inr`) using exact `Decimal` arithmetic with float/boolean/sub-paisa rejection.
  - Added 250+ deterministic fuzz and boundary tests in `tests/test_currency_fuzz.py`.
- **Resilience, Audit, Consent, Delegation & Tooling**:
  - Added HMAC-SHA256 audit tip sealing/verification (`AuditLog.seal_chain`, `verify_seal`) and `kavach export-audit` CLI (`csv`/`json`) refusing unverified tampered logs.
  - Added atomic SHA-256 verified ledger snapshots (`Ledger.create_checkpoint`, `restore_checkpoint`) and tests in `tests/test_ledger.py`.
  - Added simulated NPCI network latency and `Retry-After` HTTP 429 throttling in `MockUPIGateway`, paired with jittered exponential backoff retries and `health_check()` probes in `KavachClient`.
  - Added asynchronous coroutine protection in `@guard`.
  - Added NPCI `upi://pay` QR payload builder/parser (`build_escalation_qr_payload`, `parse_escalation_qr_payload`) in `kavach.consent`.
  - Added `MAX_DELEGATION_DEPTH` bounds and multi-hop chain verifier (`verify_multi_hop_chain`) in `kavach.delegation`.
  - Added portable strict tool schema exporters (`kavach.tool_specs`) for OpenAI, AutoGen, and LangChain.
- **Documentation & CI**:
  - Added `docs/ARCHITECTURE.md` (Mermaid request sequence, DSP pipeline, and threat flow diagrams) and `docs/API_REFERENCE.md`.
  - Added `voice-and-hardening` regression job to `.github/workflows/ci.yml` and declared `numpy`, `scipy`, and `[voice]` extras in `pyproject.toml`.

### Complete Commit & Change Table (v1.1.0)

| # | Change Name | Commit Title | Key Files |
|---|-------------|--------------|-----------|
| 1 | **Custom Vocabulary & Hotword Gating** | `feat(voice): add custom vocabulary & hotword support to VoiceListener` | `src/kavach/voice_listener.py`, `tests/test_voice_listener.py` |
| 2 | **Core Voice DSP Packaging Dependencies** | `build(deps): declare numpy, scipy, and voice extras in pyproject.toml` | `pyproject.toml` |
| 3 | **Voice DSP Latency Benchmarking** | `feat(voice): add audio latency benchmarking and real-time streaming metrics` | `src/kavach/voice_listener.py`, `tests/test_voice_listener.py` |
| 4 | **Strict NPCI UPI VPA Validation** | `feat(security): implement strict UPI VPA validation and NPCI bounds` | `src/kavach/models.py`, `src/kavach/policy.py`, `tests/test_policy.py` |
| 5 | **Sliding-Window Velocity Limit Policy** | `feat(policy): add sliding-window velocity limit check` | `src/kavach/policy.py`, `src/kavach/interceptor.py`, `src/kavach/models.py`, `tests/test_policy.py` |
| 6 | **Audit Log HMAC-SHA256 Seals** | `feat(audit): add HMAC-SHA256 integrity seals to AuditLog` | `src/kavach/audit.py`, `tests/test_audit.py` |
| 7 | **CLI `benchmark-voice` Command** | `feat(cli): add kavach benchmark-voice command for DSP profiling` | `src/kavach/cli.py`, `tests/test_voice_listener.py` |
| 8 | **Mock Gateway Latency & `Retry-After` Throttling** | `feat(mock_upi): add simulated latency and Retry-After rate limiting` | `src/kavach/mock_upi.py`, `tests/test_mock_upi.py` |
| 9 | **Client Exponential Backoff & Jitter** | `refactor(client): add exponential backoff and Retry-After handling` | `src/kavach/client.py`, `tests/test_agent.py` |
| 10 | **Exact Decimal-to-Paise Currency Converter** | `feat(models): add integer-exact CurrencyConversion utilities` | `src/kavach/models.py`, `tests/test_policy.py` |
| 11 | **Seeded Currency Fuzz & Boundary Tests** | `test(currency): add seeded fuzz and boundary tests for paise parsing` | `tests/test_currency_fuzz.py` |
| 12 | **Async Coroutine Support in `@guard`** | `feat(guard): support async coroutine functions in @guard decorator` | `src/kavach/guard.py`, `tests/test_agent.py` |
| 13 | **Step-Up Escalation UPI QR Payloads** | `feat(consent): add UPI QR payload generation for step-up escalation` | `src/kavach/consent.py`, `tests/test_consent.py` |
| 14 | **Delegation Depth Cap & Multi-Hop Verifier** | `feat(delegation): add depth limits and multi-hop chain verification` | `src/kavach/delegation.py`, `tests/test_delegation.py` |
| 15 | **Atomic Ledger Checkpointing & Recovery** | `feat(ledger): add SHA-256 verified atomic checkpoint snapshots` | `src/kavach/ledger.py`, `tests/test_ledger.py` |
| 16 | **CLI `export-audit` Compliance Command** | `feat(cli): add kavach export-audit command for CSV and JSON reporting` | `src/kavach/cli.py`, `tests/test_audit.py` |
| 17 | **Portable Agent Tool Schema Exporter** | `feat(agent): add portable OpenAI, AutoGen, and LangChain tool specs` | `src/kavach/tool_specs.py`, `tests/test_agent.py` |
| 18 | **Acoustic SNR Estimator & Peak-Limited AGC** | `feat(voice): add acoustic SNR estimator and peak-limited AGC` | `src/kavach/voice_listener.py`, `tests/test_voice_listener.py` |
| 19 | **Client Pre-Flight Health Probe** | `feat(client): add pre-flight health check probe to KavachClient` | `src/kavach/client.py`, `tests/test_agent.py` |
| 20 | **System Architecture & Threat Diagrams** | `docs(architecture): add sequence diagrams and cryptographic threat flow` | `docs/ARCHITECTURE.md` |
| 21 | **Developer API Reference Documentation** | `docs(api): add developer API reference in docs/API_REFERENCE.md` | `docs/API_REFERENCE.md` |
| 22 | **CI Voice DSP & Hardening Regression Job** | `ci(github): add voice DSP, schema, and currency regression job` | `.github/workflows/ci.yml` |
| 23 | **Release Changelog (`v1.0.2` – `v1.1.0`)** | `docs(changelog): add CHANGELOG.md documenting v1.0.2 and v1.1.0 releases` | `CHANGELOG.md` |
| 24 | **Version `v1.1.0` Bump & README Update** | `chore(release): bump version to v1.1.0 and update README docs` | `pyproject.toml`, `src/kavach/__init__.py`, `README.md` |

## [1.0.2] - 2026-11-01

### Verified & Released
- Embedded terminal video recordings (`demo_video.mp4`, `demo_recording.gif`, `demo_video.html`) and official YouTube walkthrough link across `README.md`, `walkthrough.md`, and `SUBMISSION.md`.
- Completed truth audit wording refinements and relabeled invalidated weakened-guard trials (`evidence/live/weakened_guard_trials.jsonl`).
- Verified 11-job CI matrix green (`evidence/ci_run.txt`).
