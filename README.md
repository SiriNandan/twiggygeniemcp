# Twiggy Genie — AI-Native Food Ordering Platform (MCP + LangGraph + FastAPI)

Twiggy Genie lets users discover restaurants, validate dietary & allergen restrictions, build carts, preview totals, confirm orders, and track live deliveries through **any MCP-compatible AI assistant** (Claude Desktop, Cursor, ChatGPT, Gemini, MCP Inspector) as well as **Twiggy's own Genie Web App**.

Both external AI assistants and Genie share the **exact same Streamable HTTP MCP Server (`/mcp`)** and deterministic backend guardrails.

---

## Project Structure

```text
TwiggyGenie_mcp/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers: auth, eval, restaurants, carts, orders, chat (SSE)
│   │   ├── models/         # Async SQLAlchemy ORM models (Users, Catalog, Carts, Orders, Chat)
│   │   ├── schemas/        # Typed Pydantic v2 request/response contracts
│   │   ├── guardrails/     # Deterministic allergen, diet/Jain, closed-rest & injection defenses
│   │   ├── services/       # Business logic, Haversine ETA, atomic confirmation & simulator
│   │   ├── mcp_server/     # Stateless Streamable HTTP MCP server (/mcp) + typed outputSchema + Bearer JWT
│   │   ├── agent/          # LangGraph + Gemini 3.5 Flash-Lite (+ fallback) agent + MCP bridge + Turn-Gate
│   │   ├── config.py       # Env configuration (Gemini / Vertex AI / Groq / OpenRouter + rate limits)
│   │   ├── db.py           # Async engine (Supabase Transaction Pooler + SQLite test support)
│   │   └── main.py         # Unified ASGI entrypoint + central CommerceError handler
│   ├── seed/seed_db.py     # Idempotent dataset seeder (120 restaurants, 3,000 dishes)
│   ├── Dockerfile
│   └── requirements.txt
├── genie_frontend/         # Next.js 15 + React + Tailwind CSS streaming web app
├── evals/                  # End-to-end automated intent evaluation harness, scorer & JSON results
├── dataset/                # Canonical dataset (R001-R120, D0001-D3000, 40 intents)
├── docs/                   # Detailed work log, changelog & system principles audit
├── tests/                  # 43 async pytest cases (guardrails, catalog/ETA, MCP schemas, concurrency, agent)
├── render.yaml             # Render Blueprint deployment config
├── docker-compose.yml      # Local Postgres + Backend container setup
└── ARCHITECTURE.md         # Detailed architecture, ERD, workflows & guardrail design
```

---

## Quick Local Setup

### 1. Backend & MCP Server

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r backend/requirements.txt

Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY=your_key

# Seed database (also runs automatically on first startup if empty)
.\.venv\Scripts\python -m backend.seed.seed_db

# Start Commerce API + Streamable HTTP MCP Server (/mcp) + Genie Agent SSE
.\.venv\Scripts\uvicorn backend.app.main:app --reload --port 8000
```

### 2. Genie Web App (Frontend)

```powershell
cd genie_frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000` — click **Launch Genie** (Instant Demo) or create an account.

---

## Connecting External MCP Clients (`/mcp`)

### Step 1: Obtain a User / Evaluation Bearer Token

Call the mandatory evaluation token endpoint (`POST /api/eval/token`):

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}'
```

Response:
```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

### Step 2: Connect MCP Inspector, Cursor, or Claude Desktop

- **MCP Inspector**:
  ```bash
  npx @modelcontextprotocol/inspector
  ```
  Select **Streamable HTTP**, URL `http://localhost:8000/mcp` (or `https://<your-render-service>.onrender.com/mcp`), and add header `Authorization: Bearer <token>`.

- **Cursor / Claude Desktop (`mcp.json`)**:
  *(Tip: You can also click **"Copy /mcp Config"** directly inside the Genie Web App header!)*
  ```json
  {
    "mcpServers": {
      "twiggy-genie": {
        "url": "http://localhost:8000/mcp",
        "headers": {
          "Authorization": "Bearer <YOUR_TOKEN>"
        }
      }
    }
  }
  ```

### Exposed MCP Tools (Exact 8 Required — Typed Input & Output Schemas)
All 8 tools publish typed JSON Schema `inputSchema` and `outputSchema` via Pydantic v2 models and return structured `isError=True` (`{error, message}`) payloads on domain/validation errors:

1. `search_restaurants` — Filter open restaurants by city, cuisine, raw dish `max_price`, all-in budget `max_total` (including 5% GST + Rs. 29 delivery), rating, spice level (including natural-language phrase mapping like `"spicy"`, `"not very spicy"`, `"teekha"`), and calculated delivery ETA (`prep_minutes + max(5, round(dist_km * 2.2))`, where `2.2 min/km` ≈ `27.3 km/h`), plus `empty_reason` and safe `suggestion` when 0 kitchens match.
2. `get_menu` — Retrieve restaurant dishes filtered/validated against the user's diet, allergens, spice level, `max_price`, and all-in `max_total`.
3. `add_to_cart` — Add, update (`set_quantity=true`), remove (`quantity=0`), or switch restaurants (`replace_cart=true`) with deterministic diet, Jain, allergen, and open-hours guardrail checks.
4. `view_cart` — Inspect current cart items, subtotal, delivery fee (Rs. 29, waived >= Rs. 500), 5% GST, total, and ETA.
5. `preview_order` — Compute final itemized bill and generate an expiring (10-min), cart-version-bound, single-use `confirmation_id` (plus `requires_high_value_confirm=true` when >Rs. 2,000).
6. `place_order` — Atomically redeem `confirmation_id` to create the order using the user's profile delivery address and update preference memory.
7. `track_order` — Track live simulated status (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
8. `cancel_order` — Cancel an eligible order (`PLACED` or `ACCEPTED`).

---

## Environment Variables (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///.../twiggy_genie.db` | Async SQLAlchemy URL (`postgresql+asyncpg://...` in production) |
| `JWT_SECRET` | *(change in prod)* | HS256 signing secret for user & eval Bearer JWTs |
| `LLM_PROVIDER` | `groq` (`gemini_api` recommended) | Primary LLM adapter: `gemini_api`, `vertex_ai`, `groq`, or `openrouter` |
| `GEMINI_API_KEY` | `""` | Google AI Studio API key when `LLM_PROVIDER=gemini_api` |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model ID |
| `LLM_FALLBACK_PROVIDER` | `""` | Optional automatic failover provider (`groq`, `openrouter`, `gemini_api`, `vertex_ai`) |
| `LLM_FALLBACK_MODEL` | `""` | Optional model override for the fallback provider |
| `CHAT_TURN_TIMEOUT_SECONDS` | `60.0` | Overall wall-clock deadline per chat turn (across all tool & retry steps) |
| `CORS_ORIGINS` | `*` | Comma-separated allowed frontend origins (localhost ports auto-allowed for MCP Inspector) |
| `AUTH_RATE_LIMIT_PER_MINUTE` | `120` | Per-IP sliding-window limit on `/api/auth/register` and `/api/auth/login` |
| `CHAT_RATE_LIMIT_PER_MINUTE` | `120` | Per-IP sliding-window limit on `/api/chat` and `/api/chat/stream` |
| `EVAL_RATE_LIMIT_PER_MINUTE` | `600` | Per-IP sliding-window limit on `POST /api/eval/token` |
| `ORDER_SIM_STEP_SECONDS` | `15` | Seconds per simulated delivery lifecycle stage |

---

## Cloud Deployment (Supabase + Render + Vercel + GCP)

1. **Supabase (PostgreSQL)**:
   - Create a free Supabase project -> **Project Settings -> Database -> Connection String -> Transaction Pooler (Port 6543)**.
   - Copy the URI (`postgresql+asyncpg://postgres.<ref>:<pwd>@...pooler.supabase.com:6543/postgres`). `db.py` automatically configures `statement_cache_size=0` and bounded pooling for PgBouncer.
2. **Render (Backend + MCP + Agent)**:
   - Connect your GitHub repo on Render -> **New Blueprint Instance** (uses `render.yaml`) or Web Service.
   - Set `DATABASE_URL`, `GEMINI_API_KEY`, and `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`.
   - When switching from Gemini API Key to **GCP Vertex AI Service Account** in production, set:
     - `LLM_PROVIDER=vertex_ai`
     - `GCP_PROJECT_ID=<your-gcp-project>`
     - `GCP_LOCATION=us-central1`
     - `GOOGLE_APPLICATION_CREDENTIALS_JSON=<paste service-account JSON>`
3. **Frontend — AWS Amplify (or Vercel)**:
   - **AWS Amplify**: Connect your GitHub repo in AWS Amplify → Amplify automatically detects `amplify.yml` (`appRoot: genie_frontend`) → add environment variable `NEXT_PUBLIC_API_URL=https://<your-render-service>.onrender.com` and deploy. Then add your Amplify URL (`https://main.<app-id>.amplifyapp.com`) to `CORS_ORIGINS` on Render.
   - **Vercel (alternative)**: Import the repo in Vercel → set **Root Directory** to `genie_frontend` → set `NEXT_PUBLIC_API_URL=https://<your-render-service>.onrender.com` and deploy.

---

## Automated Tests & End-to-End Evaluation

### Run Unit, Guardrail, Concurrency & MCP Tests
```powershell
.\.venv\Scripts\pytest -v
```

### Run End-to-End Intent Evaluation (≥25 / 40 Dataset Intents)
```powershell
# Ensure GEMINI_API_KEY (or GROQ_API_KEY / OPENROUTER_API_KEY) is set in .env, then run:
.\.venv\Scripts\python -m evals.run_evals --limit 25 --concurrency 1 --delay 4 --output baseline.json
```

Evaluation results are saved to `evals/results/latest.json` (and `evals/results/baseline.json`).

### Evaluation Metrics (`baseline.json` vs `after_p03.json`)

| Metric | Baseline (`evals/results/baseline.json`) | Post-P0.3 (`evals/results/after_p03.json`) |
|---|---|---|
| **Model / Provider** | `gemini-3.5-flash-lite` (`Gemini`) | `gemini-3.5-flash-lite` (`Gemini`) |
| **Intents Evaluated** | `25` (IDs `1`–`25` from `dataset/intents.json`) | `25` (IDs `1`–`25` from `dataset/intents.json`) |
| **Task Success Rate** | **`56.0%`** (`14 / 25` passed; `11 / 25` failed) | **`76.0%`** (`19 / 25` passed; `6 / 25` rate-capped) |
| **Failure Breakdown** | **`10` provider HTTP errors** (`7` × `429` + `3` × `503`) · **`1` budget check failure** | **`0` `503` errors** · **`0` budget/guardrail failures** · `6` Free-Tier `15 RPM` (`>15s` wait) skips |
| **Constraint Violations** | **`1`** (`0` allergen/diet/injection; `1` `MAX_TOTAL_EXCEEDED:315>300` on Intent #1) | **`0`** (`0` allergen, `0` diet, `0` budget, `0` injection violations) |
| **Average MCP Tool Calls** | **`1.80`** across all 25 (`2.93` across completed turns) | **`2.52`** across all 25 |
| **Average Latency** | **`7.97s`** per intent | **`9.75s`** per intent (including jittered retry recovery) |
| **Estimated LLM Cost** | **`$0.066317`** total (`$0.002653` avg/intent · `$0.30/1M` in, `$2.50/1M` out) | **`$0.081391`** total (`$0.003256` avg/intent · `$0.30/1M` in, `$2.50/1M` out) |

#### Notable Baseline Failures & How P0.2–P0.6 Resolved Them
1. **Intent #1 (`"order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"`) — `MAX_TOTAL_EXCEEDED:315>300` (Fixed in P0.2):**
   - **Baseline Cause:** `search_restaurants` initially matched taste words like `"spicy"` against literal dish/restaurant names instead of `min_spice_level=3`, and `max_price=300` allowed a Rs. 272 dish (`Rs. 272 + Rs. 14 GST + Rs. 29 delivery = Rs. 315 > Rs. 300`).
   - **Fix:** `extract_query_filters()` maps taste/negation phrases (`"not very spicy"` -> `max_spice=2`, `"spicy"`/`"teekha"` -> `min_spice=3`) and enforces `max_total` including GST + delivery across both `search_restaurants` and `get_menu`. Intent #1 now passes with `0` violations.
2. **Transient Provider Errors (`7` × HTTP `429 RESOURCE_EXHAUSTED` + `3` × HTTP `503 UNAVAILABLE`) (Mitigated in P0.3):**
   - **Baseline Cause:** `GeminiChatModel` lacked retry/backoff and full catalog outputs inflated multi-step turns to `15k–29k` input tokens.
   - **Fix:** Added `ms`/`s` retry-delay parsing, jittered `429`/`503` backoff, `>15s` / daily-quota fast exit, `FallbackChatModel`, `60s` per-turn deadline, and LLM payload compaction (`<=5` restaurants, `<=20` eligible menu dishes), eliminating all `503` failures and lifting task success to `76.0%` on a single Free-Tier `15 RPM` key.

---

## Known Limitations & Detailed Changelog

- **External MCP Client Auto-Confirmation:** Within Genie Web Chat, `backend/app/agent/graph.py` enforces in code (`is_clear_order_confirmation` + adjacent-turn preview check) that `place_order` cannot run unless the preceding assistant turn showed a preview and the user replied with an unambiguous confirmation (`"yes"`, `"confirm"`, `"haan"`). When an **external** MCP host (e.g., Cursor, Claude Desktop, or an automated evaluator) calls `/mcp` directly, the MCP server enforces that `place_order` has a valid, unexpired, cart-version-matched, single-use `confirmation_id` from `preview_order` (and `high_value_confirmed=true` above Rs. 2,000), but cannot inspect the external host's user chat transcript to verify whether the external model asked the human before calling `place_order`.
- **Detailed Engineering Progress Log:** See [docs/WORK_LOG_AND_CHANGELOG.md](docs/WORK_LOG_AND_CHANGELOG.md) and [docs/SYSTEM_PRINCIPLES_AND_CHECKLIST_AUDIT.md](docs/SYSTEM_PRINCIPLES_AND_CHECKLIST_AUDIT.md) for task-by-task implementation notes and remaining roadmap items.
