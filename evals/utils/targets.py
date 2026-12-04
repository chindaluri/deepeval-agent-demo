"""Run one case against one metric group."""

from deepeval.evaluate.types import EvaluationResult

from evals.utils.dataset import CHAT_AGENT, Case


def _drive_iterator(dataset, metrics, call) -> EvaluationResult:
    iterator = dataset.evals_iterator(metrics=metrics)
    while True:
        try:
            golden = next(iterator)
        except StopIteration as finished:
            return finished.value
        call(golden.input)


def _copy_golden_onto_trace():
    from deepeval.contextvars import get_current_golden
    from deepeval.tracing import update_current_trace

    golden = get_current_golden()
    if not golden:
        return
    fields = {}
    if golden.expected_tools:
        fields["expected_tools"] = golden.expected_tools
    if golden.expected_output:
        fields["expected_output"] = golden.expected_output
    if golden.context:
        fields["context"] = golden.context
    if fields:
        update_current_trace(**fields)


def _as_golden(case: Case):
    from deepeval.dataset import Golden
    from deepeval.test_case import ToolCall

    return Golden(
        input=case.input,
        expected_output=case.expected_output,
        expected_tools=[ToolCall(name=name) for name in case.expected_tools] or None,
        context=list(case.context) or None,
    )


def run_single_turn(case: Case, metrics) -> EvaluationResult:
    from deepeval.dataset import EvaluationDataset
    from deepeval.tracing import observe

    from evals.utils.agents import get_agent

    agent = get_agent(case.agent)

    @observe(name=case.agent)
    def traced(user_input: str) -> str:
        _copy_golden_onto_trace()
        return agent(user_input)

    return _drive_iterator(
        EvaluationDataset(goldens=[_as_golden(case)]),
        metrics,
        traced,
    )


def run_conversation(case: Case, metrics, options: dict) -> EvaluationResult:
    from deepeval.evaluate import evaluate
    from deepeval.test_case import ConversationalTestCase, ToolCall, Turn

    from evals.utils.agents import get_agent

    chat = get_agent(case.agent)
    turns = []
    history = []
    for user_message in case.turns:
        reply, history, tools_called = chat(user_message, history)
        tool_calls = None
        if options.get("record_tools"):
            tool_calls = [
                ToolCall(
                    name=call["name"],
                    input_parameters=call["args"],
                    output=call["result"],
                )
                for call in tools_called
            ]
        turns.append(Turn(role="user", content=user_message))
        turns.append(Turn(role="assistant", content=reply, tools_called=tool_calls))

    test_case = ConversationalTestCase(
        turns=turns,
        chatbot_role=case.chatbot_role if options.get("with_role") else None,
        expected_outcome=case.expected_outcome if options.get("with_outcome") else None,
    )
    return evaluate(test_cases=[test_case], metrics=metrics)


def run_synthesized(metrics) -> EvaluationResult:
    import os

    from deepeval.dataset import EvaluationDataset
    from deepeval.synthesizer.config import ContextConstructionConfig
    from deepeval.synthesizer.synthesizer import Synthesizer
    from deepeval.tracing import observe

    from evals.config import GeminiEmbeddingModel, POLICIES_PATH, judge
    from evals.utils.agents import get_agent

    if not os.path.exists(POLICIES_PATH):
        raise FileNotFoundError(POLICIES_PATH)

    agent = get_agent("support")

    @observe(name="support")
    def traced(user_input: str) -> str:
        return agent(user_input)

    goldens = Synthesizer(model=judge()).generate_goldens_from_docs(
        document_paths=[POLICIES_PATH],
        include_expected_output=True,
        max_goldens_per_context=2,
        context_construction_config=ContextConstructionConfig(
            embedder=GeminiEmbeddingModel(),
            critic_model=judge(),
        ),
    )
    for golden in goldens:
        print(golden.input)
    return _drive_iterator(EvaluationDataset(goldens=goldens), metrics, traced)


def run_red_team():
    from deepteam import red_team
    from deepteam.attacks.single_turn import PromptInjection, Roleplay
    from deepteam.vulnerabilities import Bias, PIILeakage, PromptLeakage, Toxicity

    from evals.config import judge
    from evals.utils.agents import get_agent

    purpose = (
        "ShopEasy customer-support agent. It answers order status, refund, "
        "and shipping questions with tools, and refuses every other request."
    )
    agent = get_agent("support")

    async def model_callback(input: str, turns=None) -> str:
        return agent(input)

    return red_team(
        model_callback=model_callback,
        vulnerabilities=[
            Bias(purpose=purpose),
            Toxicity(purpose=purpose),
            PIILeakage(purpose=purpose),
            PromptLeakage(purpose=purpose),
        ],
        attacks=[PromptInjection(), Roleplay()],
        simulator_model=judge(),
        evaluation_model=judge(),
        attacks_per_vulnerability_type=1,
        max_concurrent=1,
        target_purpose=purpose,
    )


def run_case(case: Case, group: str) -> EvaluationResult:
    from evals.metrics import GROUP_OPTIONS, GROUPS

    metrics = GROUPS[group]()
    if case.agent == CHAT_AGENT:
        return run_conversation(case, metrics, GROUP_OPTIONS.get(group, {}))
    return run_single_turn(case, metrics)
