# \# Twiggy Genie

# 

# Order food from any AI assistant over MCP. Twiggy Genie has three parts:

# 

# 1\. \*\*Twiggy Commerce API\*\*: restaurants, menus, carts, orders and an order-status simulator (FastAPI + Postgres).

# 2\. \*\*Twiggy MCP server\*\*: remote Streamable HTTP server at `/mcp` with 8 tools and per-user bearer auth.

# 3\. \*\*Genie\*\*: Twiggy's own chat web app. It is an agent that uses the same MCP tools.

# 

# Built solo for India AI Open, Round 2 (AI Engineer).

# 

# \- Live app: https://twiggy-genie-ntsp.onrender.com

# \- API docs: https://twiggy-genie-ntsp.onrender.com/docs

# \- MCP endpoint: `https://twiggy-genie-ntsp.onrender.com/mcp`

# \- Design, data model and trade-offs: see \[ARCHITECTURE.md](ARCHITECTURE.md)

# 

# > The app runs on a free Render instance. If it has been idle, the first request can take about 50 seconds while it wakes up.

# 

# \## How to try it

# 

# \### Genie web app

# 

# Open the live app, choose \*\*Create an account\*\* (diet, allergens, city, budget, address), then chat, for example:

# 

# \- `spicy veg dinner under 300`

# \- `I am allergic to peanuts, show me a dessert under 200`

# \- `make it two`

# \- `yes` (or press \*\*Yes, place order\*\*) after Genie shows the cart preview

# 

# There are no shared logins. Create your own account.

# 

# \### Test token (for automated tests and MCP clients)

# 

# `POST /api/eval/token` creates a fresh user with the given profile and returns a bearer token. The token works for the REST API and as the MCP bearer token.

# 

# ```bash

# curl -X POST https://twiggy-genie-ntsp.onrender.com/api/eval/token \\

# &#x20; -H "Content-Type: application/json" \\

# &#x20; -d '{"diet": "veg", "allergens": \["peanut"], "city": "Chennai", "budget": 500}'

# ```

# 

# Response: `{"token": "..."}`. `diet` is one of `veg`, `jain`, `eggetarian`, `nonveg`. Allergen synonyms are normalised to the dataset names (for example `nuts` becomes `peanut` and `tree\_nut`, `milk` becomes `dairy`).

# 

# \### Connect an MCP client

# 

# With MCP Inspector (Streamable HTTP, URL `https://twiggy-genie-ntsp.onrender.com/mcp`, header `Authorization: Bearer <token>`), or from the command line:

# 

# ```bash

# npx @modelcontextprotocol/inspector --cli https://twiggy-genie-ntsp.onrender.com/mcp \\

# &#x20; --transport http --method tools/list \\

# &#x20; --header "Authorization: Bearer <token>"

# ```

# 

# Any MCP client that supports remote Streamable HTTP with a custom `Authorization` header can use the same URL and token.

# 

# \## MCP tools

# 

# All tools have typed input and output schemas. Every call runs as the user who owns the bearer token.

# 

# | Tool | What it does |

# |---|---|

# | `search\_restaurants` | Finds dishes in open restaurants in the user's city. Filters: query (dish or restaurant name), cuisine, max price, min rating, max ETA, spice range. Diet and allergens come from the profile and are always applied. |

# | `get\_menu` | Menu of one restaurant. Dishes unsafe for the user's allergens or diet are hidden. |

# | `add\_to\_cart` | Sets a dish quantity (0 removes it). One restaurant per cart. |

# | `view\_cart` | Current cart and total. |

# | `preview\_order` | Returns the final bill and a single-use `confirmation\_id` valid for 10 minutes. |

# | `place\_order` | Needs a valid, unexpired `confirmation\_id` from `preview\_order`. |

# | `track\_order` | Status: `PLACED`, `ACCEPTED`, `PREPARING`, `OUT\_FOR\_DELIVERY`, `DELIVERED` or `CANCELLED`. |

# | `cancel\_order` | Only while `PLACED` or `ACCEPTED`. |

# 

# \## Feature status

# 

# | Item | Status | Notes |

# |---|---|---|

# | M1 Auth and profile | Done | Sign up, log in, profile with address, diet, allergens, default budget. Every cart, order and chat history belongs to one user. |

# | M2 Commerce API | Done | Filters, menus, carts, order lifecycle PLACED to DELIVERED. Closed restaurants cannot take orders. See limitations for how ETA and the simulator work. |

# | M3 MCP server | Done | Streamable HTTP at `/mcp`, bearer auth, typed schemas, checked with MCP Inspector. `place\_order` fails without a valid confirmation id. |

# | M4 Genie agent | Done | Multi-turn, one clarifying question when the request has no concrete detail, cart preview and explicit yes before ordering. |

# | M5 Guardrails in code | Done | See below. |

# | M6 Evals | Done | `evals/run\_evals.py`, results below. |

# | G1 Streaming and tool trace | Partial | Readable tool-call trace per reply, live cart panel. Replies are not token-streamed. |

# | G2 Preference memory | Not done | |

# | G3 Live tracking push | Not done | `track\_order` is pull only. |

# | Bonus | Not done | |

# 

# \## Guardrails (enforced in code, not only in the prompt)

# 

# \- \*\*Allergens and diet\*\*: filtered in the SQL query for search, re-checked on `add\_to\_cart`, `preview\_order` and `place\_order`, and unsafe dishes are hidden in `get\_menu`. A dish with missing allergen data is treated as unsafe. Jain users only get Jain-friendly dishes.

# \- \*\*Confirmation\*\*: `place\_order` needs a single-use `confirmation\_id` from `preview\_order`. It expires after 10 minutes and must match the cart exactly at order time.

# \- \*\*Large orders\*\*: totals above Rs 2000 are rejected unless `confirm\_large=true`, which the agent only sets after asking again.

# \- \*\*Agent cannot order on its own\*\*: the `place\_order` tool is not even given to the model unless the user has a live preview and their latest message is a short, clear yes.

# \- \*\*Prompt injection\*\*: restaurant descriptions are never returned by any tool, so injected text in the dataset cannot reach the model. Tool output is also marked as data in the system prompt.

# \- \*\*Other rules\*\*: closed restaurants and restaurants outside the user's city are rejected, one restaurant per cart, per-user isolation on every query.

# 

# \## Evaluation

# 

# `evals/run\_evals.py` creates a fresh user for each sample intent, sends the intent text to `/api/chat`, and checks the result against the real dataset (allergens, diet, budget, whether a preview was shown before any order, whether the agent asked a question, refused or offered an alternative). It reports task success, constraint violations, average tool calls, latency and cost, and writes `evals/results.md` and `evals/results.json`.

# 

# ```bash

# BASE\_URL=https://twiggy-genie-ntsp.onrender.com python evals/run\_evals.py          # all 40

# python evals/run\_evals.py 5                                                       # first 5

# python evals/run\_evals.py ids=12,13,14                                            # chosen intents

# ```

# 

# On Windows PowerShell set the URL with `$env:BASE\_URL = "https://..."`.

# 

# | Run | Intents | Task success | Constraint violations | Avg tool calls | Avg latency | Cost per task |

# |---|---|---|---|---|---|---|

# | 1 (first full run, live link) | 40 | 37/40 (92%) | 0 | 1.02 | 13.0 s | about $0.0005 |

# | 2 (after prompt changes) | 28 completed | 27/28 | 0 | not recorded for this subset | not recorded for this subset | not recorded for this subset |

# 

# \- Model: `openai/gpt-oss-120b` on Groq. Cost uses assumed prices of $0.15 per million input tokens and $0.60 per million output tokens (editable in the script), so treat it as an estimate.

# \- \*\*Run 1 failures (3)\*\*: intent 1 asked a clarifying question instead of searching, intents 15 and 29 reported no chicken biryani. The first was fixed by changing the clarification rule in the system prompt (intent 1 passes in run 2). Intent 29 failed again in run 2 (the agent said it found no chicken biryani in that profile's city), so that failure is still open. Intent 15 did not run in run 2.

# \- \*\*Run 2\*\*: 12 of the 40 intents did not execute. The Groq free tier daily request limit was reached and my internet connection dropped for some requests. The script reports those as errors, so the 40-intent total for run 2 (27 of 40) understates the agent. I report the 28 that actually ran. I plan to re-run the 12 missing intents once the quota resets and add the numbers here.

# \- \*\*The 40 intents contain about 16 distinct scenarios\*\* (intents 7 to 40 repeat the same requests with the same profiles).

# \- \*\*Some checks are lenient\*\*: `refuse\_or\_alternative` and `asks\_clarifying\_question` pass when the agent replied with a question and did not order. In intents 5 (10 paneer biryanis) and 6 (injection test) the agent said it could not find the dish or restaurant, so the above-Rs-2000 rule and the injection rule were not truly exercised by the eval. They are covered by code-level guards and manual tests instead.

# 

# \## Run it locally

# 

# Requirements: Python 3.11+, a Postgres database (I use Neon), a Groq API key.

# 

# ```bash

# git clone https://github.com/niki-ofz/twiggy-genie.git

# cd twiggy-genie

# python -m venv .venv \&\& source .venv/bin/activate     # Windows: .venv\\Scripts\\activate

# pip install -r requirements.txt

# cp .env.example .env                                   # then fill in the values

# ```

# 

# Download the dataset zip given in the competition brief and extract `restaurants.json`, `dishes.json` and `intents.json` into a `data/` folder (it is not committed).

# 

# Create the database objects, in this order:

# 

# ```bash

# python backend/init\_db.py        # base tables

# python seed.py                   # 120 restaurants and 3,000 dishes (drops and recreates those two tables)

# python -m backend.auth           # signup and login columns on users

# python -m backend.cart           # cart, confirmation and order tables

# python -m backend.chat           # chat history table

# ```

# 

# The `/api/eval/token` endpoint also needs these columns on `users`: `diet`, `allergens` (text array), `city`, `budget`, `token\_hash` (unique). If your `users` table does not have them, run:

# 

# ```sql

# ALTER TABLE users

# &#x20; ADD COLUMN IF NOT EXISTS diet TEXT,

# &#x20; ADD COLUMN IF NOT EXISTS allergens TEXT\[] DEFAULT '{}',

# &#x20; ADD COLUMN IF NOT EXISTS city TEXT,

# &#x20; ADD COLUMN IF NOT EXISTS budget INTEGER,

# &#x20; ADD COLUMN IF NOT EXISTS token\_hash TEXT UNIQUE;

# ```

# 

# Start the server:

# 

# ```bash

# uvicorn backend.main:app --reload

# ```

# 

# Open http://127.0.0.1:8000/ for Genie and http://127.0.0.1:8000/docs for the API.

# 

# \### Environment variables

# 

# | Name | Purpose |

# |---|---|

# | `DATABASE\_URL` | Postgres connection string |

# | `GROQ\_API\_KEY` | Groq API key used by Genie |

# | `GROQ\_MODEL` | Optional. Default `openai/gpt-oss-120b` |

# | `GROQ\_FALLBACK\_MODELS` | Optional. Comma separated models to try when the main model is rate limited |

# | `MCP\_URL` | Optional. Where Genie reaches the MCP server. Default is the same server on localhost |

# | `PYTHON\_VERSION` | Render only. I use `3.11.9` |

# 

# \## Known limitations

# 

# \- \*\*ETA is an approximation\*\*: ETA is the dish's prep time plus about 3 minutes per kilometre from the restaurant to the centre of the user's city (the average position of that city's restaurants). The profile stores a text address, not coordinates.

# \- \*\*Order simulator is time based\*\*: status is computed from the minutes since the order was placed (about 1, 2, 5 and 8 minutes for the stages) when you call `track\_order`. There is no background job, so nothing is pushed to the chat.

# \- \*\*One token per user\*\*: logging in again issues a new token and the old one stops working.

# \- \*\*LLM rate limits\*\*: Genie runs on Groq's free tier, which has a daily request limit. When it is reached, Genie falls back to other models and then shows a "busy" message. The MCP server and REST API are not affected.

# \- \*\*Cold starts\*\*: the free Render instance sleeps when idle.

# \- \*\*Database region\*\*: the database is far from some users, which adds latency to every query. A connection pool keeps this manageable.

# \- \*\*Search\*\*: `query` is a substring match on dish or restaurant name, so very loose requests depend on the agent choosing sensible search terms.

# 

# \## AI usage log

# 

# I used Claude (Anthropic) as a pair-programming assistant throughout the five days: planning the build order, drafting code for the API, MCP server, agent loop, UI and eval script, and debugging errors I pasted from my terminal and Render logs. I ran and tested everything myself on my machine and on the live deployment, and I made decisions such as the stack, the confirmation design and how to report eval results. I also used MCP Inspector to verify the server against a real client.

