from online_school.evaluation.labels import PairLabel
from online_school.evaluation.threshold import tune_threshold


def _label(pair_id: str, derivation: bool) -> PairLabel:
    return PairLabel(pair_id, "lab-1", "a", "b", "f-x", "f-x", derivation, False, "tuning")


def _sample(score: float, derivation: bool):
    return (_label(f"p-{score}-{derivation}", derivation), score)


def _raises_value_error(callable_):
    try:
        callable_()
    except ValueError:
        return True
    return False


def test_perfect_separation_gives_f1_one():
    scored = [_sample(0.9, True), _sample(0.8, True), _sample(0.2, False), _sample(0.1, False)]
    report = tune_threshold(scored)
    assert report.best_f1 == 1.0
    assert 0.2 < report.threshold < 0.8


def test_tie_resolved_to_lowest_threshold():
    scored = [_sample(0.6, True), _sample(0.4, False)]
    report = tune_threshold(scored)
    assert report.best_f1 == 1.0
    assert report.threshold == 0.5, "on equal F1 the lowest threshold wins"


def test_empty_scores_rejected():
    assert _raises_value_error(lambda: tune_threshold([(_label("p1", True), None)]))


def test_grid_is_deterministic():
    scored = [_sample(0.9, True), _sample(0.2, False)]
    first = tune_threshold(scored)
    second = tune_threshold(scored)
    assert first.threshold == second.threshold
    assert first.grid == second.grid
