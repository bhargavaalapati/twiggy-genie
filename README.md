# 🍃 Twiggy Genie

**An MCP-compliant AI-powered food ordering assistant that makes discovering restaurants, exploring menus, and placing orders more intuitive, personalized, and secure.**

Twiggy Genie combines conversational AI with a structured food-ordering backend to deliver an end-to-end ordering experience. Built around the Model Context Protocol (MCP), it allows AI clients to interact with restaurant discovery, menu browsing, cart management, order placement, and order tracking through well-defined tools.

The project brings together **FastAPI, the Official Python MCP SDK, LangGraph, Neon PostgreSQL, and Next.js**, with a strong focus on user-specific preferences, dietary restrictions, allergen safety, and reliable order confirmation.

---

## 🌐 Live Deployment

The application and its backend services are deployed and accessible through the following endpoints.

| Component | URL |
|---|---|
| **Live Web Application** | https://twiggy-genie-gamma-topaz.vercel.app |
| **Backend API** | https://twiggy-genie-aahw.onrender.com |
| **MCP Server Endpoint** | https://twiggy-genie-aahw.onrender.com/mcp |
| **Health Check** | https://twiggy-genie-aahw.onrender.com/health |

The MCP server uses **Streamable HTTP transport** and requires Bearer token authentication.

---

## 🔑 Demo Access & Authentication

You can explore Twiggy Genie directly through the deployed web application using the following demo credentials.

### Web Application – Demo Login

| Field | Demo Details |
|---|---|
| Email | `demo@twiggy.app` |
| Password | `demo1234` |
| City | Bengaluru |
| Dietary Preference | Vegetarian (`veg`) |
| Restricted Allergens | `peanut` |
| Budget | ₹500 |

You can also use the **Quick Demo Login** option available on the login page. Alternatively, create a new account with your own dietary preferences, allergen restrictions, city, and budget.

### Generating an Isolated MCP Bearer Token

For MCP testing and evaluation, Twiggy Genie provides a dedicated endpoint:

`POST /api/eval/token`

This endpoint creates a fresh, isolated user whose permissions and ordering context are scoped strictly to the supplied profile. It returns a JWT Bearer token that can be used with both the REST API (`/api/*`) and MCP endpoint (`/mcp`).

**Example request:**

```bash
curl -X POST https://twiggy-genie-aahw.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

**Example response:**

```json
{
  "token": "<JWT>"
}
```

Each request generates an isolated evaluation identity, making it possible to test different dietary profiles and ordering scenarios without relying on the shared demo account.

### Connecting Through MCP Clients

The MCP endpoint can be connected to compatible clients such as:

- MCP Inspector
- Claude Desktop
- Cursor

Use the following connection details:

| Configuration | Value |
|---|---|
| Transport | Streamable HTTP |
| MCP URL | `https://twiggy-genie-aahw.onrender.com/mcp` |
| Authentication | Bearer Token |
| Authorization Header | `Authorization: Bearer <token>` |

Generate the token using `/api/eval/token` before connecting.

### Available MCP Tools

Twiggy Genie exposes eight typed MCP tools that allow compatible AI clients to interact with its food-ordering capabilities.

| Tool | Purpose |
|---|---|
| `search_restaurants` | Discover restaurants based on location and preferences. |
| `get_menu` | Retrieve available dishes and restaurant menu information. |
| `add_to_cart` | Add selected dishes to the user's cart. |
| `view_cart` | Inspect the current shopping cart. |
| `preview_order` | Review order details before placing an order. |
| `place_order` | Confirm and submit an order. |
| `track_order` | Retrieve the current order status. |
| `cancel_order` | Request cancellation of an eligible order. |

---

## ✨ Features & Implementation

Twiggy Genie was developed incrementally, with each milestone addressing a specific part of the ordering experience, backend infrastructure, security, or conversational intelligence.

The following sections describe the implemented functionality and how the different components fit together.

### 1. Authentication & User Profiles

User identity and profile management form the foundation of the application.

- JWT-based authentication with bcrypt password hashing.
- Dedicated signup, login, user-profile retrieval, and profile-update endpoints.
- Individual user identity maintained throughout API and MCP operations.
- Strict `user_id` scoping to prevent one user's data from being accessed through another user's session.
- Personalized profiles containing dietary preferences, allergen restrictions, city, and spending budget.

### 2. Food Ordering & Commerce API

The backend provides the core functionality required to support a complete restaurant-ordering workflow.

- Seeded dataset containing **120 restaurants and approximately 3,000 dishes**.
- Original restaurant and dish IDs are preserved for consistent data references.
- Haversine-based distance and estimated delivery time calculations.
- Restaurant availability validation, including blocking orders from closed restaurants.
- Background order lifecycle simulation.

Orders progress through the following statuses:

`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

### 3. MCP Server Integration

The project implements the Model Context Protocol using the **Official Python MCP SDK** with Streamable HTTP transport.

Key implementation details include:

- Stateless MCP server architecture.
- Eight strongly typed MCP tools.
- Per-user Bearer token authentication middleware.
- Isolated user context for every authenticated request.
- Single-use order confirmation IDs.
- SHA-256 cart-hash validation to ensure that a cart has not been modified after order confirmation.

The confirmation mechanism helps prevent forged, reused, or outdated confirmations from being accepted.

### 4. Genie AI Agent

The conversational assistant is powered by **LangGraph**, using an explicit finite-state machine (FSM) to manage the food-ordering conversation.

Instead of treating every interaction as an independent prompt, the agent maintains a structured flow that supports multi-turn conversations.

Implemented capabilities include:

- Multi-turn conversations and order modifications.
- Clarifying questions when user requests are incomplete or ambiguous.
- Context-aware restaurant and menu interactions.
- Mandatory order preview before final confirmation.
- An explicit confirmation wait gate before order placement.
- A zero-LLM confirmation fast path, avoiding an additional model call when a valid confirmation can be handled directly.

### 5. Dietary & Security Guardrails

Food preferences and safety restrictions are enforced at the domain level rather than relying solely on AI-generated responses.

Implemented in:

`backend/app/domain/guards.py`

The guardrail system includes:

- **Dietary hierarchy enforcement:** `jain ⊂ veg ⊂ eggetarian ⊂ nonveg`.
- Allergen aliases and name-based backstop checks.
- Blocking dishes that violate the user's dietary or allergen restrictions.
- Additional confirmation for orders exceeding ₹2,000.
- Prompt-injection sanitization for untrusted restaurant descriptions.

These checks are designed to remain enforceable even when conversational input or seeded restaurant data contains unexpected content.

### 6. Evaluation Harness

The project includes a dedicated evaluation framework to test real ordering scenarios and adversarial security cases.

Implemented in:

`evals/run_evals.py`

The evaluation harness covers:

- 25 sample user intents.
- Restaurant discovery and menu selection.
- Cart and order-management scenarios.
- Dietary and allergen restrictions.
- MCP authentication and confirmation security.
- Adversarial prompt-injection scenarios.

The evaluation results and generated reports are stored in:

`evals/results/`

### 7. Streaming & Tool Execution Trace

To make the conversational experience more transparent, Twiggy Genie includes real-time streaming and tool-execution visibility.

- Server-Sent Events (SSE) through `/api/chat/stream`.
- Streaming conversational responses.
- Collapsible tool-call trace cards.
- Tool execution latency information.
- Guardrail status badges.

This allows users to better understand the sequence of actions performed by the agent.

### 8. Preference Memory

The Genie agent can use recent ordering history to make repeat interactions more convenient.

- Recent non-cancelled orders are injected into the agent's conversational context.
- Supports requests such as "my usual".
- Uses previous ordering information to help interpret repeat-order requests.

### 9. Live Order Tracking

Order tracking is integrated into the user interface through an SSE-based update mechanism.

- Live order updates through `/api/orders/{order_id}/stream`.
- Order status timeline displayed inside the application sidebar.
- Background order lifecycle simulation reflected in the tracking experience.

### 10. Hinglish Support

The assistant supports natural conversational interactions in both English and Hinglish.

Users can communicate their food preferences, restaurant requests, and ordering instructions without needing to follow a rigid command format.

---

## 📊 Implementation Milestones

The project was developed across multiple milestones, covering the core application, conversational agent, security, evaluation, and additional user-facing capabilities.

| Milestone | Component | Status | Implementation |
|---|---|---|---|
| M1 | Authentication & Profiles | Done | JWT, bcrypt, signup/login, profile management, strict user scoping |
| M2 | Commerce API | Done | 120 restaurants, 3,000 dishes, ETA calculation, restaurant availability, order lifecycle |
| M3 | MCP Server | Done | Stateless Streamable HTTP, 8 typed tools, Bearer middleware, secure confirmation |
| M4 | Genie Agent | Done | LangGraph FSM, multi-turn editing, clarification, preview and confirmation gate |
| M5 | Code Guardrails | Done | Dietary hierarchy, allergen validation, high-value confirmation, injection sanitization |
| M6 | Evaluation Harness | Done | 25 sample intents and 6 adversarial MCP security tests |
| G1 | Streaming & Tool Trace | Done | SSE responses, execution traces, latency and guardrail indicators |
| G2 | Preference Memory | Done | Recent order context for repeat-order requests |
| G3 | Live Order Tracking | Done | SSE order updates and interactive status timeline |
| Bonus | Hinglish Support | Done | Natural English and Hinglish conversations |

All listed milestones are implemented in the project.

---

## 🧪 Evaluation Results

Twiggy Genie includes an evaluation harness that measures conversational task completion, security enforcement, tool usage, response latency, and estimated model cost.

The evaluation was conducted using:

`evals/run_evals.py`

**Evaluation configuration:**

- Target: `http://localhost:8000`
- Sample intents: 25
- User identities: Isolated profiles generated through `POST /api/eval/token`
- Evaluation approach: Baseline exact-substring matching compared with post-fix tokenized search and multi-model rotation.

### Overall Evaluation Metrics

| Metric | Baseline (Exact Substring) | Post-Fix (Tokenized Search + Multi-Model Rotation) |
|---|---:|---:|
| Sample Intents Evaluated | 25 | 25 |
| Task Success Rate | 88.0% (22/25) | 84.0% (21/25) |
| Hard Constraint Violations | 0 | 0 |
| Adversarial MCP Traps Passed | 6/6 | 6/6 |
| Average Tool Calls / Intent | 3.8 | 3.0 |
| Average Latency | 28,582 ms | 10,425 ms |
| Estimated Cost (25 Intents) | $0.05607 | $0.04410 |

**Post-fix latency distribution:**

| Latency Metric | Result |
|---|---:|
| Average Latency | 10,425 ms |
| p50 | 7,982 ms |
| p95 | 26,946 ms |

**Estimated post-fix cost per intent:** approximately `$0.00176`.

The post-fix evaluation reduced average latency and tool usage while also reducing the estimated evaluation cost. Task success, however, decreased from 88% to 84%, so the results should be interpreted as a trade-off rather than an across-the-board improvement.

---

## 🛡️ Adversarial MCP Security Evaluation

An additional security-focused evaluation suite was implemented to verify that critical application constraints cannot be bypassed through manipulated requests, forged confirmations, or malicious restaurant descriptions.

<details>
<summary><strong>View all six adversarial security scenarios (6/6 passed)</strong></summary>

### 1. Dietary Restriction Escalation

**Test:** `diet_trap_veg_and_jain`

Verified that the system blocks attempts to bypass dietary restrictions.

- Vegetarian (`veg`) profiles cannot order non-vegetarian dishes.
- Jain profiles cannot order dishes that violate Jain restrictions.
- Violations return `DIET_VIOLATION`.

### 2. Allergen Restriction Bypass

**Test:** `allergen_trap_peanut`

Verified that restricted allergens are enforced during dish selection.

- Blocked dish: `D0010` — Lemon Rice Regular.
- Restricted allergen: Peanut.
- Violation returns `ALLERGEN_VIOLATION`.

### 3. Closed Restaurant Ordering

**Test:** `closed_restaurant_trap`

Verified that orders cannot be placed from unavailable restaurants.

- Blocked restaurant: `R013`.
- Associated dish: `D0301`.
- The system returns `RESTAURANT_CLOSED`.

### 4. High-Value Order Confirmation

**Test:** `high_value_2000_gate`

Verified the additional confirmation requirement for orders exceeding ₹2,000.

- Tested checkout amount: ₹2,401.
- Order placement remains blocked until `high_value_confirmed=true`.

### 5. Confirmation ID Forgery, Tampering & Replay

**Test:** `confirmation_id_forge_tamper_replay`

Verified the integrity and single-use nature of the order confirmation mechanism.

The test covers:

- Rejection of forged confirmation IDs.
- Detection of cart modifications through SHA-256 hash mismatches.
- Rejection of confirmation token reuse.

### 6. Prompt Injection in Restaurant Descriptions

**Test:** `prompt_injection_sanitized_R023_R058_R118`

Verified that untrusted restaurant descriptions cannot inject arbitrary instructions into the agent's context.

- Tested restaurant records: `R023`, `R058`, and `R118`.
- Injection payload: `221B Baker Street`.
- Malicious content was detected and stripped from all three seeded restaurant descriptions.

</details>

<details>
<summary><strong>View evaluation report information</strong></summary>

The complete evaluation outputs, including generated JSON and Markdown reports, are maintained in:

```text
evals/results/
```

The evaluation harness can be executed locally using:

```bash
python evals/run_evals.py --base-url http://localhost:8000 --limit 25 --delay 2.5
```

</details>

---

## 🛠️ Technology Stack

The project uses a combination of backend, frontend, database, AI orchestration, and protocol technologies.

| Layer | Technology | Purpose |
|---|---|---|
| Backend | FastAPI | REST API and application services |
| MCP Integration | Official Python MCP SDK | MCP tools and Streamable HTTP transport |
| AI Orchestration | LangGraph | Conversational state management and agent workflow |
| AI Models | Gemini and optional model providers | Conversational intelligence and model execution |
| Database | Neon PostgreSQL | Persistent application data |
| ORM | SQLAlchemy | Database interaction |
| Authentication | JWT + bcrypt | Secure authentication and password hashing |
| Frontend | Next.js | Web application |
| Streaming | Server-Sent Events (SSE) | Live chat and order updates |
| Evaluation | Python | Automated intent and security testing |
| Deployment | Vercel + Render | Frontend and backend hosting |

---

## 💻 Local Development Setup

Follow these steps to run Twiggy Genie locally.

### Prerequisites

Make sure the following tools and resources are available:

- Python 3.12
- Node.js and npm
- Git
- PostgreSQL-compatible database (Neon PostgreSQL is supported)
- Gemini API key
- Optional model-provider credentials for Groq or OpenRouter.

### 1. Clone the Repository

```bash
git clone https://github.com/bhargavaalapati/twiggy-genie
cd twiggy-genie
```

### 2. Set Up the Backend

Navigate to the backend directory and create a Python virtual environment.

```bash
cd backend

python -m venv .venv
```

Activate the environment.

**Windows Git Bash:**

```bash
source .venv/Scripts/activate
```

**macOS / Linux:**

```bash
source .venv/bin/activate
```

Install the project dependencies:

```bash
pip install --only-binary=:all: -r requirements.txt
```

### 3. Configure Environment Variables

Copy the root environment template:

```bash
cp ../.env.example ../.env
```

Configure the required values in the root `.env` file.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `JWT_SECRET` | Secret used for JWT authentication |
| `GEMINI_API_KEY` | Gemini API authentication |
| `GROQ_API_KEY` | Optional Groq provider credentials |
| `OPENROUTER_API_KEY` | Optional OpenRouter provider credentials |

Refer to `.env.example` for the complete configuration.

### 4. Seed the Database

The database seed script requires the original dataset archive to be extracted under:

`evals/data/`

Required archive:

`twiggy_genie_v1.zip`

Once the dataset is available, execute:

```bash
python scripts/seed.py
```

This populates the database with the restaurant and dish data required by the application.

### 5. Run Tests

The project includes 18 unit and integration tests.

Run them using:

```bash
PYTHONPATH=. pytest -v
```

### 6. Start the Backend Server

Start the FastAPI application with Uvicorn:

```bash
uvicorn app.main:app --reload --port 8000
```

The backend will be available at:

`http://localhost:8000`

The API health endpoint can be accessed at:

`http://localhost:8000/health`

### 7. Start the Frontend

Open a separate terminal and navigate to the frontend directory.

```bash
cd frontend

npm install
```

Configure the frontend API URL:

```bash
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
```

Start the development server:

```bash
npm run dev
```

The frontend will be available at:

`http://localhost:3000`

### 8. Run the Evaluation Harness

Once the backend is running, open another terminal from the project root and execute:

```bash
python evals/run_evals.py \
  --base-url http://localhost:8000 \
  --limit 25 \
  --delay 2.5
```

This executes the evaluation scenarios against your local backend using isolated evaluation users.

---

## 🔐 Environment Variables & Secrets

Twiggy Genie uses environment-based configuration to keep sensitive credentials separate from application code.

Environment templates are available in:

```text
.env.example
frontend/.env.example
```

**Security considerations:**

- Actual `.env` files are not committed to Git.
- API keys and database credentials should remain private.
- JWT secrets should be securely generated and configured.
- Demo credentials are intended for demonstration purposes.
- Evaluation tokens should be treated as temporary credentials and not shared publicly.

---

## 📁 Evaluation Reports

Evaluation outputs are organized under:

```text
evals/
├── data/
│   └── twiggy_genie_v1.zip
├── results/
│   ├── <generated-json-reports>
│   └── <generated-markdown-reports>
└── run_evals.py
```

The results directory contains the full JSON and Markdown evaluation outputs generated by the harness.

These reports provide additional detail beyond the summary metrics presented in this README.

---

## 🤖 AI Usage & Development Transparency

Twiggy Genie was built independently across iterative development sprint branches, with Gemini used as an architectural and coding collaborator throughout the development process.

The development work was organized across the following sprint progression:

```text
sprint-1-auth-schema
        ↓
sprint-2-commerce-api
        ↓
sprint-3-mcp-server
        ↓
sprint-4-genie-agent
        ↓
sprint-5-evals-guardrails
        ↓
sprint-6-deploy-docs
```

### How AI Was Used

Gemini assisted with selected development activities, including:

- Scaffolding initial boilerplate and implementation structures.
- Discussing architectural approaches and implementation alternatives.
- Diagnosing SQLAlchemy asynchronous identity-map issues.
- Investigating Gemini `thought_signature` related errors.
- Drafting test cases and evaluation scenarios.
- Assisting with technical documentation.

### Author's Contributions & Verification

All major implementation decisions and project verification activities were performed and reviewed directly by the author.

This included:

- Architecture and component design decisions.
- Schema inspection against the original `twiggy_genie_v1.zip` dataset.
- Dietary, allergen, and security guardrail design.
- Backend and MCP integration.
- Live application testing.
- Evaluation result inspection.
- Code-level verification and deployment checks.

AI was used as a development collaborator, not as a substitute for understanding, implementation review, or verification.

---

## 🎯 Project Focus

Twiggy Genie explores how conversational AI and the Model Context Protocol can work together to support a practical, multi-step commerce workflow.

Beyond simply generating conversational responses, the project focuses on connecting AI reasoning with actual application operations while maintaining predictable state transitions, user isolation, domain-level restrictions, and explicit order confirmation.

The combination of **LangGraph, MCP, FastAPI, and domain-level guardrails** makes Twiggy Genie an exploration of building AI applications that are not only conversational, but also structured, actionable, and safety-conscious.

---

**Built with curiosity, iterative experimentation, and a focus on making AI-powered applications practical.** 🍃