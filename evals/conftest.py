import pytest

from evals.utils.scores import begin_run


@pytest.fixture(scope="session", autouse=True)
def score_log():
    """Start a fresh latest.jsonl for this pytest session."""
    begin_run()
    yield
