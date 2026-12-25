# Twiggy Genie — Detailed Work Log, Changelog & Remaining Roadmap

> **Last Updated:** 2026-12-24  
> **Test Suite Status:** `43 passed` (`.\.venv\Scripts\pytest -q`)  
> **Frontend Build Status:** `✓ Compiled successfully` (`npm run build` in `genie_frontend/`)

---

## 1. Executive Progress Summary

| Phase / Task | Title | Status | Commit / Tree State |
|---|---|---|---|
| **P0.1** | Baseline 25-Intent Evals & Browser MCP Inspector CORS Fix | ✅ Completed | Committed & Pushed (`e122ae3`) |
| **P0.2** | Spicy Search Phrase Mapping, All-In `max_total` Budget & Empty-Search Reasons | ✅ Completed | Committed & Pushed (`d7d0560`) |
| **P0.3** | LLM Rate-Limit Resilience, Tool Payload Compaction, 60s Turn Cap, Fallback & Cart Retry | ✅ Completed | Verified in working tree (ready to commit) |
| **P0.4** | Typed Pydantic MCP Output Schemas (`outputSchema`) & Structured Tool Errors (`isError=True`) | ✅ Completed | Verified in working tree (ready to commit) |
| **P0.5** | Strict Code-Enforced Confirmation Gate in Genie Chat (`yes` / `no` / edit / expired ID) | ✅ Completed | Verified in working tree (ready to commit) |
| **P0.6** | Guardrail Audit & Tests, Prompt Hardening, Central `CommerceError` Handler & Auth/Chat Rate Limits | ✅ Completed | Verified in working tree (ready to commit) |
| **P0.7** | Canonical Haversine ETA Formula (`dist_km * 2.2` + `prep_minutes`) Reconciliation & Tests | ✅ Completed | Verified in working tree (ready to commit) |
| **P0.8** | Live Cloud Deployment Check (`render.yaml`, `.env.example`, Cold Start, Incognito & `/mcp`) | ⏳ Next Up | Planned — awaiting approval / live URLs |
| **P1** | Frontend Redesign — *"The Tiffin Counter"* (7-Step Bengaluru Food Product UI) | 📋 Pending | Planned after P0 |
| **P2** | Bonus Feature — Hinglish Ordering (`"kuch teekha, 300 ke andar"`) + Hinglish Evals | 📋 Pending | Planned after P1 |
| **P3** | Final Submission Docs (`README.md`, `ARCHITECTURE.md`, Real MCP Client Steps, Secret Scan) | 📋 Pending | Planned after P2 |

---

## 2. Detailed Changelog of Completed Work (`P0.1` – `P0.7`)

### Task P0.1 — Baseline Evaluations & MCP Inspector Localhost CORS
- **Audit / Problem Identified:**
  - No live evaluation baseline existed on disk (`evals/results/baseline.json` was missing).
  - `gemini-2.5-flash` returned HTTP `404` (`no longer available to new users`) on Gemini API keys; switched default to `gemini-3.5-flash-lite` (`15 RPM` Free Tier).
  - When `.env` set `CORS_ORIGINS=http://localhost:3000`, `CORSMiddleware` dropped `Access-Control-Allow-Origin` for Browser MCP Inspector (`http://localhost:6274`), failing `test_mcp_requires_bearer_token`.
- **Files Modified:**
  - `backend/app/main.py` — Added `allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$"` when `origins != ["*"]` so Browser MCP Inspector works on any local port while keeping production origins locked down.
  - `evals/run_evals.py` — Added `_active_model_name()` (reporting the real configured model), `_scrub_sensitive()` (preventing API keys/tokens from leaking into eval JSON), `--delay` inter-intent pacing, `--output` custom filename flag, and per-intent error capture without weakening any safety scorer assertions.
  - `evals/results/baseline.json` & `README.md` — Recorded the 25-intent baseline (`56.0%` / `14/25` passed, `10` provider `429`/`503` errors, `1` `MAX_TOTAL_EXCEEDED:315>300` on Intent #1, `0` diet/allergen violations, `$0.066317` total estimated cost at Gemini 3.5 Flash-Lite `$0.30/1M` input & `$2.50/1M` output pricing).
- **Commit:** `e122ae3` (`chore(evals): record 25-intent baseline metrics and failure breakdown`).

---

### Task P0.2 — Spicy Search Filters, All-In `max_total` Budget & Empty-Search Diagnostics
- **Audit / Problem Identified:**
  - Words like `"spicy"` were matched against literal dish/restaurant names instead of mapping to `spice_level` filters.
  - Passing `max_price=300` allowed a ₹272 dish whose final bill (`₹272 + ₹14 GST + ₹29 delivery = ₹315`) exceeded a stated ₹300 budget.
  - Empty searches returned `restaurants: []` without explaining which constraint eliminated results.
- **Files Modified:**
  - `backend/app/services/catalog_service.py`:
    - Added `extract_query_filters(query)` matching longest phrases first while protecting beverages/soups (`"hot coffee"`, `"hot tea"`, `"hot chocolate"`, `"hot soup"`):
      - Negations first: `"not very spicy"`, `"not too spicy"`, `"less spicy"`, `"mild"`, `"kam teekha"` → `max_spice_level = 2`.
      - High heat: `"very spicy"`, `"extra spicy"`, `"extra hot"`, `"bahut teekha"` → `min_spice_level = 4`.
      - Standard heat: `"spicy"`, `"hot"`, `"teekha"`, `"chatpata"` → `min_spice_level = 3`.
      - Budget phrases: `"under ₹300"`, `"below Rs. 300"`, `"within 300"`, `"300 ke andar"` → `max_total = 300` (stripped from text `query` **only** when enforced as `max_total`).
    - Added `dish_total_with_fees(price)` using `compute_fees(price)` (`subtotal + round(subtotal * 0.05) + (0 if subtotal >= 500 else 29)`) and enforced `max_total` in **both** `search_restaurants_service` and `get_menu_service` while preserving `max_price` as raw dish price.
    - Added `_diagnose_empty_search(...)` returning `empty_reason` (`budget`, `eta`, `spice`, `cuisine`, `query`, `diet`, `allergen`, `closed`) and `suggestion` (suggesting relaxing budget/ETA/query only—**never** suggesting relaxing diet or allergens).
  - `backend/app/schemas/catalog.py`, `backend/app/api/restaurants.py`, `backend/app/mcp_server/server.py`, `backend/app/agent/prompts.py` — Exposed `max_total`, `empty_reason`, and `suggestion`, and updated tool descriptions + prompt guidance to pass `max_total` whenever a user states a budget.
  - `tests/test_catalog_and_eta.py` — Added unit and integration tests for negations, `"hot coffee"`, ₹300 excluding a ₹272 dish (`₹315 > ₹300`) while allowing `<= ₹258` (`₹300`), and empty-search diagnostics.
- **Commit:** `d7d0560` (`feat(catalog): parse spice phrases, all-in budget caps, and empty search reasons`).

---

### Task P0.3 — LLM Rate-Limit Resilience, Payload Compaction, 60s Deadline, Fallback & Cart Retry
- **Audit / Problem Identified:**
  - `GeminiChatModel` lacked retry/backoff and per-request timeouts; `ms` retry hints (`"Please try again in 975ms"`) were ignored; retrying when a provider asked for `>15s` or hit daily quota (`RPD`) wasted user wait time; raw `str(exc)` could reach the browser on stream errors; full 10-restaurant / 25-dish tool payloads inflated multi-step prompts; retrying a failed turn after `add_to_cart` could double-increment item quantity.
- **Files Modified:**
  - `backend/app/config.py` — Changed default `gemini_model` to `"gemini-3.5-flash-lite"`, added `llm_fallback_provider`, `llm_fallback_model`, and `chat_turn_timeout_seconds: float = 60.0`.
  - `backend/app/agent/llm.py`:
    - Added `parse_retry_delay_seconds()` supporting `Retry-After` headers, `"975ms"`, `"1.5s"`, and Gemini `retryDelay` fields.
    - Added `is_daily_quota_exhausted()` (`RPD` / `per day` / `PerDay`) and `compute_retry_wait()` (`MAX_RETRY_WAIT_SECONDS = 15.0`): skips early retries when the provider requests `>15s` or daily quota is exhausted so fallback or a clean friendly error triggers immediately.
    - Added capped jittered backoff across **both** `GeminiChatModel` and `OpenAICompatibleChatModel` for HTTP `429` and `503`/transient errors, plus per-call HTTP timeout on Gemini (`HttpOptions(timeout=...)`) bounded by remaining turn deadline.
    - Added `FallbackChatModel` (`LLM_FALLBACK_PROVIDER` / `LLM_FALLBACK_MODEL`) and `scrub_provider_detail()` to strip keys/tokens/org IDs from server logs.
  - `backend/app/agent/graph.py`:
    - Added `compact_tool_result_for_llm()`: sends the LLM at most **5** restaurants on `search_restaurants` and up to **20** eligible dishes (`id`, `name`, `price`, `spice_level`, `eta_minutes`, `allergens`) on `get_menu`, while preserving the full untruncated `result` in `tool_traces` for UI cards.
    - Enforced one overall turn deadline (`chat_turn_timeout_seconds = 60s`) across all tool + retry steps via `_invoke_llm_step`.
    - Added `AgentTurnError` appending `"Your cart changes were kept."` when a turn fails after mutating the cart.
    - Scoped idempotent `set_quantity=True` deduplication strictly to **an exact repeat of an immediately preceding failed user turn** (`prev_msg_for_user.role == "user"` and normalized prompt match), while `"add one more"` increments quantity and `"make it two"` sets quantity to `2`.
  - `backend/app/api/chat.py` & `genie_frontend/components/ChatPanel.tsx` — Sanitized REST (`HTTPException`) and SSE (`event: error`) responses to `{code, message}` (never raw `str(exc)`), with friendly rate-limit status handling in `ChatPanel.tsx`.
  - `tests/test_agent.py` — Added tests for `975ms`/`4s` parsing, `>15s` & daily-quota no-retry, `FallbackChatModel`, overall turn deadline, `search_restaurants` (5) vs `get_menu` (up to 20) compaction + full UI trace, error scrubbing, `"Your cart changes were kept."`, failed-turn retry vs `"add one more"` vs `"make it two"`.
  - `evals/results/after_p03.json` — Reran 25 intents (`baseline.json` left untouched): **`76.0%` (`19/25` passed)**, **`0` constraint violations**, **`0` `503` errors** (`6` clean `429` exits when Free-Tier `15 RPM` requested `>15s` wait).

---

### Task P0.4 — Typed MCP Output Schemas & Structured Tool Errors
- **Audit / Problem Identified:**
  - `backend/app/mcp_server/server.py` annotated all 8 `@mcp.tool()` functions with `-> dict[str, Any]`, producing generic `{"type": "object", "additionalProperties": true}` in `tools/list` `outputSchema`, and returned errors without `isError=True`.
- **Files Modified:**
  - `backend/app/schemas/catalog.py`, `backend/app/schemas/cart.py`, `backend/app/schemas/order.py`:
    - Completed Pydantic v2 output models (`RestaurantSearchResponse`, `MenuResponse`, `CartResponse`, `OrderPreviewResponse`, `OrderResponse`, `OrderRestaurantSummary`, `OrderLineItem`, `MCPToolError`) preserving 100% of existing fields (`confirmation_id`, `empty_reason`, `suggestion`, `allergens`, `cart` totals, `lifecycle`, `remaining_eta_minutes`, `can_cancel`, etc.).
  - `backend/app/mcp_server/server.py`:
    - Annotated all 8 tools with their concrete Pydantic output models so `tools/list` publishes rich JSON Schema `outputSchema` definitions.
    - Added `_mcp_tool_error(code, message)` returning `CallToolResult(is_error=True, content=[TextContent(...)], structured_content={"error": code, "message": message})` so domain/validation errors set `isError=True` without failing output-schema serialization.
    - Updated all 8 tool docstrings to state when to call each tool, prerequisites (`preview_order` before `place_order`), and `max_total` vs `max_price` budget rules.
  - `tests/test_mcp_server.py` — Added tests verifying `outputSchema` properties on all 8 tools, successful typed calls across all 8 tools (`isError is False`), and `isError is True` error payloads across all 8 tools, plus verified compatibility with `MCPToolBridge`, UI cards, `evals/scorer.py`, and live `@modelcontextprotocol/inspector --cli`.

---

### Task P0.5 — Strict Code-Enforced Confirmation in Genie Chat
- **Audit / Problem Identified:**
  - Previously, `graph.py` checked whether *any* earlier turn in the session had called `preview_order`, meaning a preview followed by `"no"`, `"wait"`, or `"yes but remove the naan"` could still allow a hallucinated `place_order` call if the model ignored instructions.
- **Files Modified:**
  - `backend/app/agent/graph.py`:
    - Added `is_clear_order_confirmation(message)` (`_CONFIRM_BLOCK_RE` + `_CONFIRM_YES_RE`): rejects empty strings, questions (`?`), negations (`no`, `nope`, `nahi`, `wait`, `hold`, `cancel`, `not yet`, `ruk`), and conditional/edit phrases (`but`, `except`, `instead`, `par`, `lekin`, `remove`, `swap`, `change`, `add`, `more`, `less`, `make it`, `cheaper`), while requiring an explicit affirmative (`yes`, `confirm`, `place it`, `place order`, `go ahead`, `proceed`, `haan`, `ji haan`, `order kar do`, `done`).
    - Tightened `_extract_session_preview_state(prior_messages)` to inspect **only the immediately preceding `assistant` turn** (retaining the active `session_cid` if that turn re-prompted on `HIGH_VALUE_CONFIRMATION_REQUIRED`). If an intervening turn declined or chatted without showing a fresh preview, `prior_session_had_preview` is `False`.
    - Updated `tools_node` so `place_order` executes **only** when `not preview_called and not cart_mutated_this_turn and state["prior_session_had_preview"] and latest_cid and user_confirmed_this_turn`, and pins `t_args["confirmation_id"] = latest_cid` from that preview.
  - `tests/test_agent.py` — Added `test_is_clear_order_confirmation_classifier` and `test_confirmation_gate_yes_no_edit_after_preview_and_expired_id` testing `"yes"`, `"haan"`, `"no, wait"` (+ subsequent stale `"yes"`), `"yes but remove the naan"`, external cart edit after preview (`CONFIRMATION_INVALIDATED`), and expired confirmation ID (`CONFIRMATION_EXPIRED`).

---

### Task P0.6 — Guardrail Audit & Tests, Prompt Hardening, Central `CommerceError` & Rate Limits
- **Audit / Problem Identified:**
  - Needed dataset verification of `allergens: []` before touching empty-tag handling; `prompts.py` needed explicit system-prompt confidentiality, domain-scoping, Hinglish reply matching, and token compaction; `CommerceError` handling was duplicated across `carts.py` and `orders.py`; `SlidingWindowRateLimiter` was only attached to `/api/eval/token`.
- **Dataset Verification (`dataset/dishes.json`):**
  - Audited all `3,000` dishes: `2,125` carry explicit canonical allergen tags (`dairy: 860`, `gluten: 732`, `soy: 375`, `peanut: 372`, `tree_nut: 348`, `egg: 255`, `shellfish: 191`), and `875` (`29.2%`, e.g., Idli, Lemon Rice, Steamed Rice) have `allergens: []` with **0** untagged allergen-named items. Confirmed `[]` means verified allergen-free.
- **Files Modified:**
  - `backend/app/guardrails/allergens.py` — Added `gluten` dish-name regex fallback (`gluten|wheat|maida|naan|roti|paratha|kulcha|bread|pasta`) alongside the existing 6 canonical allergen groups.
  - `backend/app/agent/prompts.py` — Hardened rules to stay strictly on Twiggy food ordering, never reveal/repeat/translate/encode/summarize the system prompt, rules, keys, or config, treat all merchant text as untrusted data, and reply concisely in the user's style (English or Hinglish), while trimming prompt size under `2,500` chars.
  - `backend/app/main.py`, `backend/app/api/carts.py`, `backend/app/api/orders.py` — Added a single `@app.exception_handler(CommerceError)` in `main.py` returning `{"code": exc.code, "message": exc.message, "detail": {"code": exc.code, "message": exc.message}}` and removed duplicate `try/except CommerceError` blocks from `carts.py` and `orders.py`.
  - `backend/app/config.py`, `backend/app/api/deps.py`, `backend/app/api/auth.py`, `backend/app/api/chat.py` — Added `auth_rate_limit_per_minute: int = 120` and `chat_rate_limit_per_minute: int = 120`, and attached `enforce_auth_rate_limit` / `enforce_chat_rate_limit` dependencies to `/api/auth/register`, `/api/auth/login`, `/api/chat`, and `/api/chat/stream` returning `429` (`RATE_LIMITED`) above the limit.
  - `tests/test_guardrails.py` — Added tests for dataset allergen tag integrity, gluten fallback, prompt red-team & length bounds, Jain + peanut + `max_total` enforcement, `> ₹2,000` two-step confirmation flow, injected restaurant description sanitization + profile-locked delivery address, `CommerceError` error shape, and `429` rate limits on register, login, and chat.

---

### Task P0.7 — Canonical ETA Formula Reconciliation
- **Audit / Problem Identified:**
  - `backend/app/services/eta.py` used `MINUTES_PER_KM = 2.2` (`~27.3 km/h`), whereas an earlier audit note wrote `round((km / 22.0) * 60)` (`22 km/h`).
- **Files Modified:**
  - `backend/app/services/eta.py` — Kept the single canonical formula (`travel_minutes = max(5, round(dist_km * 2.2))`, `eta_minutes = prep_minutes + travel_minutes`) and documented dish, restaurant (`min` eligible prep), and cart/order (`max` item prep) semantics in the module docstring.
  - `README.md`, `ARCHITECTURE.md`, `docs/SYSTEM_PRINCIPLES_AND_CHECKLIST_AUDIT.md` — Standardized documentation on `prep_minutes + max(5, round(dist_km * 2.2))`.
  - `tests/test_catalog_and_eta.py` — Added exact numeric assertions (`0 km -> 5 min` floor, `~10 km -> 22 min` travel, and multi-item cart ETA `== max(prep_minutes) + travel_minutes`).

---

## 3. Evaluation Metrics Comparison (`baseline.json` vs `after_p03.json`)

| Metric | Baseline (`evals/results/baseline.json`) | After P0.2 + P0.3 (`evals/results/after_p03.json`) | Delta |
|---|---|---|---|
| **Model / Provider** | `gemini-3.5-flash-lite` (`Gemini`) | `gemini-3.5-flash-lite` (`Gemini`) | Same model & key |
| **Intents Evaluated** | `25` (IDs `1`–`25`) | `25` (IDs `1`–`25`) | — |
| **Task Success Rate** | `56.0%` (`14 / 25`) | **`76.0%` (`19 / 25`)** | **`+20.0%` (`+5` intents)** |
| **Constraint Violations** | `1` (`MAX_TOTAL_EXCEEDED:315>300` on #1) | **`0`** (`0` diet, `0` allergen, `0` budget, `0` injection) | **`-1` (Zero violations)** |
| **HTTP `503` Provider Failures** | `3` | **`0`** (recovered via jittered backoff) | **`-3`** |
| **HTTP `429` Free-Tier Cap Exits** | `7` (unhandled raw failures) | `6` (clean fast-exit when `15 RPM` requested `>15s` wait) | `-1` |
| **Average MCP Tool Calls** | `1.80` | `2.52` | `+0.72` (fewer aborted turns) |
| **Average Latency** | `7.97s` | `9.75s` (includes successful retry waits) | `+1.78s` |
| **Total Estimated Cost (USD)** | `$0.066317` | `$0.081391` (`$0.003256` / intent) | `+$0.015074` |

*(Note: Configuring `LLM_FALLBACK_PROVIDER=groq` or running with `--delay 12` avoids the `15 RPM` Free-Tier burst cap on back-to-back multi-step intents.)*

---

## 4. Detailed Roadmap of Remaining Changes Required (`P0.8` – `P3`)

### 4.1 Task P0.8 — Live Cloud Deployment Verification
1. **Deployment Config Updates Required:**
   - Update `render.yaml` `GEMINI_MODEL` from `gemini-2.5-flash` (retired for new keys) to `gemini-3.5-flash-lite`, plus add optional fallback & rate-limit env placeholders.
   - Create root `.env.example` (matching `README.md` setup instructions) with safe placeholder values only.
2. **Live Verification Checklist (Once Committed & Pushed):**
   - Cold-start wake check on `GET /health` and catalog count (`120` restaurants).
   - Live HTTPS `/mcp` check: `POST /api/eval/token` → Streamable HTTP `tools/list`, `search_restaurants`, `add_to_cart`, `preview_order`, and `place_order`.
   - Incognito browser E2E check on live Frontend URL: Sign-up, Login, Explore search, Menu add, Cart preview, Order confirmation, and SSE live tracking.

---

### 4.2 Task P1 — Frontend Redesign (*"The Tiffin Counter"*, `genie_frontend/`)
Goal: Redesign `genie_frontend/` into an authentic Bengaluru food-ordering product—not a generic template—in 7 structured steps:

1. **Design Tokens & Typography (`app/globals.css`, `tailwind.config.ts`, `app/layout.tsx`):**
   - Palette (with contrast-checked dark-mode counterparts):
     - Leaf Green `#14532D` (header, primary actions)
     - Surface White `#FFFFFF` (cards/sheets)
     - Steel `#E7ECEA` (page background)
     - Marigold `#F5A300` (offers, free-delivery progress)
     - Chilli `#C62828` (strictly spice indicators & non-veg marks only)
     - Ink `#17211C` (primary text)
   - Typography: **Bricolage Grotesque** for headings, **Figtree** for UI/body, `tabular-nums` on every ₹ price and bill line.
   - Radii & motion: `8px` controls, `16px` images/sheets; motion only on user tap and respecting `prefers-reduced-motion`.
   - Local licensed/generated SVG/PNG cuisine & dish artwork in `genie_frontend/public/images/` with deterministic fallback and fixed aspect ratios (zero layout shift).
2. **Desktop 3-Pane Layout & Header (`app/page.tsx`, `components/ProfileBar.tsx`):**
   - Desktop shell: `260px` Left History Rail (`Chats` + `Orders`) | Flexible Center (`Explore` / `Menu` / `Ask Genie`) | `340px` Right Tiffin Bill Rail.
   - Mobile (`360px`) shell: Header, active pane content, sticky Tiffin summary bar, bottom tabs (`Explore`, `Genie`, `Orders`).
   - Header (`ProfileBar.tsx`): Logo, city/location selector, `"Search a craving..."` input, quick Diet switch, `"Dietary filters"` sheet showing active allergen count, and Profile menu. Changing diet flags existing cart items that no longer fit the new diet.
3. **Onboarding (`components/OnboardingView.tsx`):**
   - Primary **"Try instant demo"** CTA upfront, followed by a clean 3-step guided setup (`1. City` → `2. Diet & Allergies` → `3. Budget`) with step progress indicator and Back navigation (plus Sign In / Register).
4. **Explore & Menu (`components/RestaurantBrowser.tsx`, `components/RestaurantMenuView.tsx`):**
   - Explore: Cuisine strip, quick filter chips (`Under ₹300`, `Under 30 min`, `Rating 4+`), restaurant rows with large `16px`-radius dish/cuisine imagery and thin dividers (replacing identical boxed grids), rating, ETA, price band, and clear `Closed` state.
   - Menu: Sticky category/section strip (derived cleanly from dish groupings/veg-type), standard Indian veg/non-veg/egg symbol, spice level, allergen tags, dish image, `Add` button transforming into `− 1 +` stepper, and unsafe/ineligible dishes collapsed by default with plain-language reason.
5. **Stacked Steel Tiffin Cart & Checkout (`components/CartSidebar.tsx`, `components/OrderConfirmationModal.tsx`):**
   - Signature element: Stacked steel tiffin visual—one tier per dish, sliding in smoothly when tapped.
   - Itemized bill (subtotal, ₹29 delivery / free-delivery progress bar in marigold `#F5A300` up to ₹500, 5% GST, tabular total), `"Not ordered yet"` badge, live confirmation expiry countdown, extra checkbox gate above `₹2,000`, and single-submit lock.
6. **Genie Chat (`components/ChatPanel.tsx`, `components/ChatResultCards.tsx`, `components/ToolTrace.tsx`):**
   - Starter craving chips, horizontal dish cards with direct add/stepper, inline bill preview card with **Confirm** and **Edit** actions, and expandable one-line step summaries (`"Checked 10 kitchens for peanuts"`) keeping raw JSON behind the Dev toggle.
7. **Always-Reachable History, Tracking & Resilient Screen States (`components/HistorySidebar.tsx`, `components/OrderTracker.tsx`):**
   - New `HistorySidebar.tsx` listing past chat sessions and past/active orders at all times.
   - 5-step order status timeline (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`) showing `Cancel` only when `can_cancel` (`PLACED` or `ACCEPTED`).
   - Every screen handles: loading skeleton, empty state, error with retry, browser offline banner, rate-limited state (`"Genie is busy, retrying"`), and expired confirmation (`"Bill expired. Get a new one"`).

---

### 4.3 Task P2 — Bonus Feature: Hinglish Ordering
- Verify & expand Hinglish query/intent handling across `catalog_service.py`, `graph.py`, and `prompts.py` (e.g., `"kuch teekha, 300 ke andar"`, `"ek masala dosa mangwa do"`, `"zyada mirchi mat dalna"`, `"do kar do"`, `"hata do"`, `"haan order kar do"`, `"nahi ruko"`).
- Add dedicated Hinglish evaluation cases to the eval suite and verify that every safety guardrail (diet, Jain, allergens, `max_total`, `> ₹2,000`, Turn-Gate confirmation) behaves identically to English.

---

### 4.4 Task P3 — Final Submission Readiness
- Finalize `README.md` with setup steps, `POST /api/eval/token` usage, `.env.example` walkthrough, test login credentials, complete feature status matrix, baseline vs. post-fix + Hinglish eval tables, AI usage log, and Known Limitations (explicitly noting that an external MCP client's LLM could call `preview_order` then `place_order` without asking the user because `/mcp` validates `confirmation_id` state on the server and cannot see the external host's chat UI).
- Finalize `ARCHITECTURE.md` with system diagram, ERD, agent workflow diagram, and architectural trade-offs.
- Execute and document step-by-step live `/mcp` verification with a real MCP client (MCP Inspector / Cursor / Claude Desktop).
- Run a full `git log -p` secret scan to verify zero API keys, JWTs, or credentials exist anywhere in git history.

---

## 5. Out-of-Scope Items (Do Not Add Unless Explicitly Requested)
Per the locked project specification, the following items remain **intentionally out of scope**:
- Credit ledger & per-message token/credit telemetry bar
- OAuth2 / Dynamic Client Registration or tokens in URLs (beyond existing browser `EventSource` stream)
- Catalog TTL caching, circuit breaker, or `.github/workflows` CI
- Voice ordering or multi-user group orders
