import pytest

from evals.metrics import GROUPS, SLOW_GROUPS
from evals.utils.dataset import load_cases


def _pairs():
    pairs = []
    for case in load_cases():
        for tag in case.tags:
            if tag not in GROUPS:
                raise ValueError(f"Case {case.id!r} has unknown tag {tag!r}")
            marks = [getattr(pytest.mark, tag)]
            if tag in SLOW_GROUPS:
                marks.append(pytest.mark.slow)
            pairs.append(pytest.param(
                case,
                tag,
                id=f"{case.id}::{tag}",
                marks=marks,
            ))
    return pairs


@pytest.mark.parametrize("case,group", _pairs())
def test_case(case, group):
    from evals.utils.scores import gate
    from evals.utils.targets import run_case

    gate(case.id, group, run_case(case, group))
