# ShopEasy eval framework

This document describes how a case becomes a score. The test strategy, the test design, and the evaluation strategy are separate documents:

- [Test strategy](test-strategy.md)
- [Test design](test-design.md)
- [Evaluation strategy](evaluation-strategy.md)

The three agents under test are the support agent (`agent_instrumented.py`), the RAG agent (`rag_agent.py`), and the multi-turn chatbot (`chatbot.py`).

## From a case to a score

A case is one JSONL row. Its `tags` select the metric groups that score it. Pytest runs one test per case and group. The runner calls the agent named on the row, and the score gate writes the result.

```mermaid
flowchart LR
  jsonl[JSONL case] --> tag[Tag selects metric group]
  tag --> agent[Agent adapter]
  agent --> runner[targets.py]
  runner --> pytest[One pytest test]
  pytest --> report[reports/YYYYMMDDTHHMMSSZ.jsonl]
  report --> gate[Pass fail or score drop]
```

| Step | Code | What happens |
|---|---|---|
| Load | `evals/utils/dataset.py` | Reads both JSONL files into a `Case`. Support and RAG rows need `input`. Chat rows need `turns`. Every row needs `id`, `agent`, and at least one `tag`. Duplicate ids fail the load. |
| Select metrics | `evals/metrics/__init__.py` | `GROUPS` maps a tag to a builder. `GROUP_OPTIONS` tells a chat group whether to attach tools, a role, and an expected outcome. |
| Call the agent | `evals/utils/agents.py` | `support`, `rag`, and `chat` are the only adapters. A new agent is one entry in `AGENTS`. |
| Run | `evals/utils/targets.py` | Single-turn cases go through a DeepEval trace. Chat cases are replayed into a `ConversationalTestCase`. |
| Assert | `evals/tests/test_cases.py` | One pytest test, named like `order-status::components`. |
| Record | `evals/utils/scores.py` | Writes `{id, group, metric, score, success}` and fails the test on a miss or a regression. |

`synthesized` and `red-team` are pytest tests in `evals/tests/`, not JSONL rows. Both are marked `slow`.

## Folders

| Path | Role |
|---|---|
| `evals/datasets/` | `single_turn.jsonl` and `conversations.jsonl`. This is the test-case specification. |
| `evals/metrics/` | Thresholds and the metric list for each tag. |
| `evals/utils/agents.py` | One adapter per agent. |
| `evals/utils/targets.py` | Sends the case to the agent and copies expected fields onto the trace. |
| `evals/utils/scores.py` | Latest log, baseline copy, and the regression gate. |
| `evals/config/` | Model accessors, dataset paths, `evals/reports`, and the 0.05 score drop. Re-exports `llm.py`. |
| `evals/tests/` | Pytest. One test per case and group, plus synthesized and red-team. |
| `evals/conftest.py` | Opens one timestamped report for the pytest session. |
| `evals/reports/` | One `YYYYMMDDTHHMMSSZ.jsonl` per run. `baseline.jsonl` is the accepted regression bar. |
| `evals/__main__.py` | `python -m evals list`, `run`, and `baseline`. |
| `evals/test_*.py` | Thin entry points. Each one runs the matching metric group. |
| `pytest.ini` | Default run skips tests marked `slow`. |

## How a single-turn case is traced

`agent_instrumented.py` and `rag_agent.py` share the same DeepEval hooks:

1. `CallbackHandler()` captures every LangChain LLM and tool span.
2. `config={"callbacks": [deepeval_callback]}` on `invoke()` wires that handler in.
3. `update_current_trace(...)` sets `output`. The RAG agent also sets `retrieval_context` from the chunks it just retrieved.

DeepEval reads expected tools, expected output, and context from the trace. `evals/utils/targets.py` copies `expected_tools`, `expected_output`, and `context` onto that trace inside an `@observe` wrapper, using `get_current_golden()`.

The chatbot has no LangChain callback. `run_conversation` replays the thread, builds a `ConversationalTestCase` from the live replies, and passes it to `evaluate()`.

## Commands

```bash
python -m evals list
python -m evals run task-completion components
python -m evals run --all
python -m evals run --all --include-slow
python -m evals baseline
```

`--all` skips `synthesized` and `red-team`. Those two generate extra cases and spend many model calls. Run them by name when you want them.

A failed metric exits with status 1. An unknown group name, and `baseline` with an empty log, exit with status 2.

Each pytest session writes `evals/reports/YYYYMMDDTHHMMSSZ.jsonl`, named with the UTC start of that run. Earlier report files stay in the folder. When you want to keep a run, `python -m evals baseline` copies the newest report to `evals/reports/baseline.jsonl`. Later runs fail when a recorded case flips from pass to fail, or when a score drops by more than 0.05. No baseline is committed until you accept one.

The free tier for `gemini-3.1-flash-lite` allows 15 generate requests per minute. `llm.py` spaces calls 4.5 seconds apart. Run one `python -m evals` process at a time.
