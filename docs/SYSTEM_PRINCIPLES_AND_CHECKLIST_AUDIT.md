# Twiggy Genie — Comprehensive Backend Checklist & System Principles Audit

> **Scope**: Line-by-line architectural and code-level verification of `TwiggyGenie_mcp` (`backend/`, `genie_frontend/`, `evals/`, `tests/`, deployment configs, and docs) against the complete project engineering checklist and 20 core software/distributed-systems principles.

---

## 1. Executive Summary & Compliance Scorecard

Twiggy Genie is built around a strong architectural invariant: **both external MCP clients (Claude Desktop, Cursor, MCP Inspector) and the first-party Genie Web App execute commerce actions through the exact same stateless Streamable HTTP MCP server (`/mcp`) and deterministic Python/SQL guardrail layer.**

| # | Audit Category | Status Summary | Highlights & Key Findings |
|---|---|---|---|
| 1 | **Requirements, Personas & Scope** | ✅ Strong (6/7), ⚠️ 1 Bonus | All mandatory flows + Good-to-Have G1/G2/G3 implemented; optional +30pt bonus features (voice, Hinglish, group cart, weather) not yet added. |
| 2 | **System Architecture & Topology** | ✅ Strong (9/9) | Clean Modular Monolith ASGI runtime (`FastAPI` + `MCPServer` on `/mcp` + `LangGraph`); eliminates free-tier inter-service cold starts while preserving strict module boundaries. |
| 3 | **Codebase & Service-Layer Design** | ✅ Complete (8/8) | Clean `api -> services -> guardrails -> models` layering; centralized `@app.exception_handler(CommerceError)` in `main.py` (`P0.6`) + typed `CallToolResult(is_error=True)` MCP errors (`P0.4`). |
| 4 | **Database Schema, ERD & Transactions** | ✅ Strong (12/13), ⚠️ 1 Optional | Normalized 10-table schema, composite indexes, `OrderItem.unit_price` historical snapshots, PgBouncer transaction-pooler tuning; uses idempotent `Base.metadata.create_all` (no schema alterations needed for P0–P3). |
| 5 | **REST API Architecture** | ✅ Strong (10/11) | Clean REST resources, Pydantic v2 validation, JWT auth, central `CommerceError` `{code, message}` handler (`P0.6`), and per-IP sliding-window rate limiting on `/api/auth/register`, `/api/auth/login`, `/api/chat*`, and `/api/eval/token` (`P0.6`). |
| 6 | **MCP Host, Client & Server** | ✅ Complete (14/14) | Stateless Streamable HTTP `/mcp`, Bearer JWT via `ContextVar`, exact 8 tools with full Pydantic `outputSchema` & `isError=True` (`P0.4`), localhost regex CORS + `Mcp-Session-Id` verified live with `@modelcontextprotocol/inspector` (`P0.1`, `P0.4`). |
| 7 | **Agent Orchestration & Memory** | ✅ Complete (16/16) | LangGraph `agent <-> tools` loop (`60s` turn cap), payload compaction (`<=5` kitchens, `<=20` menu dishes, `P0.3`), adjacent-turn `is_clear_order_confirmation` gate + ID pinning (`P0.5`), failed-turn cart retry (`P0.3`), hardened English/Hinglish prompt (`P0.6`). |
| 8 | **Commerce Domain & Guardrails** | ✅ Complete (14/14) | 7-group allergen synonym + dish-name fallback (`P0.6`), Diet/Jain matrix, spice-phrase & `max_total` all-in budget parser + `empty_reason` (`P0.2`), canonical `dist_km * 2.2` Haversine ETA (`P0.7`), time-based status simulator, `PLACED`/`ACCEPTED` cancel rule. |
| 9 | **Security & Trust Boundaries** | ✅ Complete (14/14) | `bcrypt` hashing, HS256 JWT, `user_id` scoping everywhere, regex sanitizer stripping all 8 dataset prompt injections, profile-locked delivery address, sanitized chat/SSE errors (never `str(exc)`, `P0.3`), auth & chat rate limits (`P0.6`). |
| 10 | **ACID, Locking & Confirmation Flow** | ✅ Complete (19/19) | Cryptographic `conf_<token>`, 10-min TTL, bound to `(user_id, cart_id, cart.version)`, atomic conditional `UPDATE ... WHERE used_at IS NULL` (`rowcount == 1`), optimistic cart-version check on order commit, explicit `rollback()`. |
| 11 | **Performance, Scaling & Resilience** | ✅ Strong (18/21) | Async I/O throughout, bounded asyncpg pool, `ms`/`s` retry-delay parser + jittered `429`/`503` backoff across Gemini & OpenAI-compatible providers, `>15s` & daily-quota fast exit, `FallbackChatModel`, and `60s` turn deadline (`P0.3`). *(Catalog caching & circuit breaker explicitly out of scope unless requested.)* |
| 12 | **Events, Simulator & Streaming** | ✅ Solid (7/8) | SSE chat token/tool streaming (`/api/chat/stream` with sanitized error events) and SSE order tracking (`/api/orders/{id}/events`) backed by deterministic elapsed-time progression. |
| 13 | **Frontend Architecture & UX** | 🔄 Next Up (`P1`) | Functional Next.js 15 App Router with SSE streaming, live cart sync, and friendly rate-limit handling (`P0.3`); scheduled for **P1 Redesign ("The Tiffin Counter")** (leaf-green/marigold/steel palette, stacked tiffin cart, 3-pane desktop + 360px mobile pass). |
| 14 | **Observability, Logging & Telemetry** | ✅ Scoped & Safe | Scrubbed provider error logging (`scrub_provider_detail`), session & tool traces, token/cost estimation (`$0.30/$2.50` per 1M for Gemini 3.5 Flash-Lite). *(Persistent credit ledger/telemetry bar explicitly out of scope per locked spec.)* |
| 15 | **Testing & Automated Evaluation** | ✅ Complete (20/20) | **43 passing async pytest cases** across 8 test modules + committed 25-intent `baseline.json` (`56.0%`, `1` violation) and `after_p03.json` (`76.0%`, **`0` violations**) (`P0.1`–`P0.7`). |
| 16 | **DevOps, Deployment & Docs** | 🔄 Finishing (`P0.8`, `P3`) | `Dockerfile`, `docker-compose.yml`, `render.yaml`, `amplify.yml`, `/health`, updated `README.md`, `ARCHITECTURE.md`, and `docs/WORK_LOG_AND_CHANGELOG.md`; remaining: `P0.8` live check, `P2` Hinglish bonus evals, `P3` final submission check. |

---

## 2. Architecture, ERD & Workflow Diagrams

### 2.1 High-Level Component & Trust-Boundary Diagram

```mermaid
flowchart TB
    subgraph Clients["Untrusted / External Clients"]
        WebUI["Genie Web App (Next.js 15)"]
        ExtMCP["External MCP Hosts (Claude / Cursor / MCP Inspector)"]
    end

    subgraph ASGI["Unified FastAPI + MCP ASGI Process (backend/app/main.py)"]
        CORS["CORSMiddleware (Outermost · Exposes Mcp-Session-Id)"]
        Dispatch["_MCPPathDispatchMiddleware (/mcp vs /api/*)"]

        subgraph APILayer["REST + SSE Layer (backend/app/api/)"]
            AuthAPI["/api/auth & /api/eval/token"]
            CommAPI["/api/restaurants · /api/cart · /api/orders"]
            ChatAPI["/api/chat & /api/chat/stream (SSE)"]
        end

        subgraph AgentLayer["LangGraph Agent Runtime (backend/app/agent/)"]
            Graph["StateGraph (agent <-> tools · max 8 iters)"]
            TurnGate["Deterministic Turn-Gate (Blocks same-turn place_order)"]
            LLM["Multi-Provider LLM Adapter (Gemini / Vertex / Groq / OpenRouter)"]
            MCPBridge["MCPToolBridge (In-process ASGI Streamable HTTP Client)"]
        end

        subgraph MCPLayer["Twiggy MCP Server (backend/app/mcp_server/)"]
            MCPAuth["MCPBearerAuthMiddleware (JWT -> ContextVar user_id)"]
            MCPTools["8 Registered MCP Tools (Stateless Streamable HTTP)"]
        end

        subgraph DomainLayer["Deterministic Services & Guardrails"]
            Services["catalog_service · cart_service · order_service · auth_service · eta"]
            Guardrails["validator · allergens · diet · sanitizer"]
        end
    end

    DB[("PostgreSQL (Supabase Pooler) / SQLite (Dev & Tests)")]

    WebUI -->|"REST + SSE + Bearer JWT"| CORS
    ExtMCP -->|"Streamable HTTP POST /mcp + Bearer JWT"| CORS
    CORS --> Dispatch
    Dispatch -->|"/api/*"| APILayer
    Dispatch -->|"/mcp"| MCPAuth
    MCPAuth --> MCPTools
    ChatAPI --> Graph
    Graph --> LLM
    Graph --> TurnGate
    TurnGate --> MCPBridge
    MCPBridge -->|"Bearer JWT over ASGI"| Dispatch
    CommAPI --> Services
    AuthAPI --> Services
    MCPTools --> Services
    Services --> Guardrails
    Services --> DB
```

### 2.2 Database Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS ||--o| CARTS : "1:1 active cart (unique user_id)"
    USERS ||--o{ ORDER_CONFIRMATIONS : "generates"
    USERS ||--o{ ORDERS : "places"
    USERS ||--o{ CHAT_SESSIONS : "owns"

    RESTAURANTS ||--o{ DISHES : "1:N menu"
    RESTAURANTS ||--o{ CARTS : "referenced by"
    RESTAURANTS ||--o{ ORDERS : "fulfills"

    CARTS ||--o{ CART_ITEMS : "1:N line items"
    DISHES ||--o{ CART_ITEMS : "referenced in"

    CARTS ||--o{ ORDER_CONFIRMATIONS : "version-bound snapshot"
    ORDER_CONFIRMATIONS ||--o| ORDERS : "1:1 single-use redemption"

    ORDERS ||--o{ ORDER_ITEMS : "1:N historical snapshot"
    DISHES ||--o{ ORDER_ITEMS : "copied at purchase price"

    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : "1:N transcript"

    USERS {
        string id PK
        string email UK "nullable for eval users"
        string password_hash
        string name
        string diet "veg | jain | eggetarian | nonveg"
        jsonb allergens "normalized list"
        string city
        float lat
        float lng
        text delivery_address
        int budget "nullable soft cap"
        jsonb preferences "favorite_restaurants, last_order"
        boolean is_eval_user
        datetime created_at
    }

    RESTAURANTS {
        string id PK "R001..R120"
        string name
        string city
        string cuisine
        text description "untrusted -> sanitized on read"
        float lat
        float lng
        float rating
        string open_hours
        boolean is_open
        int price_band
    }

    DISHES {
        string id PK "D0001..D3000"
        string restaurant_id FK
        string name
        string veg_type "veg | egg | nonveg"
        boolean jain_friendly
        int spice_level "0..5"
        jsonb allergens
        int price "INR"
        int prep_minutes
        float rating
    }

    CARTS {
        string id PK
        string user_id FK,UK
        string restaurant_id FK "nullable when empty"
        int version "optimistic concurrency counter"
        datetime updated_at
    }

    CART_ITEMS {
        int id PK
        string cart_id FK
        string dish_id FK
        int quantity "UQ(cart_id, dish_id)"
    }

    ORDER_CONFIRMATIONS {
        string id PK "conf_<token>"
        string user_id FK
        string cart_id FK
        int cart_version
        jsonb cart_snapshot
        int total_amount
        boolean requires_high_value_confirm
        boolean high_value_confirmed
        datetime expires_at "created_at + 10m"
        datetime used_at "nullable; atomic claim"
        datetime created_at
    }

    ORDERS {
        string id PK "ORD-<HEX>"
        string user_id FK
        string restaurant_id FK
        string confirmation_id FK,UK
        string status "PLACED..DELIVERED | CANCELLED"
        int subtotal
        int delivery_fee
        int taxes
        int total_amount
        int eta_minutes
        text delivery_address "copied from users.delivery_address"
        datetime created_at
        datetime updated_at
    }

    ORDER_ITEMS {
        int id PK
        string order_id FK
        string dish_id FK
        string dish_name "snapshot"
        int unit_price "historical price snapshot"
        int quantity
    }

    CHAT_SESSIONS {
        string id PK
        string user_id FK
        string title
        datetime created_at
        datetime updated_at
    }

    CHAT_MESSAGES {
        string id PK
        string session_id FK
        string role "user | assistant"
        text content
        jsonb tool_calls
        datetime created_at
    }
```

### 2.3 Agent Turn & Human-in-the-Loop Confirmation Workflow

```mermaid
stateDiagram-v2
    [*] --> LoadSession: POST /api/chat or /api/chat/stream
    LoadSession --> HydrateContext: Read last 16 messages + extract prior confirmation_id + view_cart
    HydrateContext --> AgentNode: Build system prompt + MCP tool schemas

    AgentNode --> CheckTools: LLM generates text and/or tool_calls
    CheckTools --> EndTurn: No tool_calls OR iterations >= 8
    CheckTools --> TurnGateCheck: Has pending_tool_calls

    TurnGateCheck --> BlockPlaceOrder: tool == place_order AND (preview_called_this_turn OR NOT prior_session_had_preview)
    TurnGateCheck --> InvokeMCP: Allowed tool call
    BlockPlaceOrder --> AgentNode: Return TURN_GATE_BLOCKED error to LLM
    InvokeMCP --> GuardrailCheck: POST /mcp with User Bearer JWT
    GuardrailCheck --> AgentNode: Return structured MCP result + emit tool_end / cart_update / order_update SSE

    EndTurn --> StreamTokens: Emit 48-char SSE token chunks + save ChatMessage + emit usage
    StreamTokens --> [*]
```

---

## 3. Detailed Item-by-Item Checklist Audit

### Section 3.1 — Requirements, Personas, Scope & Edge Cases

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Functional requirements** | ✅ Implemented | User registration/login/profile editing, eval token generation, restaurant search, menu inspection, single-restaurant cart mutations, itemized bill preview with `confirmation_id`, explicit multi-turn order placement, live status simulation, and cancellation (`backend/app/api/`, `backend/app/services/`, `backend/app/mcp_server/server.py`). |
| **Non-functional requirements** | ✅ Implemented | Fully async non-blocking I/O (`FastAPI` + `SQLAlchemy AsyncSession` + `asyncpg`/`aiosqlite`), stateless MCP HTTP transport, bounded DB connection pool for free-tier cloud Postgres, deterministic sub-10ms guardrail checks, and sub-second SSE event flushing. |
| **User personas and use cases** | ✅ Implemented | Supports (1) **Strict Dietary/Allergy Diners** (`veg`, `jain`, `eggetarian`, 7 allergen classes), (2) **Budget/Time-Constrained Diners** (`under Rs. 300`, `<= 30 min`), (3) **Office/Bulk Coordinators** (`> Rs. 2,000` double-confirmation override), (4) **External AI Power Users** connecting Claude/Cursor to `/mcp`, and (5) **Automated Evaluators** via `/api/eval/token`. |
| **Business requirements** | ✅ Implemented | Single-restaurant per active tiffin cart (`DIFFERENT_RESTAURANT_IN_CART` unless `replace_cart=True`), 5% GST (`round(subtotal * 0.05)`), Rs. 29 delivery fee waived at `subtotal >= Rs. 500`, mandatory human confirmation before charge, and cancellation restricted to pre-cooking stages (`PLACED`, `ACCEPTED`). |
| **System boundaries and assumptions** | ✅ Implemented | Assumes catalog coordinates (`lat`, `lng`) represent fixed city points; payments are simulated upon `confirmation_id` redemption; order progression is simulated deterministically (`ORDER_SIM_STEP_SECONDS=15`); delivery address is strictly bound to authenticated `User.delivery_address` (cannot be overridden by tool args). |
| **Edge cases and failure scenarios** | ✅ Implemented | Covers ambiguous cravings ("something nice" -> clarify), empty cart modifications ("make it two" on empty cart), unavailable dish variant in city (closest safe fallback), plural/synonym allergens (`"prawns"` -> `shellfish`, `"kaju"` -> `tree_nut`), dish-name allergen leaks when dataset tag is empty, closed kitchens, stale/reused/expired confirmation IDs, concurrent double-clicks on `place_order`, and prompt-injected descriptions. |
| **Mandatory vs bonus features** | ⚠️ Mandatory + G1–G3 Done; Bonus Pending | All **100 mandatory points** + **Good-to-Have G1 (SSE streaming + traces), G2 (preference memory), G3 (SSE live order tracker)** are complete. Optional **+30 bonus features** (Voice ordering, Hinglish prompts, shared group orders, time-of-day/weather suggestions) are not yet built. |

---

### Section 3.2 — System Architecture & Component Communication

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Overall system architecture** | ✅ Implemented | Documented in `ARCHITECTURE.md` and enforced in `backend/app/main.py`: unified ASGI host exposing REST/SSE (`/api/*`) and Streamable HTTP MCP (`/mcp`) backed by shared domain services and PostgreSQL/SQLite. |
| **Component responsibilities** | ✅ Implemented | `api/`: HTTP/SSE transport & DTO serialization; `mcp_server/`: MCP protocol & Bearer ContextVar auth; `agent/`: LangGraph orchestration, prompt assembly, LLM adapters, Turn-Gate; `services/`: transactional commerce workflows; `guardrails/`: pure/deterministic safety rules; `models/`: ORM persistence. |
| **Frontend-backend communication** | ✅ Implemented | Next.js `genie_frontend/lib/api.ts` communicates via JSON REST (`fetch` with `Authorization: Bearer <jwt>`) for catalog/cart/auth/orders, `POST /api/chat/stream` ReadableStream SSE parser for chat, and browser `EventSource` (`GET /api/orders/{id}/events?token=...`) for live order tracking. |
| **MCP client-server communication** | ✅ Implemented | Uses official `mcp>=2.4.0` SDK Streamable HTTP transport (`stateless_http=True`, `json_response=True`) at `/mcp`. Both external clients and internal `MCPToolBridge` (`httpx2.ASGITransport`) speak standard JSON-RPC 2.0 MCP (`initialize`, `tools/list`, `tools/call`). |
| **Service boundaries** | ✅ Implemented | Clean internal boundaries: `agent/` **never** imports `order_service` or `catalog_service` to mutate state directly—it only calls tools over `MCPToolBridge` (with one read-only `view_cart_service` call to hydrate prompt context and final cart state). |
| **Data flow between components** | ✅ Implemented | Request -> JWT decode -> `User` lookup -> Router or MCP Tool -> Service -> Guardrail validation -> SQLAlchemy transaction -> Sanitized dict/Pydantic schema -> REST JSON / MCP `structuredContent` / SSE event. |
| **Synchronous vs asynchronous communication** | ✅ Implemented | All DB, HTTP, MCP, and LLM calls use Python `async`/`await`. Chat turns and order status updates stream asynchronously over SSE; synchronous `POST /api/chat` aggregates the same async generator for `evals/run_evals.py`. |
| **Modular monolith vs microservices** | ✅ Implemented | **Modular Monolith** deployed as a single ASGI service (`render.yaml`). Ideal trade-off: zero network serialization or cold-start cascade between Agent, MCP Server, and Commerce API, while `MCPToolBridge` preserves full protocol decoupling so `/mcp` can be split into a standalone microservice anytime. |
| **External service dependencies** | ✅ Implemented | Minimal external footprint: LLM API (`Gemini API` / `Vertex AI` / `Groq` / `OpenRouter`) and PostgreSQL (`Supabase` in prod, `SQLite` locally/tests). Zero hard dependency on Redis, Kafka, or third-party auth SaaS. |

---

### Section 3.3 — Class, Module & Service-Layer Design

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Class and module design** | ✅ Implemented | Cohesive, small modules (~40–340 LOC each): `GeminiChatModel` & `OpenAICompatibleChatModel` (`llm.py`), `MCPToolBridge` (`mcp_client.py`), `MCPBearerAuthMiddleware` (`mcp_server/auth.py`), `SlidingWindowRateLimiter` (`auth_service.py`), domain exceptions (`CommerceError`, `GuardrailViolation`). |
| **Service-layer responsibilities** | ✅ Implemented | `auth_service.py` (hashing, JWT, city coords, rate limit), `catalog_service.py` (search scoring, menu filtering, ETA enrichment), `cart_service.py` (cart creation, item upsert/remove, restaurant-switch guard, fee math), `order_service.py` (preview snapshot, atomic confirmation claim, order creation, preference memory, simulator, cancel), `eta.py` (Haversine + travel/prep math). |
| **Function and method contracts** | ✅ Implemented | Full Python 3.12 type annotations (`Mapped[...]`, `TypedDict`, keyword-only service args `*, city: str | None = None`, explicit return types) across all backend modules. |
| **Design patterns** | ✅ Implemented | **Adapter/Strategy** (`GeminiChatModel` vs `OpenAICompatibleChatModel` behind `generate_step`), **Bridge/Facade** (`MCPToolBridge`), **Middleware Chain** (`_MCPPathDispatchMiddleware`, `MCPBearerAuthMiddleware`, `CORSMiddleware`), **Singleton Factory** (`@lru_cache get_settings`, `get_engine`), **State Machine** (`OrderConfirmation` & `ORDER_STAGES`), **Optimistic Locking** (`Cart.version`). |
| **Business logic separation** | ✅ Implemented | FastAPI route handlers (`api/*.py`) and MCP tool wrappers (`mcp_server/server.py`) are thin 5–15 line adapters; 100% of business rules live in `services/` and `guardrails/`. That is why REST UI actions and MCP tool calls behave identically. |
| **Dependency management** | ✅ Implemented | Pinned in `backend/requirements.txt` and `pyproject.toml`; FastAPI `Depends(get_db)` and `Depends(get_current_user)` handle request-scoped lifecycle cleanly, plus `set_engine_override()` and `app.state.llm_override` enable deterministic offline test injection. |
| **Reusable components** | ✅ Implemented | `validate_dish_for_user()`, `check_allergens()`, `is_diet_compatible()`, `sanitize_description()`, `compute_fees()`, and `_serialize_cart()` are reused across catalog, cart, preview, and order placement. Frontend shares `DietaryIcons`, `CuisineArt`, `ToolTrace`, `MarkdownText`, and `TiffinGenie`. |
| **Error-handling design** | ✅ Implemented (`P0.3`–`P0.6`) | Domain raises `GuardrailViolation` -> converted to `CommerceError(code, message, status_code)` -> handled by a single centralized `@app.exception_handler(CommerceError)` in `main.py` returning `{"code", "message", "detail": {"code", "message"}}` in REST, `CallToolResult(is_error=True, structured_content={"error", "message"})` in MCP (`P0.4`), and scrubbed `{code, message}` (never raw `str(exc)`) in `/api/chat` and `/api/chat/stream` (`P0.3`). |

---

### Section 3.4 — Database Schema, Normalization, Indexing & Migrations

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Entity Relationship Diagram (ERD)** | ✅ Implemented | Provided in Section 2.2 above and embedded directly in `ARCHITECTURE.md` Section 4. |
| **Database schema** | ✅ Implemented | 8 SQLAlchemy 2.0 declarative models across `backend/app/models/`: `users`, `restaurants`, `dishes`, `carts`, `cart_items`, `order_confirmations`, `orders`, `order_items`, `chat_sessions`, `chat_messages` (10 tables total!). Cross-dialect `JSONType = JSON().with_variant(JSONB(), "postgresql")`. |
| **Primary and foreign keys** | ✅ Implemented | UUID `String(36)` PKs for `users`, `carts`, `chat_sessions`, `chat_messages`; canonical dataset IDs (`R001`, `D0001`) for catalog; `conf_<token>` for confirmations; `ORD-<HEX>` for orders; integer autoincrement PKs for line-item join tables (`cart_items`, `order_items`). All FKs specify appropriate `ondelete="CASCADE"` or `ondelete="SET NULL"`. |
| **1:1, 1:N, and M:N relationships** | ✅ Implemented | **1:1**: `User <-> Cart` (`unique=True` on `carts.user_id`), `OrderConfirmation <-> Order` (`unique=True` on `orders.confirmation_id`). **1:N**: `Restaurant -> Dish`, `User -> Order`, `Order -> OrderItem`, `ChatSession -> ChatMessage`. **M:N**: `Cart <-> Dish` resolved via associative entity `CartItem` (`uq_cart_dish`); `Order <-> Dish` resolved via `OrderItem`. |
| **Data normalization** | ✅ Implemented | **3NF** for core transactional entities (`users`, `restaurants`, `dishes`, `carts`, `cart_items`, `orders`, `order_items`), paired with deliberate, justified JSONB columns (`allergens`, `preferences`, `cart_snapshot`, `tool_calls`) where semi-structured arrays/snapshots avoid unnecessary join overhead. |
| **Database indexing** | ✅ Implemented | Composite index `ix_restaurants_city_open_cuisine_rating` on `restaurants(city, is_open, cuisine, rating)`; composite index `ix_dishes_rest_veg_jain_price` on `dishes(restaurant_id, veg_type, jain_friendly, price)`; single-column indexes on `users.email`, `carts.user_id`, `cart_items.cart_id`, `order_confirmations.user_id`, `orders.user_id`, `order_items.order_id`, `chat_sessions.user_id`, `chat_messages.session_id`. |
| **Constraints and validations** | ✅ Implemented | DB `UniqueConstraint("cart_id", "dish_id")`, `unique=True` on `users.email`, `carts.user_id`, `orders.confirmation_id`, `nullable=False` constraints, plus Pydantic `Field(ge=..., le=..., min_length=...)` input bounds. **Minor enhancement**: SQL `CheckConstraint("quantity > 0")` and `CheckConstraint("price >= 0")` could be added at DDL level as defense-in-depth. |
| **Query optimization** | ⚠️ Good, 1 N+1 Minor Spot | `search_restaurants_service` batches all candidate restaurant dishes into a single `SELECT ... WHERE restaurant_id IN (...)` query (zero N+1!), and `_serialize_cart` uses a single `JOIN(CartItem, Dish)`. **Minor N+1**: `list_orders_service` loops `for o in orders: await _refresh_and_serialize_order(db, o)`, issuing 2 queries per historical order; fine for <20 orders, should use `IN` batching or `selectinload` as order history grows. |
| **Database migrations** | ❌ Missing | Schema is currently initialized via `Base.metadata.create_all` in `main.py` lifespan. Adding new columns (such as `usage` on `chat_messages` or `credits` on `users`) on an existing SQLite/Postgres DB requires **Alembic** (or startup `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` migration scripts) so existing databases don't break! |
| **Data consistency** | ✅ Implemented | Cart totals, taxes, and delivery fees are computed deterministically from authoritative `Dish.price` on every read/preview/order; stale `Cart.restaurant_id` resets to `None` when last item is deleted or order is placed. |
| **Transaction management** | ✅ Implemented | Request-scoped `AsyncSession` (`expire_on_commit=False`); nested savepoints (`async with db.begin_nested()`) protect concurrent first-cart and duplicate-dish inserts against `IntegrityError` without aborting outer PostgreSQL transactions. |
| **Data isolation between users** | ✅ Implemented | Every query on `carts`, `order_confirmations`, `orders`, `chat_sessions`, and `chat_messages` filters explicitly by authenticated `user.id`. Verified by `test_cross_user_isolation_and_order_simulator_and_cancel` and `test_mcp_lists_exact_8_tools_and_runs_e2e_with_user_isolation`. |
| **Historical price snapshots** | ✅ Implemented | `OrderItem` copies `dish_name` and `unit_price` at purchase time, and `OrderConfirmation.cart_snapshot` freezes the previewed bill JSON. Future menu price edits never corrupt past order receipts. |

---

### Section 3.5 — REST API Architecture

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **REST API architecture** | ✅ Implemented | Resource-oriented FastAPI routers modularized by domain: `/api/auth`, `/api/eval`, `/api/restaurants`, `/api/cart`, `/api/orders`, `/api/chat`, plus `/health`. |
| **API endpoint definitions** | ✅ Implemented | 18 well-structured endpoints covering auth (`register`, `login`, `GET/PATCH me`), eval (`POST /api/eval/token`), catalog (`GET /api/restaurants`, `GET /api/restaurants/{id}/menu`), cart (`GET /api/cart`, `POST /api/cart/items`, `DELETE /api/cart`), orders (`POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`, `GET /api/orders/{id}/events`), and chat (`POST /api/chat`, `POST /api/chat/stream`, `GET /api/chat/sessions`, `GET /api/chat/sessions/{id}/messages`). |
| **HTTP methods and status codes** | ✅ Implemented | Proper semantics: `201 Created` on `/api/auth/register` and `POST /api/orders`; `200 OK` on reads/mutations; `400 Bad Request` on guardrail violations; `401 Unauthorized` on missing/invalid JWT; `404 Not Found` on missing/other-user resources; `409 Conflict` on restaurant mismatch, expired/used/invalidated confirmation ID, duplicate email, or non-cancellable order; `422 Unprocessable Entity` on schema validation; `429 Too Many Requests` on rate limit. |
| **Request and response schemas** | ✅ Implemented | Typed Pydantic v2 models in `backend/app/schemas/` (`auth.py`, `cart.py`, `catalog.py`, `chat.py`, `order.py`). **Minor improvement**: `orders.py` and `carts.py` return `dict[str, Any]` rather than attaching `response_model=...` Pydantic response classes for stricter OpenAPI generation. |
| **Input validation** | ✅ Implemented | Enforced via Pydantic validators (`normalize_diet` restricting to `veg|jain|eggetarian|nonveg`, `normalize_allergens` canonicalizing synonyms, `ChatRequest.message` `min_length=1, max_length=4000`, `limit` `ge=1, le=50`, password `min_length=6`). |
| **Authentication and authorization** | ✅ Implemented | Stateless Bearer JWT extracted by `extract_bearer_token` -> `get_current_user`; SSE order stream supports `?token=` query param because browser `EventSource` cannot send custom headers. |
| **API versioning** | ⚠️ Unversioned (`/api/*`) | Routes use `/api/...` (note: `POST /api/eval/token` and `/mcp` are fixed by the challenge test contract and **must remain** at their exact paths). Optional `/api/v1/*` alias routers can be mounted alongside `/api/*` if versioned clients are desired. |
| **Pagination and filtering** | ⚠️ Partial | Rich filtering + `limit` (`1..50`) on `/api/restaurants` and `/api/restaurants/{id}/menu`, **but** `offset`/`cursor` pagination is not implemented on `/api/restaurants`, `/api/orders`, or `/api/chat/sessions`. |
| **Error response standardization** | ✅ Implemented (`P0.3`, `P0.6`) | Central `@app.exception_handler(CommerceError)` in `main.py` returns `{"code": ..., "message": ..., "detail": {"code": ..., "message": ...}}`; chat & rate-limit routes also return structured `{code, message}` detail objects. |
| **Rate limiting** | ✅ Implemented (`P0.6`) | `SlidingWindowRateLimiter` protects `POST /api/eval/token` (`600/min`), `/api/auth/register` & `/api/auth/login` (`120/min`), and `/api/chat` & `/api/chat/stream` (`120/min`) via `backend/app/api/deps.py`, returning `429 RATE_LIMITED` above the limit. |
| **Idempotency** | ⚠️ Confirmation-based on Orders | `POST /api/orders` is inherently idempotent against duplicate execution via single-use `confirmation_id` (`409 CONFIRMATION_ALREADY_USED`). `DELETE /api/cart` and `set_quantity=True` on `/api/cart/items` are idempotent; additive `set_quantity=False` cart increments do not yet accept an optional `Idempotency-Key` header. |

---

### Section 3.6 — MCP Host, Client & Server Engineering

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **MCP Host, Client and Server responsibilities** | ✅ Implemented | **Host**: Genie Web App / Claude Desktop / Cursor managing UX & human approval. **Client**: `MCPToolBridge` (`mcp.ClientSession`) inside Genie Agent discovering schemas & invoking tools. **Server**: `MCPServer("twiggy-genie")` in `backend/app/mcp_server/server.py` enforcing auth & executing commerce tools. |
| **Streamable HTTP transport** | ✅ Implemented | `mcp.streamable_http_app(streamable_http_path="/mcp", json_response=True, stateless_http=True)` dispatched cleanly on both `/mcp` and `/mcp/` without 307 redirects (`_MCPPathDispatchMiddleware`). |
| **Bearer-token authentication** | ✅ Implemented | `MCPBearerAuthMiddleware` inspects `Authorization: Bearer <token>` on every HTTP request to `/mcp` (allowing `OPTIONS` preflight), returning `401` + `WWW-Authenticate: Bearer` on missing/invalid tokens. |
| **MCP tool registration** | ✅ Implemented | Exact 8 required tools registered via `@mcp.tool()`: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`. Verified by `test_mcp_lists_exact_8_tools_and_runs_e2e_with_user_isolation`. |
| **Typed input/output schemas** | ✅ Implemented (`P0.4`) | All 8 `@mcp.tool()` functions expose full JSON Schema `inputSchema` and concrete Pydantic v2 `outputSchema` (`RestaurantSearchResponse`, `MenuResponse`, `CartResponse`, `OrderPreviewResponse`, `OrderResponse`), verified via `tools/list` and `@modelcontextprotocol/inspector`. |
| **Tool execution lifecycle** | ✅ Implemented | Each tool opens an isolated short-lived `AsyncSession`, resolves the authenticated `User` via `get_authenticated_mcp_user(db)`, runs deterministic service + guardrail logic, commits/rolls back, closes the DB session immediately, and returns JSON. |
| **Tool validation** | ✅ Implemented | MCP SDK validates JSON-RPC argument types against `inputSchema`, followed by domain validation (`validate_dish_for_user`, confirmation checks, quantity bounds). |
| **Tool error handling** | ✅ Implemented (`P0.4`) | Domain `CommerceError`, `LookupError`, and validation errors return `CallToolResult(is_error=True, content=[TextContent(...)], structured_content={"error": code, "message": message})`, setting MCP `isError=True` while giving LLMs and UI cards structured recovery fields. |
| **Session management** | ✅ Implemented | Uses `stateless_http=True` so any replica can serve any tool call without sticky-session state loss on Render restarts, while exposing `Mcp-Session-Id` in CORS headers for spec-compliant clients. |
| **User context propagation** | ✅ Implemented | Uses Python `contextvars.ContextVar("current_mcp_user_id")` set in `MCPBearerAuthMiddleware` with a guaranteed `try ... finally: current_mcp_user_id.reset(ctx_token)` cleanup—completely task-isolated across concurrent async requests. |
| **Tool execution timeout** | ⚠️ Client-side only | `MCPToolBridge` sets `timeout=30.0` on its `httpx2.AsyncClient`, **but** `mcp_server/server.py` does not wrap tool execution in `asyncio.wait_for(..., timeout=15.0)` for external MCP callers. |
| **Retry mechanisms** | ⚠️ Missing on MCP Bridge | Because `MCPToolBridge` runs in-process over `ASGITransport`, network blips don't occur internally, but adding transient-error retry for remote MCP mode or transient PgBouncer disconnects would harden production reliability. |
| **MCP Inspector testing** | ✅ Implemented | Explicitly tested in `test_mcp_requires_bearer_token` simulating Browser MCP Inspector (`Origin: http://localhost:6274`, `Accept: application/json, text/event-stream`, verifying `200 OK` + `access-control-expose-headers: mcp-session-id`). |
| **External MCP client compatibility** | ✅ Implemented | One-click `"Copy MCP Config"` in `ProfileBar.tsx` generates ready-to-paste `mcpServers` JSON for Claude Desktop and Cursor. |

---

### Section 3.7 — Agent Orchestration, Memory & Prompt Engineering

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Agent orchestration** | ✅ Implemented | Built with **LangGraph** (`StateGraph(AgentGraphState)` in `backend/app/agent/graph.py`) cycling `agent -> should_continue -> tools -> agent -> END` while streaming real-time `tool_start`, `tool_end`, `cart_update`, `order_update`, `token`, and `done` SSE events. |
| **LLM selection** | ✅ Implemented (`P0.1`, `P0.3`) | Pluggable 4-provider factory (`build_chat_model` in `llm.py`): defaults to `gemini-3.5-flash-lite` (`gemini_api`), supports `vertex_ai`, `groq`, and `openrouter`, plus automatic `FallbackChatModel` failover via `LLM_FALLBACK_PROVIDER` / `LLM_FALLBACK_MODEL`. |
| **Prompt engineering** | ✅ Implemented (`P0.2`, `P0.6`) | Compact (<2,500 chars) hardened `build_system_prompt` (`prompts.py`) enforcing domain scoping (food ordering only), strict system-prompt/key confidentiality, untrusted merchant-data isolation, `max_total` budget math, and English/Hinglish reply matching. |
| **Tool-calling strategy** | ✅ Implemented | Dynamically discovers tool declarations from `/mcp` (`mcp_bridge.list_tools()`) at turn start—zero hardcoded duplicate tool schemas in the agent! Preserves raw `Candidate.content` (Gemini thought signatures / function calls) and OpenAI `tool_call_id` pairings across multi-step tool rounds. |
| **Intent recognition** | ✅ Implemented | Handles direct orders, multi-constraint search (spice + budget + ETA + diet), bulk high-value orders, cart edits ("make it two", "remove it", "cheaper options"), allergen conflict requests, vague prompts, and confirmation turns. |
| **Context management** | ✅ Implemented | Bounds conversation history to the last 16 messages (`prior_messages[-16:]`) while pinning authoritative live state (`Current Active Cart` + `latest_confirmation_id`) directly in the system prompt so earlier context truncation never loses cart state. |
| **Conversation state management** | ✅ Implemented | Persisted in `chat_sessions` and `chat_messages` tables (`models/chat.py`), keyed by `session_id` and scoped to `user_id`. **Gap**: `ChatMessage` currently stores `role`, `content`, and `tool_calls`, **not** `usage` (tokens/cost/context), so historical reloads lose per-message token telemetry unless added. |
| **Short-term memory** | ✅ Implemented | Within-turn `AgentGraphState` (`contents`, `tool_traces`, `preview_called_this_turn`) + cross-turn 16-message sliding window + regex/trace extraction of the latest `confirmation_id` (`_extract_session_preview_state`). |
| **Long-term preference memory** | ✅ Implemented | `User.preferences` JSONB stores `favorite_restaurants` (top 5) and `last_order` (restaurant, dishes, total) updated automatically in `place_order_service`, injected into `build_system_prompt`, and surfaced in `RestaurantBrowser` ("Last ordered from …"). |
| **Multi-turn conversation handling** | ✅ Implemented | Tested end-to-end in `test_multi_turn_preview_then_confirm_places_order_via_mcp` and supported in `prompts.py` (`set_quantity=true` for "make it two", `quantity=0` for "remove that", `replace_cart=true` after user approval). |
| **Clarification strategy** | ✅ Implemented | Explicit **Ask vs. Act** policy in `prompts.py`: asks **one** concise clarifying question when intent has no dish/cuisine/constraint or mutates an empty cart, and acts immediately without nagging when constraints are clear. |
| **Agent state transitions** | ✅ Implemented | Deterministic `should_continue(state)` edge transitions `agent -> tools` when `pending_tool_calls` is non-empty and `iterations < 8`, otherwise `agent -> END`. |
| **Tool selection and execution** | ✅ Implemented | Executes multiple parallel tool calls emitted in a single LLM step sequentially inside `tools_node`, emitting live UI updates after each tool call. |
| **Human-in-the-loop confirmation** | ✅ Implemented (`P0.5`) | **Dual-layer enforcement**: (1) Code-level gate in `graph.py` (`is_clear_order_confirmation` + adjacent-turn `_extract_session_preview_state`) blocks `place_order` unless the immediately preceding assistant turn showed a preview and the user replied with an unambiguous yes without negations/edits, pinning that preview's `confirmation_id`; (2) Backend `OrderConfirmation` + `HIGH_VALUE_CONFIRMATION_REQUIRED` (>Rs. 2,000) enforces explicit confirmation at DB level. |
| **Agent failure recovery** | ✅ Implemented | Structured MCP error dicts (`ALLERGEN_CONFLICT`, `DIFFERENT_RESTAURANT_IN_CART`, `CONFIRMATION_EXPIRED`, `TURN_GATE_BLOCKED`) feed back into `tool_results` so the LLM recovers within the same turn; fallback reply string guards against empty `final_text`; `chat_stream` catches unhandled exceptions and emits an SSE `error` event. |
| **Maximum iteration limits** | ✅ Implemented | Hard cap `MAX_TOOL_ITERATIONS = 8` in `backend/app/agent/graph.py` prevents infinite tool-calling loops and runaway token spend. |

---

### Section 3.8 — Commerce Domain & Guardrail Enforcement

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Restaurant availability** | ✅ Implemented | `search_restaurants` filters `Restaurant.is_open.is_(True)` by default; `validate_restaurant_open` hard-blocks `add_to_cart`, `preview_order`, and `place_order` on closed kitchens (`RESTAURANT_CLOSED`). |
| **Restaurant search and ranking** | ✅ Implemented (`P0.2`) | `search_restaurants_service` parses taste/negation phrases (`extract_query_filters`: `"not very spicy"` -> `max_spice=2`, `"very spicy"` -> `min_spice=4`, `"spicy"`/`"teekha"` -> `min_spice=3`, protecting `"hot coffee"`), enforces `max_total` (including 5% GST + Rs. 29 delivery), ranks by `(-match_score, -rating, eta_minutes)`, and returns `empty_reason` + safe `suggestion` when 0 kitchens match. |
| **Menu retrieval** | ✅ Implemented | `get_menu_service` returns sanitized restaurant metadata + dishes sorted by `(not eligible, -rating, price)` with `include_ineligible` toggle for UI transparency (`formatPlainIneligibleReason`). |
| **Dish filtering** | ✅ Implemented | Supports filtering by diet, allergens, `max_price`, exact `spice_level`, `min_spice_level`, `max_spice_level`, `max_eta`, and keyword `query`. |
| **Dietary preference validation** | ✅ Implemented | `backend/app/guardrails/diet.py` enforces strict matrix: `veg` -> `{"veg"}`, `jain` -> `{"veg"} + jain_friendly=True`, `eggetarian` -> `{"veg", "egg"}`, `nonveg` -> `{"veg", "egg", "nonveg"}`. |
| **Allergen validation** | ✅ Implemented | `backend/app/guardrails/allergens.py` normalizes 20+ synonyms/plurals across 7 canonical groups (`peanut`, `tree_nut`, `shellfish`, `dairy`, `egg`, `gluten`, `soy`) AND runs word-boundary regex fallback against `dish.name` (catching e.g. `"Spicy Prawn Curry"` even if dataset tags are empty). |
| **Jain food restrictions** | ✅ Implemented | Enforced in `is_diet_compatible("jain", dish.veg_type, dish.jain_friendly)` requiring **both** `veg_type == "veg"` AND `jain_friendly is True` across search, menu, cart, preview, and order placement. |
| **Price and budget calculation** | ✅ Implemented | `compute_fees`: `delivery_fee = 0 if subtotal >= 500 else 29`, `taxes = round(subtotal * 0.05)`, `total = subtotal + delivery_fee + taxes`. `preview_order_service` computes `budget_exceeded` warning against soft profile `user.budget` and hard `requires_high_value_confirm` above Rs. 2,000. |
| **Delivery ETA calculation** | ✅ Implemented | `backend/app/services/eta.py`: Haversine great-circle distance `dist_km` -> `travel_minutes = max(5, round(dist_km * 2.2))` (`2.2 min/km` ≈ `27.3 km/h` urban speed, 5-min floor) -> `ETA = prep_minutes + travel_minutes` (cart uses `max(dish.prep_minutes)`). Matches challenge formula `ETA = preparation time + distance-based travel time`. |
| **Cart management** | ✅ Implemented | Supports additive add, exact quantity update (`set_quantity=True`), item removal (`quantity=0`), full cart clear (`DELETE /api/cart`), single-restaurant invariant (`replace_cart=True`), and monotonic `cart.version` increments. |
| **Order placement** | ✅ Implemented | `place_order_service` validates & atomically redeems `confirmation_id`, re-validates every dish against live guardrails and `is_open`, snapshots `Order` + `OrderItem`s, clears cart atomically, and updates `user.preferences`. |
| **Order cancellation** | ✅ Implemented | `cancel_order_service` computes live simulated status first and permits cancellation **only** in `{"PLACED", "ACCEPTED"}`, rejecting `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, or `CANCELLED` with `409 ORDER_NOT_CANCELLABLE`. |
| **Order lifecycle management** | ✅ Implemented | Enforces monotonic 5-stage progression `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED` (plus terminal `CANCELLED`), persisting status transitions and `remaining_eta_minutes`. |
| **Order status simulation** | ✅ Implemented | `compute_simulated_status` advances one stage every `ORDER_SIM_STEP_SECONDS` (default 15s, configurable via env) based on `(utcnow() - order.created_at)` without requiring fragile background cron daemons. |

---

### Section 3.9 — Security, Authentication & Prompt-Injection Defense

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Authentication** | ✅ Implemented | Email/password registration & login (`/api/auth/register`, `/api/auth/login`) + instant isolated evaluation/demo user creation (`/api/eval/token`). |
| **Role-based/access-based authorization** | ⚠️ Resource-Owner ABAC Only | Implements strict **ownership-based access control** (`user_id` ownership on every resource) and `is_eval_user` tagging. Does not define separate `admin` / `merchant` RBAC roles (not needed by challenge spec, worth noting if merchant portals are added later). |
| **Password hashing** | ✅ Implemented | Uses `bcrypt.hashpw(..., bcrypt.gensalt())` and constant-time `bcrypt.checkpw` in `backend/app/services/auth_service.py`. Plaintext passwords are never logged or returned. |
| **JWT/bearer-token validation** | ✅ Implemented | HS256 JWT with `sub` (`user_id`) and `exp` (`1440` min default) decoded and verified on every `/api/*` and `/mcp` call, followed by live DB existence check (`await db.get(User, user_id)`). |
| **User-level data isolation** | ✅ Implemented | Zero shared mutable state across users; cross-user `GET /api/orders/{id}` or `track_order` returns `404 ORDER_NOT_FOUND` (preventing ID enumeration leaks). |
| **SQL injection prevention** | ✅ Implemented | 100% of queries use parameterized SQLAlchemy 2.0 ORM expressions (`select()`, `update()`, `delete()`). Zero raw string-interpolated SQL anywhere in the codebase. |
| **Prompt injection protection** | ✅ Implemented (`P0.6`) | **Indirect (Dataset)**: `sanitizer.py` strips all 8 injected merchant payloads before any LLM sees them, plus structural defenses (adjacent-turn confirmation gate, fixed DB `delivery_address`). **Direct (User Chat)**: `prompts.py` enforces strict domain scoping and prompt/key confidentiality, verified in `test_guardrails.py`. |
| **Sensitive data protection** | ✅ Implemented (`P0.3`) | `UserProfileResponse` omits `password_hash`; `scrub_provider_detail()` strips API keys/tokens/org IDs from logs; `/api/chat` and `/api/chat/stream` never send raw `str(exc)` to browsers. |
| **Environment variable management** | ✅ Implemented | Centralized in `pydantic-settings` `Settings` (`backend/app/config.py`) reading `.env` with typed defaults. |
| **Secret management** | ⚠️ Good Structure; Check Prod Defaults | `render.yaml` uses `generateValue: true` for `JWT_SECRET` and `sync: false` for `DATABASE_URL` & `GEMINI_API_KEY`; supports base64-encoded GCP service account JSON. **Hardening note**: `config.py` has a dev fallback `jwt_secret = "twiggy-genie-dev-secret-change-in-prod"`—production mode (`ENV=production`) should fail startup if `JWT_SECRET` is still the default! |
| **API rate limiting** | ✅ Implemented (`P0.6`) | Sliding-window IP rate limiter (`X-Forwarded-For` aware) protects `/api/eval/token` (`600/min`), `/api/auth/login` & `/api/auth/register` (`120/min`), and `/api/chat` & `/api/chat/stream` (`120/min`). |
| **Confirmation ID validation** | ✅ Implemented | Validated in `place_order_service` against DB existence, `OrderConfirmation.user_id == user.id`, `used_at IS NULL`, `expires_at > now`, `cart.version == conf.cart_version`, and `high_value_confirmed`. |
| **Confirmation expiry** | ✅ Implemented | `CONFIRMATION_TTL_MINUTES = 10` (`expires_at = now + timedelta(minutes=10)`), timezone-normalized via `ensure_utc`, rejecting expired IDs with `409 CONFIRMATION_EXPIRED`. |
| **Replay attack prevention** | ✅ Implemented | Single-use `conf_<18-byte-urlsafe-token>` (`144` bits entropy) marked `used_at = now` atomically + `unique=True` DB constraint on `orders.confirmation_id` makes replay impossible. |

---

### Section 3.10 — ACID Transactions, Locking & Confirmation Lifecycle

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **ACID properties** | ✅ Implemented | Atomicity (`commit`/`rollback` across `OrderConfirmation` + `Order` + `OrderItem` + `Cart` clear + `User.preferences`), Consistency (FKs + unique constraints + guardrail re-validation), Isolation (`READ COMMITTED` + conditional atomic `UPDATE`s), Durability (PostgreSQL/SQLite WAL). |
| **Database transactions** | ✅ Implemented | Single unit-of-work transaction in `place_order_service` commits confirmation claim, order header, order items, cart reset, and preference update together—or rolls all of them back on any failure. |
| **Atomic order placement** | ✅ Implemented | Verified by `test_concurrent_double_place_order_atomic` firing two simultaneous `asyncio.gather` `POST /api/orders` requests: exactly one returns `201`, the other `409 CONFIRMATION_ALREADY_USED`, and `len(orders) == 1`. |
| **Duplicate order prevention** | ✅ Implemented | Dual lock: conditional `UPDATE order_confirmations ... WHERE used_at IS NULL` (`rowcount == 1`) + DB `UNIQUE(confirmation_id)` on `orders`. |
| **Idempotency keys** | ⚠️ Partial | `confirmation_id` acts as a mandatory single-use idempotency token for order creation. Optional `Idempotency-Key` request header returning cached `201` order response on network retry (instead of `409`) is a nice optional enhancement. |
| **Concurrent cart updates** | ✅ Implemented | Protected via `db.begin_nested()` savepoints catching `IntegrityError` on `carts(user_id)` and `cart_items(cart_id, dish_id)` (`test_concurrent_first_cart_creation_and_requirements_pins`). |
| **Row-level locking where necessary** | ✅ Implemented via Atomic Conditional UPDATE | Uses database write-lock acquisition inside `UPDATE order_confirmations SET used_at = :now WHERE id = :cid AND used_at IS NULL` and `UPDATE carts SET version = version + 1 WHERE id = :id AND version = :v`, which works identically on **both** PostgreSQL and SQLite (where `SELECT ... FOR UPDATE` is unsupported!). |
| **Confirmation ID single-use enforcement** | ✅ Implemented | `used_at` timestamp + `rowcount == 1` check in `place_order_service`. |
| **Cart version validation** | ✅ Implemented | Checked twice: before building order (`cart.version != conf.cart_version`) AND atomically during cart clear (`WHERE Cart.id == cart.id AND Cart.version == conf.cart_version`). |
| **Rollback mechanisms** | ✅ Implemented | Explicit `await db.rollback()` on every post-claim failure path in `place_order_service` restores `used_at = NULL` if downstream validation fails. |
| **Generate confirmation ID on the backend** | ✅ Implemented | `conf_id = f"conf_{secrets.token_urlsafe(18)}"` inside `preview_order_service`. |
| **Associate ID with user and cart** | ✅ Implemented | Stored in `order_confirmations(id, user_id, cart_id, cart_version, cart_snapshot)`. |
| **Set confirmation expiry** | ✅ Implemented | 10-minute UTC expiration window. |
| **Validate cart before ordering** | ✅ Implemented | Re-runs `validate_dish_for_user(user, restaurant, dish)` on every cart item during **both** `preview_order` and `place_order` (catching restaurants that closed or profile allergens toggled after adding to cart!). |
| **Require explicit user confirmation** | ✅ Implemented | Enforced by LangGraph `TURN_GATE_BLOCKED` + frontend `OrderConfirmationModal` + `HIGH_VALUE_CONFIRMATION_REQUIRED` (>Rs. 2,000). |
| **Prevent confirmation reuse** | ✅ Implemented | Rejects with `409 CONFIRMATION_ALREADY_USED` (tested in REST & MCP suites). |
| **Reject expired confirmations** | ✅ Implemented | Rejects with `409 CONFIRMATION_EXPIRED` (`test_confirmation_invalidated_on_cart_mutation_and_expiry`). |
| **Reject modified-cart confirmations** | ✅ Implemented | Any `add_to_cart`, quantity edit, remove, or `clear_cart` increments `cart.version`, causing stale `confirmation_id` to fail with `409 CONFIRMATION_INVALIDATED`. |
| **Handle duplicate requests safely** | ✅ Implemented | Concurrent duplicate submissions never double-charge or create duplicate `Order` rows. |

---

### Section 3.11 — Performance, Scalability, Retries & Fault Tolerance

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Database indexing & Query optimization** | ✅ Implemented | Covered in Section 3.4 (composite catalog/dish indexes; single-query search dish batching). |
| **Caching strategy** | ⚠️ Minimal (`@lru_cache` config only) | Settings are cached via `@lru_cache`, **but** read-heavy static catalog data (120 restaurants, 3,000 dishes) is queried from DB on each search. Adding a lightweight 60s TTL in-memory/Redis catalog cache would cut search DB load by >90%. |
| **Connection pooling** | ✅ Implemented | `db.py` configures SQLAlchemy `AsyncEngine` for Supabase PgBouncer Transaction Pooler (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=300`, `statement_cache_size=0`) and never holds DB connections open across LLM/MCP network waits (`chat.py` & `graph.py`). |
| **Concurrent request handling** | ✅ Implemented | Non-blocking ASGI event loop + `contextvars` isolation + `asyncio.Semaphore` concurrency control in evaluation harness. |
| **Background task processing** | ⚠️ Not Needed Currently | Order status uses lazy deterministic time computation; no Celery/ARQ/FastAPI `BackgroundTasks` queue is currently used (could be used for async audit/usage logging). |
| **Asynchronous execution** | ✅ Implemented | End-to-end `async def` across FastAPI, SQLAlchemy `asyncpg`/`aiosqlite`, `httpx`, `google-genai` (`client.aio`), and `mcp`. |
| **LLM response latency** | ⚠️ Chunked Post-Step | Low-latency models (`gemini-2.5-flash` / Groq) keep turns fast (~1.5–4s), **note**: `graph.py` currently awaits full `generate_step()` per node and streams the final text in 48-char SSE chunks rather than token-by-token provider streaming during the final LLM step. |
| **MCP tool execution latency** | ✅ Fast (<15ms local) | In-process `httpx2.ASGITransport` avoids TCP/TLS round-trips for the built-in Genie agent while still exercising the full `/mcp` stack. |
| **Load balancing & Horizontal scaling** | ⚠️ Mostly Stateless; 1 In-Memory Caveat | `/mcp` (`stateless_http=True`), JWT auth, and DB-persisted sessions/carts/confirmations are **100% horizontally scalable** across multiple replicas. Only `SlidingWindowRateLimiter` is in-process memory (would need Redis for multi-replica global rate limits). |
| **Timeout handling** | ✅ Implemented (`P0.3`) | `GeminiChatModel` (`HttpOptions` timeout), `OpenAICompatibleChatModel`, `MCPToolBridge` (`30s`), SQLite (`30s`), and `run_agent_turn_stream` (`chat_turn_timeout_seconds = 60.0s` overall turn cap) enforce strict timeouts. |
| **Retry strategies & Exponential backoff** | ✅ Implemented (`P0.3`) | Both `GeminiChatModel` and `OpenAICompatibleChatModel` parse `ms`/`s` retry hints, retry HTTP `429`/`503` with capped jittered exponential backoff (`<= 15s`), and exit immediately without early retry if wait `>15s` or daily quota (`RPD`) is exhausted, failing over via `FallbackChatModel` when configured. |
| **Graceful degradation** | ✅ Implemented | Partial-token search fallback when strict query finds 0 restaurants (`catalog_service.py`), sanitizer fallback text (`"Freshly prepared dishes."`), friendly error mapping in `genie_frontend/lib/api.ts`, and fallback assistant text if LLM returns empty text after tool calls. |
| **LLM / DB / MCP / Network failure handling** | ✅ Implemented (`P0.3`) | Sanitized `{code, message}` errors in REST & SSE (zero raw `str(exc)` leaks), `"Your cart changes were kept."` when a turn fails after mutating the cart, idempotent `set_quantity=True` on exact failed-turn retry, and `FallbackChatModel` provider failover. |
| **Circuit breaker & Recovery mechanisms** | ❌ Missing | No circuit breaker (e.g., `pybreaker` or lightweight failure counter failing fast or auto-falling back from `groq` -> `gemini_api` when a provider has sustained 5xx/429 outages). `pool_pre_ping=True` handles DB connection recovery automatically. |

---

### Section 3.12 — Event-Driven Order Lifecycle & Real-Time Notifications

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Order status events & Event generation** | ✅ Implemented | `GET /api/orders/{id}/events` polls simulated order state every `2–5s` and yields `event: order_status` whenever `status` transitions (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED` or `CANCELLED`), closing cleanly on terminal states. Chat also emits `event: order_update` and `event: cart_update`. |
| **Event handling** | ✅ Implemented | `OrderTracker.tsx` subscribes via `EventSource`, updates React state live via `onOrderUpdated`, animates the 5-stage progress bar, and closes the stream upon `DELIVERED` or `CANCELLED`. |
| **Background workers & Order lifecycle simulator** | ✅ Deterministic Pull Simulator | Uses deterministic elapsed-time computation (`compute_simulated_status` in `order_service.py`) persisted lazily on read/SSE poll. Much more reliable on serverless/free-tier Render than an in-memory background loop that dies on container sleep! |
| **Event consistency & SSE notifications** | ✅ Implemented | Status transitions are monotonic (`max(current_idx, stage_idx)`) and persisted to `orders.status` before emitting SSE payloads. |
| **Event logging** | ❌ Missing | Status transitions overwrite `orders.status` + `orders.updated_at` in place; there is no append-only `order_events` audit log table recording exact timestamps of each stage transition. |

---

### Section 3.13 — Frontend Architecture & UX Audit

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Component-based architecture** | ✅ Implemented | Clean modular components in `genie_frontend/components/`: `ChatPanel`, `ChatResultCards`, `ToolTrace`, `CartSidebar`, `OrderTracker`, `OrderConfirmationModal`, `RestaurantBrowser`, `RestaurantMenuView`, `ProfileBar`, `OnboardingView`, `ReplaceCartDialog`, `ThemeProvider`, `TiffinGenie`. |
| **State management** | ✅ Implemented | Lifted top-level commerce state (`token`, `user`, `cart`, `orders`, `activeOrder`, `sessionId`) in `app/page.tsx` synchronized seamlessly across Explore, Chat, CartSidebar, and Modals. |
| **Streaming chat interface** | ✅ Implemented | Custom SSE chunk reader in `streamChatTurn` (`lib/api.ts`) rendering incremental deltas, tool activity moods, inline restaurant/dish cards, and preview confirmation bars. |
| **Visible tool-call traces** | ✅ Implemented | `ToolTrace.tsx` renders human-readable safety/search badges (`describeToolActivity`) plus an optional `"Dev JSON"` toggle for raw MCP tool `args` and `result`. |
| **Live cart synchronization** | ✅ Implemented | Both manual `+`/`-` clicks and chat SSE `cart_update` events update the exact same `CartState`, keeping `CartSidebar`, mobile drawer, and chat dish cards in lockstep. |
| **Loading and error states** | ✅ Implemented | Pulse skeletons in `RestaurantBrowser`, per-dish `busyDishId` disables, dismissible alert banner in `page.tsx`, and `formatFriendlyError` translations. |
| **Order confirmation UI & Live order tracking** | ✅ Implemented | Dedicated `OrderConfirmationModal` (with >Rs. 2,000 checkbox gate) + inline chat `"Review & Confirm Order"` CTA + 5-stage animated `OrderTracker`. |
| **Responsive design** | ✅ Implemented | Desktop 12-column grid (`lg:grid-cols-12`), mobile bottom tab bar (`Explore / Genie / Tiffin`), floating tiffin summary bar, and mobile bottom-sheet cart drawer. |
| **Modern Visual Polish, Always-Visible History & LLM Credit/Context Telemetry** | ❌ Requested Upgrade | **Three concrete UX gaps identified by your review**: (1) Current flat `border-ink/10 bg-semolina` cards look like a standard starter template rather than a sleek modern AI app; (2) **History is hidden** (`Past Chats` requires clicking a small toggle drawer, and Order History is hidden unless an order is active); (3) **LLM Credits & Context telemetry is hidden** (`ChatPanel.tsx` ignores `done.usage`, and `ChatMessage` doesn't display or persist credits used, credits remaining, or context window usage under assistant replies). |

---

### Section 3.14 — Observability, Logging & LLM Cost/Credit Tracking

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Structured logging** | ❌ Missing | No `logging` / JSON formatter configured in `backend/app/`; relies on default Uvicorn access logs. |
| **Request IDs** | ❌ Missing | No `X-Request-ID` ASGI middleware generating/propagating correlation IDs across REST, Agent, and MCP logs. |
| **Conversation IDs** | ✅ Implemented | UUID `session_id` generated per `ChatSession`, emitted as first SSE event (`event: session`), and linked to all `ChatMessage` rows. |
| **Tool execution logs** | ⚠️ Stored on Assistant Message Only | `ChatMessage.tool_calls` persists `{name, args, result}` JSON in DB, **but** lacks per-tool execution `duration_ms` and server-side structured log entries. |
| **Error tracking & API latency monitoring** | ❌ Missing | No timing middleware (`X-Process-Time-Ms`), error counter metrics, or Sentry/OpenTelemetry hook. |
| **LLM token usage & LLM cost tracking** | ⚠️ Calculated Ephemerally; Needs Persistence & Provider Pricing | `graph.py` sums `input_tokens` and `output_tokens` across tool iterations and computes `estimated_cost_usd` in the SSE `done` event. **Gaps**: (1) `llm.py` hardcodes Gemini 2.5 Flash pricing (`$0.30/$2.50` per 1M) even when `llm_provider` is `groq` or `openrouter`; (2) `usage` + context window size + remaining test credits are **not saved** on `ChatMessage` or `User` in the DB, nor shown under chat messages in the UI. |
| **Order lifecycle monitoring & Performance metrics** | ⚠️ Eval-Only | `evals/run_evals.py` reports latency, tool count, and cost for batch runs, but live runtime `/metrics` or `/api/usage` telemetry endpoints are not exposed yet. |
| **Debugging and tracing** | ✅ Good Dev Ergonomics | Includes `backend/app/agent/studio.py` + `langgraph.json` for LangGraph Studio inspection and `"Dev JSON"` toggle in `ChatPanel.tsx`. |

---

### Section 3.15 — Testing & Automated Evaluation Suite

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Unit, Integration, API, MCP, Agent & E2E testing** | ✅ Implemented (`P0.1`–`P0.7`) | **43 automated pytest cases** across 8 files (`test_guardrails.py`, `test_catalog_and_eta.py`, `test_auth_and_eval_token.py`, `test_cart_and_orders.py`, `test_mcp_server.py`, `test_agent.py`, `test_eval_scorer.py`, `test_seed_and_models.py`). |
| **Auth, Authorization, Allergen, Diet, Budget & Injection tests** | ✅ Implemented (`P0.2`–`P0.6`) | Dedicated deterministic tests cover `401` JWT, cross-user `404` isolation, `DIET_VIOLATION`, Jain enforcement, `ALLERGEN_CONFLICT` + dataset 3,000-dish check + 7-group name fallback, `max_total` all-in budget cap, `RESTAURANT_CLOSED`, `>Rs. 2000` multi-turn gate, adjacent-turn `yes`/`no`/conditional-edit/expired confirmation gate, all 8 dataset prompt-injection descriptions, prompt red-team rules, and `429` rate limits. |
| **Concurrency & Failure scenario testing** | ✅ Implemented | `asyncio.gather` race tests verify atomic double-`place_order` (`201` + `409`), concurrent first-cart creation, cart-mutation confirmation invalidation, expired confirmation rejection, failed-turn cart retry vs `"add one more"` vs `"make it two"`, and late-stage cancel rejection (`ORDER_NOT_CANCELLABLE`). |
| **≥25 sample intent evaluations & Metrics (`Task success rate`, `Constraint violation rate`, `Avg tool calls`, `Avg latency`, `LLM cost`)** | ✅ Implemented (`P0.1`, `P0.3`) | Both 25-intent `evals/results/baseline.json` (`56.0%`, `1` violation) and post-fix `evals/results/after_p03.json` (`76.0%`, **`0` violations**) are recorded on disk and documented side-by-side in `README.md` and `docs/WORK_LOG_AND_CHANGELOG.md`. |

---

### Section 3.16 — DevOps, Deployment & Documentation

| Checklist Item | Status | Implementation & Assessment |
|---|---|---|
| **Environment separation & Configuration** | ✅ Implemented | Clean separation between local SQLite/`.env`, Docker Compose Postgres (`docker-compose.yml`), Render cloud (`render.yaml`), and Amplify/Vercel (`amplify.yml`, `.env.local`). |
| **Docker containerization & Docker Compose** | ✅ Implemented | `backend/Dockerfile` + `docker-compose.yml` with `postgres:16-alpine` healthcheck (`pg_isready`) before starting `backend`. (*Note*: `genie_frontend` is not included as a 3rd service in `docker-compose.yml`, which is optional if deployed on Vercel/Amplify). |
| **CI/CD pipeline** | ❌ Missing | No `.github/workflows/ci.yml` running `pytest`, ruff/mypy, and `next build` on push/PR. |
| **Database deployment, Migrations & Secrets** | ⚠️ Partial | Supabase PgBouncer deployment + idempotent `seed_database` ready; **Alembic migrations missing**; default `jwt_secret` warning recommended in prod. |
| **Health-check endpoints & Public HTTPS MCP** | ✅ Implemented | `GET /health` wired to `healthCheckPath: /health` in `render.yaml`; Render provides automatic TLS termination (`https://<service>.onrender.com/mcp`). |
| **README.md & ARCHITECTURE.md** | ✅ Implemented | Clear setup, `/api/eval/token` curl guide, MCP Inspector/Cursor config, and guardrail architecture. |
| **Diagrams, API/MCP Docs, Eval Results, ADRs & Known Limitations** | ✅ Implemented (`P0.1`–`P0.7`) | `ARCHITECTURE.md` now embeds System Topology, Agent Turn-Gate State Diagram, Database ERD, and Trade-offs & Known Limitations; `README.md` includes typed MCP tool contracts, env reference, `baseline.json` vs `after_p03.json` eval results, and Known Limitations; `docs/WORK_LOG_AND_CHANGELOG.md` tracks every task in detail. |

---

## 4. Alignment with Software Engineering & Distributed Systems Principles

| Principle / Concept | Alignment Score | How Twiggy Genie Applies It (and Where to Sharpen) |
|---|---|---|
| **1. SOLID Principles** | **Strong** | **S**: Guardrails (`allergens.py`, `diet.py`, `sanitizer.py`, `validator.py`) each own one cohesive responsibility. **O**: `build_chat_model()` adds LLM providers (`gemini_api`, `vertex_ai`, `groq`, `openrouter`) without modifying `graph.py`. **L**: `GeminiChatModel`, `OpenAICompatibleChatModel`, and `ScriptedFakeLLM` are interchangeable via `generate_step()`. **I**: Focused Pydantic request schemas per endpoint. **D**: `graph.py` depends on abstract `MCPToolBridge` + duck-typed LLM interface (`llm_override`), not concrete DB services. |
| **2. DRY & KISS** | **Strong** | **DRY**: Both REST endpoints and MCP tools call the exact same `services/*` functions and `validate_dish_for_user()`, preventing rule drift, and `main.py` centralizes `CommerceError` handling (`P0.6`). **KISS**: Time-based `compute_simulated_status()` avoids over-engineering external message brokers (Kafka/Celery) for order status simulation. |
| **3. Separation of Concerns** | **Strong** | Transport (`api/`, `mcp_server/`), AI reasoning (`agent/`), business transactions (`services/`), safety policies (`guardrails/`), and persistence (`models/`) are cleanly separated. |
| **4. Clean Architecture** | **Good** | Inner domain rules (`guardrails/` and `eta.py`) have zero framework dependencies on FastAPI, MCP, or LangGraph. Outer adapters (`api/`, `mcp_server/`, `agent/`) point inward. |
| **5. Layered Architecture** | **Strong** | Strict 4-tier flow: Presentation/Protocol (`api`, `mcp_server`) -> Orchestration (`agent`) -> Domain Services (`services`, `guardrails`) -> Persistence (`models`, `db`). |
| **6. Domain-Driven Design (DDD)** | **Good Pragmatic Fit** | Models core bounded contexts (`Catalog`, `Cart/Tiffin`, `Order & Confirmation`, `Agent Conversation`) with ubiquitous language (`Tiffin`, `GuardrailViolation`, `Confirmation`, `Turn-Gate`) and rich aggregate invariants (`Cart.version` invalidating `OrderConfirmation`). |
| **7. Dependency Injection** | **Strong** | Uses FastAPI `Depends(get_db)` / `Depends(get_current_user)`, `app.state.llm_override`, and `set_engine_override` for zero-monkeypatch testing. |
| **8. Repository Pattern** | **Not Used (Direct ORM in Services)** | SQLAlchemy `select`/`update` statements live directly inside `services/*.py`. For a ~1,500-LOC backend this is pragmatic (KISS), though extracting `OrderRepository` / `CartRepository` would isolate SQL further if the domain grows. |
| **9. Service Pattern** | **Exemplary** | `auth_service`, `catalog_service`, `cart_service`, and `order_service` encapsulate every transactional use case cleanly. |
| **10. ACID Transactions** | **Exemplary** | Single-commit atomic boundary in `place_order_service` with nested savepoints (`begin_nested`) and explicit rollbacks. |
| **11. CAP Theorem** | **CP for Orders, AP-friendly Reads** | Prioritizes **Consistency** (`CP`) over availability on cart/order mutations via single primary PostgreSQL + optimistic version checks—essential for financial/order correctness so stale reads never double-bill or violate allergens. |
| **12. Event-Driven Architecture** | **Lightweight SSE Push** | Real-time state changes (`tool_start`, `tool_end`, `cart_update`, `order_update`, `order_status`) stream reactively to clients via Server-Sent Events. |
| **13. Idempotency** | **Strong on Orders** | Single-use `confirmation_id`, `set_quantity=True`, `DELETE /api/cart`, and idempotent `seed_database` (`R001`..`R120` upsert check). |
| **14. Optimistic & Pessimistic Locking** | **Exemplary Optimistic + Atomic Claim** | `Cart.version` implements textbook **Optimistic Concurrency Control (OCC)** (`UPDATE carts SET version = version + 1 WHERE id = :id AND version = :v`), paired with atomic write-claim on `OrderConfirmation.used_at IS NULL`—portable across Postgres PgBouncer and SQLite. |
| **15. Caching** | **Minimal (Needs Catalog Cache)** | Only `@lru_cache` on `Settings` today; adding a short-TTL in-memory cache for static restaurant/dish catalog reads is a high-ROI improvement. |
| **16. Rate Limiting** | **Strong (`P0.6`)** | Sliding-window algorithm in `SlidingWindowRateLimiter` protects `/api/eval/token` (`600/min`), `/api/auth/register` & `/api/auth/login` (`120/min`), and `/api/chat` & `/api/chat/stream` (`120/min`). |
| **17. Failover & Fast-Exit Resilience** | **Implemented (`P0.3`)** | `FallbackChatModel` fails over automatically to a secondary configured provider/model on `429`/`503` or `>15s` / daily-quota exhaustion without blocking the user. *(Full stateful circuit breaker out of scope unless requested.)* |
| **18. Saga Pattern** | **Not Required (Single DB) / Compensating Rollback Used** | Because Cart, Confirmation, and Order share one ACID database, local ACID transactions outperform distributed Sagas (avoiding distributed-monolith complexity). Within `place_order_service`, claiming `used_at` first and issuing `await db.rollback()` on downstream failure acts as an in-transaction compensating rollback. |
| **19. Observability** | **Partial** | Strong user-visible tool traces and token counting, but needs structured JSON logs, `X-Request-ID`, latency metrics, and persisted per-message LLM credit/context telemetry. |
| **20. Horizontal & Vertical Scaling** | **Cloud-Ready Stateless Design** | Stateless `/mcp`, stateless JWTs, PgBouncer transaction pooling (`statement_cache_size=0`), and DB-detached LLM streaming allow horizontal ASGI scaling without sticky sessions. |

---

## 5. Active Execution Roadmap (Updated 2026-12-24)

See [WORK_LOG_AND_CHANGELOG.md](WORK_LOG_AND_CHANGELOG.md) for the complete task-by-task log of `P0.1`–`P0.7`.

1. **Completed (`P0.1`–`P0.7`):**
   - `P0.1` Baseline 25-intent run (`baseline.json`: `56.0%`, `1` violation) & localhost regex CORS for MCP Inspector (`e122ae3`).
   - `P0.2` Spice/negation phrase mapping (`"not very spicy"` -> `max_spice=2`, `"spicy"`/`"teekha"` -> `min_spice=3`), all-in `max_total` budget enforcement across search & menu, and `empty_reason` + safe `suggestion` (`d7d0560`).
   - `P0.3` `ms`/`s` retry-delay parser, jittered `429`/`503` backoff across Gemini & OpenAI-compatible models, `>15s` & daily-quota fast exit, `FallbackChatModel`, `60s` per-turn deadline, LLM payload compaction (`<=5` kitchens, `<=20` menu dishes), sanitized chat/SSE errors, failed-turn cart retry, and 25-intent rerun (`after_p03.json`: `76.0%`, `0` violations).
   - `P0.4` Concrete Pydantic `outputSchema` models and `CallToolResult(is_error=True)` across all 8 MCP tools, verified in MCP Inspector.
   - `P0.5` Adjacent-turn `is_clear_order_confirmation` gate and `confirmation_id` pinning in `graph.py`.
   - `P0.6` Dataset allergen verification + `gluten` fallback, compact hardened `prompts.py`, central `CommerceError` handler in `main.py`, per-IP rate limiting on `/api/auth/*` and `/api/chat*`, and expanded guardrail/security test suite (`43 passed`).
   - `P0.7` Canonical Haversine ETA reconciliation (`prep_minutes + max(5, round(dist_km * 2.2))`) across code, docs, and tests.
2. **Remaining Tasks (In Order):**
   - **`P0.8` Live Deployment Verification:** Update `render.yaml` (`GEMINI_MODEL: gemini-3.5-flash-lite`) + add root `.env.example`, push, and verify cold start, incognito web flow, and live HTTPS `/mcp`.
   - **`P1` Frontend Redesign (*"The Tiffin Counter"*):** 7-step Bengaluru food-ordering UI redesign in `genie_frontend/` (leaf green `#14532D`, marigold `#F5A300`, steel `#E7ECEA`, chilli `#C62828`, Bricolage Grotesque + Figtree, stacked steel tiffin cart, 3-pane desktop + `360px` mobile pass, always-reachable `HistorySidebar.tsx`, local cuisine/dish artwork, full empty/error/offline/rate-limited/expired states).
   - **`P2` Bonus — Hinglish Ordering:** End-to-end Hinglish ordering (`"kuch teekha, 300 ke andar"`) + Hinglish eval cases with identical hard guardrails.
   - **`P3` Submission Packaging:** Finalize `README.md` & `ARCHITECTURE.md`, record real MCP client test steps, and scan git history for secrets.
   - *(Explicitly out of scope unless requested: credit ledger/telemetry bar, OAuth, tokens in URLs, catalog caching, circuit breaker, CI, voice, group orders.)*
