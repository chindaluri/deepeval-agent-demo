"""One adapter per agent. A new agent is one entry in AGENTS."""


def _support(user_input: str) -> str:
    from agent_instrumented import support_agent

    return support_agent(user_input)


def _rag(user_input: str) -> str:
    from rag_agent import rag_support_agent

    return rag_support_agent(user_input)


def _chat(user_message: str, history: list) -> tuple:
    from chatbot import chat

    return chat(user_message, history)


AGENTS = {
    "support": _support,
    "rag": _rag,
    "chat": _chat,
}


def get_agent(name: str):
    try:
        return AGENTS[name]
    except KeyError:
        known = ", ".join(AGENTS)
        raise KeyError(f"Unknown agent {name!r}. Known agents: {known}") from None
