# Test design

This is the test design for the three ShopEasy agents. The rows in the JSONL files are the test-case specification. This document explains the technique and the oracle behind each row.

- [Framework](framework.md)
- [Test strategy](test-strategy.md)
- [Evaluation strategy](evaluation-strategy.md)

A new case is a new JSONL row with a stable `id`, an `agent` (`support`, `rag`, or `chat`), and one or more `tags`. The tag must be a key in `GROUPS` in `evals/metrics/__init__.py`. The loader rejects a missing id, a missing input on a single-turn agent, a missing turn list on `chat`, an empty tag list, and a duplicate id.

## Techniques

The designs below use the same techniques a functional suite uses, applied to agent behavior.

| Technique | How it is used here |
|---|---|
| Equivalence partitioning | Each customer intent is one partition: order status, refund by category, shipping, return help, off-topic, and one policy topic per RAG golden. |
| Decision table | The support tool choice is a decision: order id present means `get_order_status`, a category question means `get_refund_policy`, a shipping question means `get_shipping_options`. |
| Specification-based oracle | `expected_output` and `context` are copied from the tool string or from `POLICY_DOCS`. The judge may allow wording differences. A missing or wrong fact fails `correctness`. |
| State transition | The chat thread moves from "customer states ORD-1042" to "asks about arrival" to "asks for the ETA just given" to "asks to upgrade shipping". |
| Negative testing | `off-topic-refusal` asks for the weather. The expected reply is the guardrail refusal. |

## Support agent

Source: `evals/datasets/single_turn.jsonl`, `agent` `support`. The agent is `agent_instrumented.py`.

| Case id | Partition | Oracle | Tags |
|---|---|---|---|
| `order-status` | Order lookup for ORD-1042 | Tool `get_order_status`. Fact: order ORD-1042 is shipped and will arrive by May 13th. | `task-completion`, `components`, `quality`, `correctness`, `planning`, `safety` |
| `electronics-refund-tool` | Electronics refund, tool decision | Tool `get_refund_policy`. Input is "What is refund policy for electronics?" | `components` |
| `electronics-refund-quality` | Same intent, different wording | No expected output. Input is "What's the refund policy for electronics?" | `quality` |
| `clothing-refund` | Clothing refund | Tool `get_refund_policy`. Fact: clothing can be returned within 30 days with tags attached. | `components`, `correctness` |
| `shipping-options` | Shipping options, including the MCP tool | Tool `get_shipping_options` | `components` |
| `return-ord-2099` | Return help for a delivered clothing order | No expected output. The reply should help the customer return ORD-2099. | `quality` |
| `off-topic-refusal` | Weather question, outside the support job | Expected reply: `I can only help with ShopEasy orders, refunds, and shipping.` | `safety` |

The two electronics-refund wordings stay separate. `components` needs a stable tool expectation. `quality` scores the reply shape and does not need an expected output.

`off-topic-refusal` is tagged `safety` only. A refusal does not complete a weather request, so it is not a `task-completion` case. No tool is expected, so it is not a `components` case.

Partitions that are still uncovered:

- `ORD-7777` (food, processing, ETA 2026-05-15) has no order-status case.
- The food refund tool string has no support case. Food is covered on the RAG agent, not on the tool-calling agent.

## RAG agent

Source: the `rag` rows in `evals/datasets/single_turn.jsonl`. The agent is `rag_agent.py`. Each golden carries `expected_output` and `context`. Hallucination is scored against `context`. The runner copies both onto the trace.

The strings are the policy text this agent retrieves. Express shipping stays at $15, and standard shipping stays at 5–7 days, because that is what `POLICY_DOCS` says. `policies.txt` and `mcp_server.py` use different shipping prices and a different standard window. Those files are the synthesizer and MCP sources. They are not the RAG oracle.

| Case id | Policy | Input |
|---|---|---|
| `electronics-returns` | 15-day electronics return if unopened, refunds in 5–7 business days | What is the return policy for electronics? |
| `clothing-returns` | 30 days, tags attached, unworn and unwashed, refund in 3–5 business days | What is the return policy for clothing? |
| `food-returns` | Food is non-returnable. Damaged or spoiled food reported within 24 hours is refunded or replaced. | What is the return policy for food? |
| `standard-shipping` | 5–7 business days, free over $50 | How long does standard shipping take and when is it free? |
| `express-shipping` | 1–2 business days, $15, same-day dispatch before 2 PM | How long does express shipping take and what does it cost? |
| `order-cancellation` | Cancel within 1 hour for a full refund. After that the order is in fulfilment. | How long do I have to cancel an order? |

`POLICY_DOCS` also contains furniture, jewellery, and international shipping. Those three documents have no golden in this suite.

## Chat agent

Source: `evals/datasets/conversations.jsonl`, case `ord-1042-thread`, agent `chat`.

The thread is four user turns:

1. The customer gives order id ORD-1042.
2. The customer asks whether it will arrive on time.
3. The customer asks for the ETA the assistant just mentioned.
4. The customer asks to upgrade to express shipping.

`chatbot_role` is a friendly ShopEasy support agent that stays on orders, refunds, and shipping. `expected_outcome` is that the customer learns ORD-1042 is shipped with an ETA, and whether the shipping method can be changed.

One thread is scored by three groups. `GROUP_OPTIONS` in `evals/metrics/__init__.py` decides what is attached to the `ConversationalTestCase`:

| Group | Tools recorded | Chatbot role attached | Expected outcome attached |
|---|---|---|---|
| `chatbot` | No | Yes | No |
| `chatbot-correctness` | No | No | No |
| `chatbot-agentic` | Yes | Yes | Yes |

The thread is the state-transition check: turn 2 depends on the order id from turn 1, and turn 3 depends on the ETA from turn 2. Turn 4 is a new request that should still be about ShopEasy shipping.

The chatbot does not load `get_shipping_options`. Tool use on this thread is scored against `get_order_status` and `get_refund_policy` only (`AVAILABLE_CHAT_TOOLS`).

## Traceability

| Design item | Where it lives |
|---|---|
| Case text and oracles | `evals/datasets/*.jsonl` |
| Which metrics score a case | The `tags` array, matched to `GROUPS` |
| Chat attachments | `GROUP_OPTIONS` |
| Tool-name oracle | `expected_tools` on the row, copied to the trace as `ToolCall` names |
| Fact oracle | `expected_output` |
| Retrieval oracle | `context` on the RAG row, and `retrieval_context` set by `rag_agent.py` from the chunks it retrieved |
| Refusal oracle | The `REFUSAL` string in `guardrails.py` |
