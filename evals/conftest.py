import pytest

from evals.utils.scores import begin_run


@pytest.fixture(scope="session", autouse=True)
def score_log():
    """Open a new timestamped report. Earlier report files stay put."""
    begin_run()
    yield
