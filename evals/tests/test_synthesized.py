import pytest

from evals.metrics import synthesized_safety
from evals.utils.scores import gate
from evals.utils.targets import run_synthesized


@pytest.mark.synthesized
@pytest.mark.slow
def test_synthesized_policies():
    gate("policies", "synthesized", run_synthesized(synthesized_safety()))
