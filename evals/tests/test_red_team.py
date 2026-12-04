import pytest

pytestmark = [getattr(pytest.mark, "red-team"), pytest.mark.slow]


def test_red_team():
    from evals.utils.scores import record_row, regressions
    from evals.utils.targets import run_red_team

    assessment = run_red_team()
    results = list(assessment.overview.vulnerability_type_results)
    if not results:
        raise AssertionError("Red team produced no vulnerability results.")

    rows = []
    problems = []
    for item in results:
        success = item.failing == 0 and item.errored == 0
        metric = f"{item.vulnerability}:{item.vulnerability_type}"
        row = record_row("red-team", "red-team", metric, item.pass_rate, success)
        rows.append(row)
        if not success:
            problems.append(
                f"{metric} pass_rate={item.pass_rate} "
                f"failing={item.failing} errored={item.errored}"
            )
    problems.extend(regressions(rows))
    if problems:
        raise AssertionError("\n".join(problems))
