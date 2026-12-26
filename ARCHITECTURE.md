\# Architecture



Twiggy Genie is one FastAPI service that exposes three things on one URL: the REST commerce API, the MCP server (mounted at `/mcp`), and the Genie chat app (static page at `/`). Data lives in Postgres (Neon). The agent calls Groq for language understanding.



\## Diagram



```mermaid

flowchart LR

&#x20;   subgraph Clients

&#x20;       W\[Genie web app<br/>web/index.html]

&#x20;       X\[External MCP clients<br/>Claude Desktop, Inspector, test harness]

&#x20;   end



&#x20;   subgraph Service\["FastAPI service (Render)"]

&#x20;       R\[REST API<br/>auth, search, cart, orders]

&#x20;       C\["/api/chat<br/>agent loop (chat.py)"]

&#x20;       M\["/mcp<br/>MCP server, 8 tools<br/>bearer auth middleware"]

&#x20;       S\[Shared service functions<br/>search.py, cart.py]

&#x20;   end



&#x20;   DB\[(Neon Postgres)]

&#x20;   L\[Groq LLM<br/>gpt-oss-120b + fallbacks]



&#x20;   W -->|REST + bearer token| R

&#x20;   W -->|chat message| C

&#x20;   C -->|prompt + tool schemas| L

&#x20;   C -->|MCP over HTTP, user's token| M

&#x20;   X -->|MCP over HTTP, bearer token| M

&#x20;   R --> S

&#x20;   M --> S

&#x20;   S --> DB

&#x20;   C --> DB

```



Key point: the REST API and the MCP tools call the \*\*same functions\*\* (`search\_dishes`, `add\_to\_cart`, `preview\_order`, ...). Genie does not get a private shortcut. It connects to `/mcp` with the user's own token like any external client.



\## Components



| File | Responsibility |

|---|---|

| `backend/main.py` | App setup, router registration, serves `web/index.html` at `/`, mounts the MCP app last |

| `backend/auth.py` | Signup, login, profile (`/api/me`), scrypt password hashing |

| `backend/eval.py` | `POST /api/eval/token` (fresh user with a profile, returns a token) |

| `backend/search.py` | Connection pool, bearer auth dependency, dish search with diet and allergen filters, allergen synonym normalisation |

| `backend/cart.py` | Cart, safety checks, preview, place order, track, cancel, order simulator |

| `backend/mcp\_tools.py` | The 8 MCP tools with Pydantic output schemas, bearer auth middleware |

| `backend/chat.py` | Agent loop: loads history, builds the tool list, calls the LLM, executes tools through MCP, saves history |

| `web/index.html` | Single-file UI: login/signup, chat, tool trace, cart panel |

| `seed.py` | Loads the dataset into `restaurants` and `dishes` |

| `evals/run\_evals.py` | End-to-end eval runner |



\## Data model



Ids from the dataset are kept as they are (`R001` to `R120`, `D0001` to `D3000`).



| Table | Main columns | Notes |

|---|---|---|

| `users` | id, email, password\_hash, diet, allergens (text\[]), city, budget, address, token\_hash | `token\_hash` is the SHA-256 of the bearer token. Plain tokens are never stored. |

| `restaurants` | id, name, city, cuisine, description, lat, lng, rating, open\_hours, is\_open, price\_band | `description` is stored but never returned by any API or tool. |

| `dishes` | id, restaurant\_id, name, veg\_type, jain\_friendly, spice\_level, allergens (text\[]), price, prep\_minutes, rating | `veg\_type` is `veg`, `egg` or `nonveg`. |

| `cart\_lines` | user\_id, dish\_id, quantity | Primary key (user\_id, dish\_id). One restaurant per cart is enforced in code. |

| `confirmations` | id, user\_id, snapshot, expires\_at | Single use. `snapshot` is the cart JSON at preview time. |

| `food\_orders` | id, user\_id, items, total, cancelled, created\_at | Status is derived from `created\_at` and `cancelled`. |

| `chat\_history` | user\_id, messages | Full message list (including tool calls) for the user's conversation, trimmed to the last 30 messages. |



Per-user isolation: every query on carts, confirmations, orders and chat history filters by the `user\_id` of the authenticated token.



\## Order flow



```mermaid

sequenceDiagram

&#x20;   participant U as User

&#x20;   participant G as Genie (agent loop)

&#x20;   participant T as MCP tools

&#x20;   participant DB as Postgres



&#x20;   U->>G: "spicy veg dinner under 300"

&#x20;   G->>T: search\_restaurants(filters)

&#x20;   T->>DB: SQL with diet + allergen filters

&#x20;   G->>T: add\_to\_cart(dish\_id, quantity)

&#x20;   T->>DB: safety check, write cart line

&#x20;   G->>T: preview\_order()

&#x20;   T->>DB: re-check cart, store snapshot, new confirmation\_id (10 min)

&#x20;   G-->>U: cart, total, ETA. "Shall I place this order?"

&#x20;   U->>G: "yes"

&#x20;   Note over G: place\_order is only offered to the model now

&#x20;   G->>T: place\_order(confirmation\_id)

&#x20;   T->>DB: delete confirmation (single use), compare snapshot to cart, re-check safety, insert order

&#x20;   G-->>U: order id, status PLACED

```



\## Guardrails: where each rule lives



| Rule | Enforced in | How |

|---|---|---|

| Never add an allergen dish | `search.py` (SQL), `cart.check\_safe` | SQL excludes matching dishes. `check\_safe` runs again on add, preview and place. Missing allergen data counts as unsafe. |

| Never break the diet | Same places | `veg\_type` must be allowed for the diet. Jain also needs `jain\_friendly`. |

| No order without confirmation | `cart.place\_order` | The confirmation row is deleted in the same statement that reads it (`DELETE ... RETURNING`), so it is single use. It must be unexpired, owned by the user, and match the current cart. |

| Ask again above Rs 2000 | `cart.place\_order` | Totals above 2000 need `confirm\_large=true`. |

| Agent cannot order by itself | `chat.py` | `place\_order` is removed from the tool list unless a preview exists from an earlier turn and the user's latest message is a short affirmative with no negative word. The model cannot preview and order in the same turn. |

| Closed restaurant, wrong city | `cart.check\_safe`, search SQL | Rejected with a clear error. |

| Prompt injection in restaurant data | Tool outputs, system prompt | Descriptions are never sent to the model. Tool results are labelled as data. |



\## Design decisions and trade-offs



\- \*\*Genie goes through MCP over HTTP to its own server.\*\* It proves the tools work for a real client and avoids a second code path. The cost is one extra HTTP hop and an MCP session per chat message (the server is stateless, so there is no session to leak).

\- \*\*Stateless Streamable HTTP with JSON responses.\*\* Simple to deploy on a single free instance and easy to test with `curl`, but no server-to-client streaming.

\- \*\*Safety in functions, not in the prompt.\*\* The prompt asks the model to behave, but the allergen, diet, budget, confirmation and ordering rules hold even if the model ignores it. The hidden-test categories (allergen traps, budget traps, injected text) map directly to these checks.

\- \*\*Confirmation id lives in code, not in the model's judgement.\*\* A model can be talked into saying "the user already approved". It cannot forge a row that `preview\_order` created for this user, for this exact cart, in the last 10 minutes.

\- \*\*Order simulator computed on read.\*\* No background worker or scheduler to keep alive on a free instance. The downside is that nothing can be pushed to the user, so live tracking (G3) is not implemented.

\- \*\*ETA from the city centre.\*\* The dataset has restaurant coordinates but the profile only has a text address, so travel time is estimated from the restaurant's distance to its city's centre. It is monotonic and plausible but not a real route.

\- \*\*One bearer token per user, stored hashed.\*\* Easy for clients and test harnesses. Logging in again rotates the token, so old sessions stop working.

\- \*\*Server-side chat history.\*\* The model needs earlier tool results (dish ids, cart contents) for edits like "make it two". Keeping the full message list per user in Postgres makes that work after restarts. It is trimmed to 30 messages so a long chat does not grow without limit.

\- \*\*Connection pool.\*\* Every chat turn does many small queries. A pool removed most of the connection setup time to the hosted database.

\- \*\*Model choice and fallbacks.\*\* `gpt-oss-120b` on Groq is fast and cheap at about $0.0005 per task in my eval, but the free tier has a daily request cap. On rate limits the agent tries other configured models and finally returns a clear "busy" message instead of a server error.

\- \*\*Evals measure behaviour against the real dataset.\*\* The runner checks the cart contents against `dishes.json`, not the agent's own words. Some expectation types are checked leniently (see the README), and I list that openly rather than hide it.



\## What I would do next



1\. Stream replies and tool calls token by token (G1) and push order status over SSE (G3).

2\. Preference memory from past orders (G2).

3\. Real addresses with coordinates for ETA.

4\. Stricter, scenario-specific evals for the above-Rs-2000 and injection cases, with named restaurants that exist in the dataset.

5\. Move the database to the same region as the service and use a paid LLM tier to remove the daily cap.

