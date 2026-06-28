# AI Usage Metering and Quota Service

A FastAPI service that exposes a mocked AI text-generation endpoint and meters usage against per-user credit limits with configurable multipliers.

## What This Implements

- Text generation for a specific user.
- Per-user monthly credit allowance.
- Per-user credit multiplier.
- Raw token usage returned by the AI layer.
- Deterministic credit calculation from token usage.
- Pre-flight quota checks using an estimated hold.
- Post-flight settlement when actual usage is known.
- Usage summary and append-only ledger history endpoints.
- Clear API behavior for quota failures, missing users, duplicate users, and upstream AI failures.

## Requirements

- Python 3.11+
- pip

## Setup

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

On macOS/Linux:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Optional environment variables:

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite+aiosqlite:///./ledger.db` | Async SQLAlchemy database URL |
| `MOCK_AI_LATENCY_SECONDS` | `1.5` | Simulated LLM latency |
| `MOCK_AI_ERROR_RATE` | `0.0` | Random failure rate from `0.0` to `1.0` |

## Run the Service

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open the API docs at [http://localhost:8000/docs](http://localhost:8000/docs).

## Run Tests

```bash
python -m pytest
```

## API Overview

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/admin/users` | Create user with quota and multiplier |
| `GET` | `/api/v1/admin/users` | List users, optionally filtered by username |
| `PUT` | `/api/v1/admin/users/{user_id}/quota` | Update monthly allowance |
| `PUT` | `/api/v1/admin/users/{user_id}/multiplier` | Update credit multiplier |
| `POST` | `/api/v1/generate` | Generate text and meter usage |
| `GET` | `/api/v1/users/{user_id}/usage` | Current balance, consumed credits, and configuration |
| `GET` | `/api/v1/users/{user_id}/history` | Append-only ledger history |

## Quick Demo

```bash
curl -X POST http://localhost:8000/api/v1/admin/users ^
  -H "Content-Type: application/json" ^
  -d "{\"username\":\"alice\",\"monthly_allowance\":500,\"credit_multiplier\":1.5}"
```

Then generate text using the returned `id`:

```bash
curl -X POST http://localhost:8000/api/v1/generate ^
  -H "Content-Type: application/json" ^
  -d "{\"user_id\":\"USER_ID\",\"prompt\":\"Write a haiku about metering.\",\"max_tokens\":50}"
```

Inspect usage:

```bash
curl http://localhost:8000/api/v1/users/USER_ID/usage
curl http://localhost:8000/api/v1/users/USER_ID/history
```

## Credit Model

- Raw usage is `total_tokens` reported by the AI provider.
- Input token estimate is `ceil(len(prompt) / 4)`, with a minimum of 1.
- Pre-flight hold is `(estimated_input_tokens + max_tokens) * user_multiplier`.
- Actual charge is `actual_total_tokens * user_multiplier`.
- `max_tokens` defaults to `50` and controls the output-token buffer used for the hold.
- `max_tokens` is not the full request cost. A request with `max_tokens=40` still reserves credits for `estimated_input_tokens + 40`.
- Settlement records the difference between the hold and actual charge.
- If actual usage is lower than the hold, settlement is a positive rebate.
- If actual usage is higher than the hold, settlement is a negative adjustment.

## Important Behavior

- If the estimated hold exceeds remaining credits, the request is rejected with `402`.
- Example: with `80` credits remaining and multiplier `1.0`, `max_tokens=40` is only affordable if the prompt estimate is `40` input tokens or less. A longer prompt makes the hold exceed `80` and is rejected before the AI call.
- If generation succeeds, the ledger records `RESERVE` and `SETTLE`.
- If generation fails before usage is available, the ledger records `RESERVE` and `RELEASE`, and the API returns `502`.
- The multiplier is snapshotted at request start, so later multiplier changes do not rewrite historical usage.
- Near-simultaneous requests for the same user are serialized during the reserve phase to prevent double spending.

## Status Codes

| Status | Meaning |
| --- | --- |
| `200` | Request succeeded |
| `201` | User created |
| `402` | Quota exceeded during pre-flight check |
| `404` | User not found |
| `409` | Username already exists |
| `422` | Request validation failed |
| `502` | AI provider failed after a hold was reserved |

See [DESIGN.md](DESIGN.md) for architecture, tradeoffs, consistency behavior, and a worked quota example.
