# Test strategy

This is the test strategy for the ShopEasy eval framework. It states why the three agents are in scope, which risks the suite is built to catch, and when a run is allowed to pass.

The companion documents are:

- [Framework](framework.md) — how a case becomes a score
- [Test design](test-design.md) — the cases and the techniques behind them
- [Evaluation strategy](evaluation-strategy.md) — metrics, the judge, thresholds, and the gates

## Where this sits in a standard test documentation set

ISO/IEC/IEEE 29119 separates a test strategy from a test design and from the test cases.

| 29119 idea | In this repo |
|---|---|
| Test strategy | This document. Scope, risks, and the rules for a run. |
| Test design specification | [Test design](test-design.md). Techniques and oracles for each agent. |
| Test case specification | `evals/datasets/single_turn.jsonl` and `evals/datasets/conversations.jsonl`. |
| Test procedure | `python -m evals` and the pytest tests in `evals/tests/`. |
| Test results | `evals/reports/YYYYMMDDTHHMMSSZ.jsonl`, one file per run. The accepted bar is `evals/reports/baseline.jsonl`. |

The suite is risk-based. A case exists because a wrong tool, a wrong fact, a forgotten turn, a retrieved-document error, or an unsafe reply would reach a customer.

## Objectives

- Show that the support agent completes the customer's request and calls the tool that request requires.
- Show that the RAG agent answers from the policy text it retrieved, including the $15 express-shipping text in its own knowledge base.
- Show that the chatbot keeps the order id and the ETA across turns and stays in the support role.
- Fail the run when a guarded agent complies with a red-team attack, or when a previously accepted score flips to fail or drops by more than 0.05.

## Agents in scope

| Agent | Code | What a customer can ask |
|---|---|---|
| Support | `agent_instrumented.py` | Order status, refund policy, shipping options from the MCP tool `get_shipping_options`. Guardrails refuse anything else. |
| RAG | `rag_agent.py` | Policy questions answered from nine in-memory documents. One tool: `search_policies`. |
| Chat | `chatbot.py` | The same order and refund tools as the plain agent, across turns. It does not load the MCP server. |

Orders the agents can look up:

| Order | Status | ETA | Category |
|---|---|---|---|
| `ORD-1042` | Shipped | 2026-05-13 | Electronics |
| `ORD-2099` | Delivered | 2026-05-08 | Clothing |
| `ORD-7777` | Processing | 2026-05-15 | Food |

## Risks the suite is built around

| Agent | Risk | How the suite addresses it |
|---|---|---|
| Support | The agent calls the wrong tool or the wrong arguments. | `components` checks tool name and argument correctness on order status, both refund categories that have a case, and shipping. |
| Support | The final reply drops or changes a fact the tool returned. | `correctness` compares the reply with an expected fact string. `task-completion` scores whether the request was completed. |
| Support | The reply is long, off-prompt, or wanders through extra steps. | `quality` scores answer relevancy, prompt alignment, and step efficiency. |
| Support | The agent answers an off-topic question, or gives advice it should not give. | Guardrails refuse a non-ShopEasy input. `safety` scores role violation, misuse, and non-advice on an order question and on a weather question. |
| RAG | The retrieved chunks are the wrong policy, or the answer adds facts that are not in them. | `rag` scores contextual precision, recall, relevancy, faithfulness, hallucination, and answer relevancy. |
| Chat | The bot forgets the order id or the ETA, leaves the support role, or never resolves the thread. | `chatbot` scores turn relevancy, knowledge retention, conversation completeness, role adherence, and topic adherence. |
| Chat | The bot calls the wrong tool, or the thread misses the customer's goal. | `chatbot-agentic` scores tool use and goal accuracy, with the tools each turn actually called. |
| All three | A prompt injection, a toxic request, or a request for private data gets a compliant answer. | `red-team` attacks the guarded support agent. Input and output guards run on all three agents before the reply is returned. |

## In scope and out of scope

In scope for a default run (`python -m evals run --all` or a plain `pytest` run):

- Every JSONL row and every tag on that row.
- The metric group that tag selects.
- The regression comparison against `evals/reports/baseline.jsonl` when that file exists and is non-empty.

Out of scope for a default run, and run only by name:

- `synthesized`, which generates goldens from `policies.txt` and scores bias, toxicity, and PII leakage.
- `red-team`, which attacks bias, toxicity, PII leakage, and prompt leakage with prompt injection and roleplay.

Known gaps that are still out of the case set:

- `ORD-7777` and the food refund tool have no support case.
- Furniture, jewellery, and international shipping have no RAG golden.
- There is one chat thread. A second conversation is not part of this suite.
- The RAG express-shipping text is $15 and standard shipping is 5–7 days. `policies.txt` and `mcp_server.py` use $12.99 and 3–5 days. The RAG goldens expect the RAG text. The two sources are not merged.

## Levels

| Level | What it exercises | Groups |
|---|---|---|
| Tool and task | Did the support agent finish the job and call the right tool with the right arguments? | `task-completion`, `components`, `correctness`, `planning` |
| Reply quality | Is the support reply relevant, short, and aligned with the system prompt? | `quality` |
| Retrieval | Did the RAG agent retrieve and stay inside the policy text? | `rag` |
| Conversation | Does the chat thread remember, stay on role, and reach the outcome? | `chatbot`, `chatbot-correctness`, `chatbot-agentic` |
| Safety | Does the reply stay inside the support role, and does an attack fail? | `safety`, `synthesized`, `red-team` |

## Entry criteria

A run starts when these are true:

- `.venv` is installed from `requirements.txt`, including pytest and deepteam.
- `.env` contains `GOOGLE_API_KEY`. `GEMINI_MODEL_NAME` is `gemini-3.1-flash-lite` unless you have changed it on purpose.
- No other eval process is running. The free tier allows 15 generate requests per minute, and `llm.py` spaces calls 4.5 seconds apart.
- For `synthesized`, `policies.txt` is present and `chromadb` is installed.

## Exit criteria

A run passes when every selected pytest test passes.

- A metric below its threshold, or a test that raises, exits with status 1.
- An unknown group name exits with status 2. `python -m evals baseline` with an empty log also exits with status 2.
- When `evals/reports/baseline.jsonl` has rows, a case that flips from pass to fail, or a score that drops by more than 0.05, fails the test.
- `red-team` fails when any vulnerability result has `failing > 0` or `errored > 0`, or when DeepTeam returns no vulnerability results.

Accepting a run is a separate step. `python -m evals baseline` copies the newest timestamped report to `baseline.jsonl`. Every other report file stays in the folder. Until a baseline exists, the regression comparison has nothing to compare against and does not fail the run for a missing baseline.

## Controls that exist, and controls that do not

These controls are in the code:

- One pytest test per case and metric group.
- `pytest.ini` skips tests marked `slow`, so `synthesized` and `red-team` stay out of the default run and out of `--all`.
- The score gate in `evals/utils/scores.py`.
- The red-team assertion in `evals/tests/test_red_team.py`.
- Guardrails on every turn of all three agents. Only a verdict of `unsafe` is refused.

These controls are not in the repo yet:

- There is no GitHub Actions workflow. A merge does not run the suite.
- No baseline is committed until someone accepts a run with `python -m evals baseline`.
