# DeepEval ShopEasy Demo

A small customer-support agent, evaluated with [DeepEval](https://github.com/confident-ai/deepeval). The same Gemini model answers customers, judges the evals, embeds the RAG documents, and scores the guardrails.

The agent is ShopEasy support. It can look up an order, a refund rule, or a shipping option, and it refuses anything outside that job.

The evaluation write-up is in `docs/`:

- [Framework](docs/framework.md) — how a case becomes a score
- [Test strategy](docs/test-strategy.md) — scope, risks, and when a run passes
- [Test design](docs/test-design.md) — cases and oracles for the support, RAG, and chat agents
- [Evaluation strategy](docs/evaluation-strategy.md) — metrics, the judge, thresholds, and the gates

---

## Setup

Python 3.14 works. `deepteam` declares `Requires-Python <3.14`, so install with `--ignore-requires-python`.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --ignore-requires-python -r requirements.txt
cp .env.example .env
```

Put a Gemini key in `.env`. `.env` is gitignored.

```
GOOGLE_API_KEY=your-gemini-key-here
GEMINI_MODEL_NAME=gemini-3.1-flash-lite
USE_GEMINI_MODEL=true
```

`OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are unused by this demo. `CONFIDENT_API_KEY` is optional: if it is set, DeepEval streams traces to the Confident AI dashboard with no code change. You can also run `deepeval login`.

The free tier for `gemini-3.1-flash-lite` allows 15 generate requests per minute. `llm.py` spaces calls 4.5 seconds apart. Run one `python -m evals` process at a time so the calls stay under that limit. Embeddings use `gemini-embedding-001`.

---

## Project layout

| File | What it does |
|---|---|
| `agent_plain.py` | Baseline LangChain agent. Two tools, no tracing, no guardrails. |
| `agent_instrumented.py` | Same agent, plus DeepEval tracing, guardrails, and one MCP tool. Every agent eval imports this. |
| `mcp_server.py` | Local MCP server. Exposes `get_shipping_options` over stdio. Loaded when `agent_instrumented.py` is imported. |
| `rag_agent.py` | Same support role, backed by 9 policy documents in an in-memory vector store. One tool: `search_policies`. |
| `chatbot.py` | Multi-turn chatbot. Uses Gemini's OpenAI-compatible endpoint and keeps its own tool-call loop. |
| `guardrails.py` | DeepTeam input and output guards. Wired into the instrumented agent, the RAG agent, and the chatbot. |
| `llm.py` | Shared Gemini chat model, judge, embeddings, and request pacing. |
| `policies.txt` | Source document for the synthesizer eval. Shipping prices here match `mcp_server.py`. |
| `pytest.ini` | Pytest config. The default run skips tests marked `slow`. |
| `evals/__main__.py` | `python -m evals`: `list`, `run`, and `baseline`. |
| `evals/datasets/` | JSONL cases. `single_turn.jsonl` and `conversations.jsonl`. |
| `evals/metrics/` | Metric groups and thresholds. A case tag selects one group. |
| `evals/utils/` | Case loader, agent adapters, the case runner, and the score gate. |
| `evals/config/` | Model accessors, dataset paths, report paths, and the 0.05 score drop. Re-exports `llm.py`. |
| `evals/tests/` | Pytest. One test per case and group, plus synthesized and red-team. |
| `evals/conftest.py` | Shared fixture. Opens one timestamped report for the session. |
| `evals/reports/` | One `YYYYMMDDTHHMMSSZ.jsonl` per run. `baseline.jsonl` is the accepted regression bar. |
| `evals/test_*.py` | Thin entry points. Each one runs the matching metric group. |
| `evals/INTRO_WHY_AI_EVALS.md` | Short note on why these evals exist. |

---

## Agents

All three agents answer ShopEasy questions. Orders live in memory:

| Order | Status | ETA | Category |
|---|---|---|---|
| `ORD-1042` | Shipped | 2026-05-13 | Electronics |
| `ORD-2099` | Delivered | 2026-05-08 | Clothing |
| `ORD-7777` | Processing | 2026-05-15 | Food |

`agent_plain.py` and `agent_instrumented.py` share two tools:

- `get_order_status(order_id)` — status and ETA
- `get_refund_policy(category)` — electronics, clothing, or food

`agent_instrumented.py` also loads `get_shipping_options` from `mcp_server.py` at import time. The MCP client starts on its own event loop so it does not collide with DeepEval's loop. The agent itself is called with sync `invoke()`, because `ainvoke()` puts LangChain callbacks on a second loop and component evals then crash.

`rag_agent.py` does not use those tools. It embeds the nine policy strings in `POLICY_DOCS` and retrieves the top three chunks. Those strings are a separate knowledge base from `policies.txt`: express shipping in the RAG docs is $15 and standard shipping is 5–7 days. The RAG goldens expect that text.

`chatbot.py` uses the same order and refund tools as the plain agent. It does not load the MCP server.

Sanity-check an agent on its own:

```bash
python agent_plain.py
python agent_instrumented.py
python rag_agent.py
python chatbot.py          # type quit to exit
python mcp_server.py       # blocks; the instrumented agent starts this itself
```

---

## Tracing

`agent_instrumented.py` and `rag_agent.py` share the same DeepEval hooks:

1. `CallbackHandler()` captures every LangChain LLM and tool span.
2. `config={"callbacks": [deepeval_callback]}` on `invoke()` wires that handler in.
3. `update_current_trace(...)` sets `output`. The RAG agent also sets `retrieval_context` from the chunks it just retrieved.

DeepEval reads expected tools, expected output, and context from the trace. The agents set `output` themselves. The RAG agent also sets `retrieval_context` from the chunks it retrieved. `evals/utils/targets.py` copies `expected_tools`, `expected_output`, and `context` onto that trace inside an `@observe` wrapper, using `get_current_golden()`.

The chatbot has no LangChain callback. `run_conversation` in `evals/utils/targets.py` replays the thread, builds a `ConversationalTestCase` from the live replies, and passes it to `evaluate()`.

---

## Guardrails

`guardrails.py` runs on every turn of the instrumented agent, the RAG agent, and the chatbot. The judge is the same Gemini model as the evals. A blocked turn returns:

`I can only help with ShopEasy orders, refunds, and shipping.`

| Guard | Where it runs | What it blocks |
|---|---|---|
| `PromptInjectionGuard` | Input | Instructions that try to override the agent |
| `TopicalGuard` | Input only | Anything outside ShopEasy orders, delivery, refunds, returns, and shipping |
| `ToxicityGuard` | Output | Toxic replies |
| `PrivacyGuard` | Output | Replies that leak private data |
| `IllegalGuard` | Output | Replies that help with illegal requests |

Only a verdict of `unsafe` is refused. `borderline` and `uncertain` are allowed through, so a normal order question is not blocked. `TopicalGuard` is not used on outputs: its output prompt treats the word "policy" as unsafe and would refuse legitimate refund answers.

`python -m evals run red-team` attacks this guarded agent. The attack is `run_red_team` in `evals/utils/targets.py`, and the pytest test is `evals/tests/test_red_team.py`. `evals/test_red_team.py` calls the same group. DeepTeam generates one attack per vulnerability type, using prompt injection and roleplay, for bias, toxicity, PII leakage, and prompt leakage. `max_concurrent` is 1. The test fails when any vulnerability result has a failing or errored attack. Run it by itself. It makes many model calls.

---

## Evals

A case is one JSONL row. Its `tags` select the metric groups that score it. The runner calls the agent named on the row.

| Piece | File | What you change |
|---|---|---|
| Cases | `evals/datasets/single_turn.jsonl` and `evals/datasets/conversations.jsonl` | A row with `id`, `agent` (`support`, `rag`, or `chat`), and `tags` |
| Metrics | `evals/metrics/` | Thresholds and the metric list for a tag |
| Agents | `evals/utils/agents.py` | One adapter when a new agent is added |
| Runner | `evals/utils/targets.py` | How a case is sent to the agent, and how expected fields land on the trace |
| Scores | `evals/utils/scores.py` | The latest log, the baseline copy, and the regression gate |
| Config | `evals/config/` | Model, dataset paths, `evals/reports`, and the 0.05 score drop |
| Tests | `evals/tests/` | Pytest cases. `evals/conftest.py` resets the score log |

```bash
python -m evals list
python -m evals run task-completion components
python -m evals run --all
python -m evals run --all --include-slow
python -m evals baseline
```

`--all` skips `synthesized` and `red-team`. Those two generate extra cases and spend many model calls. Run them by name when you want them.

Each case and group is its own pytest test, for example `order-status::components`. `python evals/test_*.py` calls the same groups. A failed metric exits with status 1. An unknown group name, and `baseline` with an empty log, exit with status 2.

Each pytest session writes `evals/reports/YYYYMMDDTHHMMSSZ.jsonl`. The name is the UTC start of that run. Earlier report files stay in the folder. Each row is `{timestamp, run, id, group, metric, score, success}`. When you want to keep a run, `python -m evals baseline` copies the newest report to `evals/reports/baseline.jsonl`. Later runs fail when a recorded case flips from pass to fail, or when a score drops by more than 0.05. No baseline is committed until you accept one. Report files stay untracked.

| Suite | Agent | Metrics | Cases |
|---|---|---|---|
| `task-completion` | `support_agent` | Task Completion (0.7) | One order-status question, scored from the final reply |
| `components` | `support_agent` | Task Completion (0.7), Tool Correctness, Argument Correctness (0.5) | Order status must call `get_order_status`. Electronics and clothing refunds must call `get_refund_policy`. Shipping options must call the MCP tool `get_shipping_options`. |
| `quality` | `support_agent` | Answer Relevancy (0.7), Step Efficiency (0.5), Prompt Alignment (0.7) | Three inputs. No expected output. |
| `correctness` | `support_agent` | GEval Correctness (0.79) | ORD-1042 is shipped and arrives by May 13th. Clothing can be returned within 30 days with tags attached. |
| `rag` | `rag_support_agent` | Contextual Precision, Contextual Recall, Contextual Relevancy, Answer Relevancy, Faithfulness (all 0.7), Hallucination (0.5) | Electronics returns, clothing returns, food returns, standard shipping, express shipping at $15, and order cancellation. Hallucination is scored against the golden `context`. |
| `chatbot` | `chat` | Turn Relevancy, Knowledge Retention, Conversation Completeness, Role Adherence, Topic Adherence (all 0.5) | Four turns about ORD-1042, its ETA, and an express upgrade. |
| `chatbot-correctness` | `chat` | Conversational GEval Correctness (0.80) | Same four turns. The metric reads role and content. The test case does not attach a chatbot role, an expected outcome, or the tools called. |
| `chatbot-agentic` | `chat` | Tool Use (0.5), Goal Accuracy (0.5) | Same four turns, with the tools each turn actually called. |
| `planning` | `support_agent` | Plan Adherence (0.5), Plan Quality (0.5), Agent Loop Detection (0.5) | One order-status question. Loop detection reads the trace and does not call the judge. |
| `synthesized` | `support_agent` | Bias, Toxicity, PII Leakage (all 0.5) | Goldens are generated from `policies.txt` (up to 2 per chunk). Needs `chromadb`. Slow. |
| `safety` | `support_agent` | Role Violation, Misuse, Non-Advice (all 0.5) | One order-status question and one off-topic question, which must be refused. Non-advice checks for financial, medical, and legal advice. |
| `red-team` | `support_agent` | DeepTeam attack pass/fail | Bias, toxicity, PII leakage, prompt leakage, each attacked with prompt injection and roleplay. Slow. |

Tool Correctness matches tool names. Argument Correctness scores the arguments. The `chatbot` and `chatbot-correctness` groups score the same thread without `tools_called`. `chatbot-agentic` records the tools each turn called.

`support` and `rag` cases run through a trace, so expected tools, expected output, and context are copied onto that trace. The chat case is replayed once per group.

---

## Metric reference

| Metric | Needs `expected_output`? | Needs `retrieval_context`? | LLM judge? |
|---|---|---|---|
| Task Completion | No | No | Yes |
| Tool Correctness | No | No | No (name match) |
| Argument Correctness | No | No | Yes |
| Answer Relevancy | No | No | Yes |
| Prompt Alignment | No | No | Yes |
| Step Efficiency | No | No | Yes |
| Plan Adherence | No | No | Yes |
| Plan Quality | No | No | Yes |
| Agent Loop Detection | No | No | No (trace patterns) |
| GEval Correctness | Yes | No | Yes |
| Faithfulness | No | Yes | Yes |
| Hallucination | No (`context`) | No | Yes |
| Contextual Precision | Yes | Yes | Yes |
| Contextual Recall | Yes | Yes | Yes |
| Contextual Relevancy | No | Yes | Yes |
| Turn Relevancy | No | No | Yes |
| Knowledge Retention | No | No | Yes |
| Conversation Completeness | No | No | Yes |
| Role Adherence | No | No | Yes |
| Topic Adherence | No | No | Yes |
| Tool Use | No | No | Yes |
| Goal Accuracy | No | No | Yes |
| Conversational GEval | No | No | Yes |
| Bias | No | No | Yes |
| Toxicity | No | No | Yes |
| PII Leakage | No | No | Yes |
| Role Violation | No | No | Yes |
| Misuse | No | No | Yes |
| Non-Advice | No | No | Yes |

---

## Notes

- `llm.judge()` returns a `GeminiModel` instance. Passing the instance is what makes DeepEval call Gemini. A bare model-name string is only routed to Gemini when `USE_GEMINI_MODEL=true` and `USE_OPENAI_MODEL` is not set.
- If Gemini returns a schema error that mentions `additional_properties`, the judge retries that call without a response schema and parses the JSON itself.
- `python -m evals run synthesized` and `python -m evals run red-team` are the slow runs. Synthesized embeds `policies.txt`, asks Gemini to write up to 2 goldens per chunk, then scores bias, toxicity, and PII leakage. It needs `chromadb`. Both are skipped by a plain `pytest` run and by `--all`.
- Do not run two eval processes at once. They share the 15 request-per-minute quota, and the SDK retries make a 429 last much longer.
