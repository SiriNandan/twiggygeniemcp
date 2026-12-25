# Twiggy Genie — System Architecture

## 1. High-Level Topology

Twiggy Genie is an AI-native food commerce platform designed around a single core invariant: **both external MCP assistants (Claude Desktop, Cursor, ChatGPT, Gemini, MCP Inspector) and Twiggy's own Genie Web App execute through the exact same Streamable HTTP MCP Server (`/mcp`) and deterministic backend guardrails.**

```mermaid
flowchart TD
    ExtMCP["External MCP Clients<br/>(Claude / Cursor / MCP Inspector)"] -->|Streamable HTTP /mcp + Bearer JWT| MCP["Twiggy MCP Server<br/>(Stateless Streamable HTTP · 8 Typed Tools)"]
    WebUI["Genie Web App<br/>(Next.js 15 + Tailwind)"] -->|REST + SSE /api/* + Bearer JWT| API["FastAPI Commerce & Agent Layer<br/>(Central CommerceError + Rate Limiter)"]
    API -->|LangGraph · 60s Turn Cap| Agent["Genie Agent Runtime<br/>(Payload Compaction + Strict Confirmation Gate)"]
    Agent -->|Gemini 3.5 Flash-Lite + FallbackChatModel| LLM["Multi-Provider LLM Adapter<br/>(ms/s Retry Backoff · >15s/RPD Fast Exit)"]
    Agent -->|Official MCP Client + User JWT| MCP
    MCP --> Guardrails["Deterministic Guardrail Engine<br/>(Allergens · Diet/Jain · max_total · >Rs.2000 · Sanitizer)"]
    API --> Guardrails
    Guardrails --> DB[("PostgreSQL (Supabase Pooler) / SQLite")]
```

---

## 2. Deployment & Low-Cost Concurrency Design

| Layer | Hosting | Cost / Concurrency Strategy |
|---|---|---|
| **Database** | **Supabase PostgreSQL** (SQLite locally) | Connected via `asyncpg` + SQLAlchemy 2 Async using Supabase's **Transaction Pooler** (`statement_cache_size=0`, `pool_size=5`, `max_overflow=10`). DB sessions are never held open during LLM/MCP network calls, allowing concurrent streaming users within free-tier connection limits. |
| **Backend + MCP + Agent** | **Render (Single Web Service)** | Unified async ASGI process serving `/api/*` and `/mcp` (`stateless_http=True`). Eliminates inter-service cold-start cascades on Render's free tier while preserving strict modular boundaries (`api`, `mcp_server`, `agent`, `services`, `guardrails`). |
| **Frontend** | **Vercel / AWS Amplify** | Next.js 15 App Router streaming SSE directly from the backend (`/api/chat/stream` and `/api/orders/{id}/events`). |
| **LLM & Failover** | **Gemini 3.5 Flash-Lite (`google-genai`) + Optional Fallback** | Supports `gemini_api`, `vertex_ai`, `groq`, and `openrouter` with `ms`/`s` retry-delay parsing, jittered `429`/`503` backoff, `>15s` or daily-quota fast exit, `FallbackChatModel` failover, `60s` per-turn deadline, and LLM payload compaction (`<=5` kitchens, `<=20` menu dishes). |

---

## 3. Agent Turn & Strict Confirmation Workflow

```mermaid
stateDiagram-v2
    [*] --> LoadSession: POST /api/chat or /api/chat/stream
    LoadSession --> HydrateState: Load last 16 msgs + check adjacent-turn preview + detect failed-turn retry
    HydrateState --> AgentNode: Build compact hardened prompt + discover 8 typed MCP tools

    AgentNode --> EndTurn: No tool_calls OR iterations >= 8
    AgentNode --> ToolsNode: Pending tool_calls (within 60s turn deadline)

    ToolsNode --> BlockPlaceOrder: tool == place_order AND NOT (adjacent_preview AND is_clear_order_confirmation AND NOT cart_mutated)
    ToolsNode --> DedupeRetryAdd: tool == add_to_cart AND exact repeat of failed turn (set_quantity=true)
    ToolsNode --> InvokeMCP: Validated MCP tool call (pins preview confirmation_id on place_order)

    BlockPlaceOrder --> AgentNode: Return TURN_GATE_BLOCKED
    DedupeRetryAdd --> InvokeMCP: Call /mcp with User Bearer JWT
    InvokeMCP --> AgentNode: Emit full trace to UI + send compacted result to LLM

    EndTurn --> SaveAndStream: Stream 48-char SSE chunks + persist ChatMessage + emit usage
    SaveAndStream --> [*]
```

---

## 4. Database Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS ||--o| CARTS : "1:1 active cart (unique user_id)"
    USERS ||--o{ ORDER_CONFIRMATIONS : "generates"
    USERS ||--o{ ORDERS : "places"
    USERS ||--o{ CHAT_SESSIONS : "owns"

    RESTAURANTS ||--o{ DISHES : "1:N menu (25/rest)"
    RESTAURANTS ||--o{ CARTS : "referenced by"
    RESTAURANTS ||--o{ ORDERS : "fulfills"

    CARTS ||--o{ CART_ITEMS : "1:N line items"
    DISHES ||--o{ CART_ITEMS : "referenced in"

    CARTS ||--o{ ORDER_CONFIRMATIONS : "version-bound snapshot"
    ORDER_CONFIRMATIONS ||--o| ORDERS : "1:1 single-use redemption"

    ORDERS ||--o{ ORDER_ITEMS : "1:N historical price snapshot"
    DISHES ||--o{ ORDER_ITEMS : "copied at purchase time"

    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : "1:N transcript"
```

---

## 5. Deterministic Guardrails & Backend Contracts

LLMs are probabilistic and never trusted as the sole enforcement boundary. Every safety and transactional rule runs in Python/SQL inside `backend/app/guardrails/`, `backend/app/services/`, and `backend/app/agent/graph.py`:

1. **Allergen Normalization & 7-Group Dish-Name Fallback (`guardrails/allergens.py`)**:
   - Normalizes plural/synonym inputs (`"peanuts" -> "peanut"`, `"tree nuts" -> "tree_nut"`, `"prawns" -> "shellfish"`, `"milk" -> "dairy"`, `"naan" -> "gluten"`).
   - Verified across all 3,000 dataset dishes (`2,125` explicitly tagged, `875` safe plain dishes with `allergens: []`, `0` untagged allergen-named dishes) and backed up by word-boundary regexes across all 7 canonical allergen classes.
2. **Dietary & Jain Matrix (`guardrails/diet.py`)**:
   - Enforces `veg`, `jain` (`veg_type == "veg"` AND `jain_friendly == True`), `eggetarian`, and `nonveg` across search, menu, cart, preview, and order placement.
3. **Spice Phrase Parsing, All-In `max_total` Budget & Empty-Search Reasons (`services/catalog_service.py`)**:
   - Extracts taste/negation phrases before text matching (`"not very spicy"` -> `max_spice=2`; `"very spicy"` -> `min_spice=4`; `"spicy"`/`"teekha"` -> `min_spice=3`; protects `"hot coffee"`/`"hot tea"`/`"hot soup"`).
   - Enforces `max_total` against `subtotal + 5% GST + Rs. 29 delivery` (free `>= Rs. 500`) in both `search_restaurants` and `get_menu`, and returns `empty_reason` + safe `suggestion` (never advising relaxing diet/allergens) when 0 results match.
4. **Closed Restaurant Protection (`guardrails/validator.py`)**:
   - Rejects any cart addition, preview, or order placement when `restaurant.is_open == False` (`RESTAURANT_CLOSED`).
5. **Typed MCP Contracts & Error Shape (`mcp_server/server.py`, `schemas/`)**:
   - All 8 MCP tools expose concrete Pydantic v2 `outputSchema` models and return domain errors as `CallToolResult(is_error=True, structured_content={"error": code, "message": message})`.
6. **Atomic Confirmation-ID State Machine & Strict Chat Confirmation Gate (`services/order_service.py`, `agent/graph.py`)**:
   - `preview_order` snapshots the cart and generates a single-use `conf_<token>` bound to `(user_id, cart_id, cart.version)` with a 10-minute TTL; any cart edit increments `cart.version` (`CONFIRMATION_INVALIDATED`), and concurrent redemptions use atomic `UPDATE ... WHERE used_at IS NULL` (`CONFIRMATION_ALREADY_USED`).
   - In Genie Chat, `place_order` is allowed **only** when the **immediately preceding `assistant` turn** showed an active preview, no cart edit occurred this turn, and `is_clear_order_confirmation(message)` confirms an unambiguous yes (`"yes"`, `"confirm"`, `"haan"`) without negations (`"no"`, `"wait"`) or conditional edits (`"yes but remove the naan"`), pinning the exact `confirmation_id` from that preview.
   - Orders above Rs. 2,000 require a dedicated second confirmation (`HIGH_VALUE_CONFIRMATION_REQUIRED` -> `high_value_confirmed=True`).
7. **Prompt-Injection Defense, Error Sanitization & Rate Limiting (`guardrails/sanitizer.py`, `agent/prompts.py`, `main.py`, `api/deps.py`)**:
   - Strips directive sentences from all 8 injected dataset restaurant descriptions; locks `delivery_address` strictly to `users.delivery_address`; hardens `prompts.py` against prompt-leak/off-topic requests while matching English/Hinglish style.
   - Centralizes `CommerceError` in `main.py`, sanitizes all chat/stream failures to `{code, message}` (never raw `str(exc)`), and enforces per-IP sliding-window rate limits across `/api/auth/register`, `/api/auth/login`, `/api/chat*`, and `/api/eval/token`.
8. **Canonical Delivery ETA (`services/eta.py`)**:
   - Great-circle Haversine distance `dist_km` with `travel_minutes = max(5, round(dist_km * 2.2))` (`2.2 min/km`, ~27.3 km/h effective urban speed, 5-minute floor).
   - Dish ETA = `prep_minutes + travel_minutes`; restaurant summary ETA = `min(eligible dish.prep_minutes) + travel_minutes`; cart/order ETA = `max(cart_item.prep_minutes) + travel_minutes`.

---

## 6. Key Trade-Offs & Known Limitations

- **Modular Monolith vs. Split Microservices:** Hosting `/api/*`, `/mcp`, and the LangGraph agent in one async ASGI service avoids free-tier cold-start cascades and extra network hops while keeping the agent strictly decoupled through `MCPToolBridge` (`httpx2.ASGITransport` over JSON-RPC `/mcp`).
- **External MCP Confirmation Boundary:** The MCP server guarantees that `place_order` cannot succeed without an unexpired, unredeemed, cart-version-valid `confirmation_id` from `preview_order` (plus `high_value_confirmed=True` above Rs. 2,000). However, for third-party MCP hosts calling `/mcp` directly, the server cannot see the external chat UI transcript—so an external host's model could invoke `preview_order` and then `place_order` sequentially without waiting for a human reply unless the external host enforces tool-confirmation UX on its side.
- **In-Memory Sliding-Window Rate Limiter:** `SlidingWindowRateLimiter` is per-process, which fits single-instance Render deployment cleanly with zero Redis dependency; multi-replica horizontal deployments would move rate-limit counters to Redis.
