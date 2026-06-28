# Solution Design Document

**Project:** AI Usage Metering and Quota Service

## 1. Overview

This service is a usage-control layer for an AI text-generation product. Clients submit a prompt for a user, the service checks whether the user can afford the estimated request, calls an AI provider, records the reported token usage, and returns both the generated text and metering result.

The main design problem is that exact AI usage is only known after generation completes. The implementation handles that with a two-step ledger flow:

1. Reserve an estimated maximum cost before calling the AI provider.
2. Settle the reservation once actual token usage is known.

The goal is pragmatic correctness: clear per-user configuration, deterministic credit calculation, visible audit history, and predictable behavior around quota boundaries.

## 2. Package Structure

The project is organized as a small domain-modular FastAPI service:

```text
app/
  core/                  # Domain exceptions
  shared/                # Database session, dependencies, AI provider interfaces
  domains/
    identity/            # User configuration: quota and multiplier
    generation/          # POST /generate orchestration
    ledger/              # Credit rules, quota enforcement, usage history
tests/                   # API and behavior tests
```

Responsibilities are intentionally separated:

- API routers handle request/response shape and dependency wiring.
- Identity owns user configuration.
- Generation orchestrates user lookup, reservation, AI provider call, and settlement.
- Ledger owns balances, quota checks, credit entries, and usage reporting.
- Providers hide whether generation is mocked or backed by a real model.

## 3. Persistence Choice

The service uses SQLite through SQLAlchemy 2.0 async sessions.

Why SQLite:

- Easy to run locally and in review.
- No Docker or external database is required.
- Tests can use isolated in-memory SQLite.
- SQLAlchemy keeps the application logic mostly portable.

Tradeoff:

- SQLite is acceptable for this assignment and local demos, but production Postgres would need more than only changing `DATABASE_URL`. The async Postgres driver, migrations, deployment configuration, and Postgres-backed integration tests should be added before calling that production-ready.

## 4. User Configuration

Each user has:

- `monthly_allowance`: configured credit quota.
- `credit_multiplier`: multiplier applied to raw AI token usage.

Different users can have different allowances and multipliers. Admin endpoints support creating users and updating both settings.

Historical ledger entries are not rewritten when a user's multiplier changes. A generation request snapshots the multiplier at request start and uses that value for both reservation and settlement.

## 5. Credit Calculation

Raw usage is measured in total tokens reported by the AI layer:

```text
total_tokens = prompt_tokens + completion_tokens
```

The deterministic credit rule is:

```text
actual_cost = total_tokens * user_credit_multiplier
```

Before generation, the service estimates a maximum cost:

```text
estimated_input_tokens = max(1, ceil(len(prompt) / 4))
max_cost = (estimated_input_tokens + requested_max_tokens) * user_credit_multiplier
```

`requested_max_tokens` defaults to `50` and can be provided by the client in `POST /generate`. The mock provider respects that value as a completion-token cap.

Important: `requested_max_tokens` is only the output-token allowance. The pre-flight hold always includes both estimated input tokens and requested output tokens. For example, with `80` credits remaining and multiplier `1.0`, a request using `max_tokens=40` is rejected if the prompt is estimated above `40` input tokens, because the hold would exceed `80`.

## 6. Ledger Model

Balances are derived from an append-only ledger instead of being stored as mutable counters.

```text
spendable_balance = monthly_allowance + sum(ledger_entry.amount)
```

Ledger entries are signed deltas:

| Entry Type | Meaning | Amount |
| --- | --- | --- |
| `RESERVE` | Pre-flight hold before AI call | Negative estimated cost |
| `SETTLE` | Difference between hold and actual cost | Positive rebate or negative extra charge |
| `RELEASE` | Refund when the AI provider fails before usage is available | Positive held amount |
| `GRANT` | Reserved enum value for future manual credits | Positive credit |

Each request uses one `transaction_id`, shared by its `RESERVE` and terminal `SETTLE` or `RELEASE` entries.

## 7. Request Lifecycle

### Success Path

1. The generation endpoint reads `user_id`, `prompt`, and optional `max_tokens`.
2. The user is loaded from the identity domain.
3. The current multiplier is snapshotted.
4. The estimated hold is calculated.
5. The reserve phase runs inside a per-user async lock and database transaction.
6. If the user cannot afford the hold, the API returns `402`.
7. If the user can afford the hold, a `RESERVE` entry is committed immediately.
8. The AI provider generates text and returns token usage.
9. Actual cost is calculated from `total_tokens`.
10. A `SETTLE` entry records the rebate or extra charge.
11. The response includes generated text, total tokens, credits charged, transaction id, and remaining balance.

### AI Failure Path

If the AI provider raises before usage is available:

1. The service writes a `RELEASE` entry for the full held amount.
2. The user's spendable balance returns to its pre-request value.
3. The API returns `502`.

The mock provider only reports usage on success. A real provider that exposes partial usage on failure could record a partial `SETTLE` before releasing the unused hold.

## 8. Quota and Consistency Behavior

| Scenario | Behavior |
| --- | --- |
| User does not exist | `404 user_not_found` |
| User has zero allowance | Estimated hold fails with `402 quota_exceeded` |
| User has already exhausted quota | Estimated hold fails with `402 quota_exceeded` |
| Estimated request exceeds remaining credits | Request is rejected before AI call with `402` |
| Request appears affordable and succeeds | `RESERVE` then `SETTLE`; final balance reflects actual cost |
| Actual usage is lower than estimate | `SETTLE` is a positive rebate |
| Actual usage is higher than estimate | `SETTLE` is negative, charging the overrun |
| AI fails before usage is available | `RELEASE` refunds the hold, API returns `502` |
| Multiplier changes after earlier usage | Historical ledger entries remain unchanged |
| Multiplier changes while request is in flight | In-flight request uses the snapshotted multiplier |
| Near-simultaneous requests for one user | Reserve phase is serialized per user, and holds are committed before the AI call |

The implementation also uses SQLAlchemy `with_for_update()` in the reserve query. SQLite does not provide the same row-locking semantics as Postgres, so the in-process per-user async lock is the practical guard for local tests and demos. In production with Postgres, row-level locking would become the cross-process consistency guard.

## 9. Concrete Numerical Example

User Alice has:

- Monthly allowance: `500`
- Credit multiplier: `1.5`
- Current spendable balance: `100`

Alice sends:

```text
prompt = "Write a poem"
max_tokens = 50
```

The prompt length is 12 characters, so:

```text
estimated_input_tokens = ceil(12 / 4) = 3
estimated_total_tokens = 3 + 50 = 53
pre_flight_hold = 53 * 1.5 = 79.5 credits
```

Alice has `100` credits remaining, so the request is allowed and the ledger writes:

```text
RESERVE -79.5
```

Her visible spendable balance during generation is:

```text
100 - 79.5 = 20.5
```

If the AI provider returns:

```text
prompt_tokens = 3
completion_tokens = 12
total_tokens = 15
```

Then actual cost is:

```text
actual_cost = 15 * 1.5 = 22.5 credits
rebate = 79.5 - 22.5 = 57.0 credits
```

The settlement entry is:

```text
SETTLE +57.0
```

Final balance:

```text
100 - 79.5 + 57.0 = 77.5
```

Alice consumed exactly `22.5` credits.

## 10. API Surface

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service health |
| `POST` | `/api/v1/admin/users` | Create a user with quota and multiplier |
| `GET` | `/api/v1/admin/users` | List users |
| `PUT` | `/api/v1/admin/users/{user_id}/quota` | Update allowance |
| `PUT` | `/api/v1/admin/users/{user_id}/multiplier` | Update multiplier |
| `POST` | `/api/v1/generate` | Generate text and meter usage |
| `GET` | `/api/v1/users/{user_id}/usage` | Inspect balance, consumed credits, and configuration |
| `GET` | `/api/v1/users/{user_id}/history` | Inspect ledger records |

## 11. Testing Strategy

Tests are written against the FastAPI app using `httpx` and an isolated in-memory SQLite engine.

Coverage includes:

- Successful generation and usage recording.
- Credit calculation using a per-user multiplier.
- Different users receiving different quota and multiplier behavior.
- Quota rejection when the estimated hold exceeds remaining credits.
- Quota rejection after allowance is exhausted.
- Zero-allowance behavior.
- Missing user behavior.
- AI provider failure and hold release.
- Usage summary and ledger history retrieval.
- Estimate-vs-actual rebate behavior.
- Actual usage exceeding the estimate.
- Multiplier snapshotting during an in-flight request.
- Near-simultaneous requests for the same user.

Run:

```bash
python -m pytest
```
