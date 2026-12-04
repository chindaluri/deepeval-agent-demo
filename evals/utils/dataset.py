"""Load tagged JSONL cases. QA adds a row; they do not add a Python function."""

import json
from dataclasses import dataclass

from evals.config import CONVERSATIONS_PATH, SINGLE_TURN_PATH

SINGLE_TURN_AGENTS = {"support", "rag"}
CHAT_AGENT = "chat"


@dataclass(frozen=True)
class Case:
    id: str
    agent: str
    tags: tuple[str, ...]
    input: str | None = None
    expected_output: str | None = None
    expected_tools: tuple[str, ...] = ()
    context: tuple[str, ...] = ()
    turns: tuple[str, ...] = ()
    chatbot_role: str | None = None
    expected_outcome: str | None = None


def _require(row: dict, field: str, path: str) -> None:
    if not row.get(field):
        raise ValueError(f"{path}: case {row.get('id', '?')!r} is missing {field}")


def _case_from_row(row: dict, path: str) -> Case:
    _require(row, "id", path)
    _require(row, "agent", path)
    tags = row.get("tags") or []
    if not tags:
        raise ValueError(f"{path}: case {row['id']!r} needs at least one tag")
    agent = row["agent"]
    if agent in SINGLE_TURN_AGENTS:
        _require(row, "input", path)
    elif agent == CHAT_AGENT:
        _require(row, "turns", path)
    else:
        raise ValueError(f"{path}: case {row['id']!r} has unknown agent {agent!r}")
    return Case(
        id=row["id"],
        agent=agent,
        tags=tuple(tags),
        input=row.get("input"),
        expected_output=row.get("expected_output"),
        expected_tools=tuple(row.get("expected_tools") or ()),
        context=tuple(row.get("context") or ()),
        turns=tuple(row.get("turns") or ()),
        chatbot_role=row.get("chatbot_role"),
        expected_outcome=row.get("expected_outcome"),
    )


def _read_jsonl(path: str) -> list[Case]:
    cases = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                cases.append(_case_from_row(json.loads(line), path))
    return cases


def load_cases() -> list[Case]:
    cases = _read_jsonl(SINGLE_TURN_PATH)
    cases.extend(_read_jsonl(CONVERSATIONS_PATH))
    ids = [case.id for case in cases]
    duplicates = {case_id for case_id in ids if ids.count(case_id) > 1}
    if duplicates:
        raise ValueError(f"Duplicate case ids: {', '.join(sorted(duplicates))}")
    return cases


def cases_for(tag: str) -> list[Case]:
    return [case for case in load_cases() if tag in case.tags]
