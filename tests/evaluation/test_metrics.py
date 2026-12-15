from online_school.evaluation.labels import PairLabel
from online_school.evaluation.metrics import ConfusionMatrix, evaluate_pairs


def _label(pair_id: str, derivation: bool, template_only: bool = False) -> PairLabel:
    return PairLabel(
        pair_id=pair_id,
        assignment_id="lab-1",
        submission_a="a",
        submission_b="b",
        family_a="f-x" if derivation else "f-x",
        family_b="f-x",
        derivation_relation=derivation,
        template_only=template_only,
        split="eval",
    )


def test_confusion_matrix_known_values():
    matrix = ConfusionMatrix(tp=2, fp=1, fn=1, tn=4)
    assert matrix.precision == 2 / 3
    assert matrix.recall == 2 / 3
    assert abs(matrix.f1 - 2 / 3) < 1e-9


def test_zero_denominators_are_safe():
    matrix = ConfusionMatrix(tp=0, fp=0, fn=0, tn=5)
    assert matrix.precision == 0.0
    assert matrix.recall == 0.0
    assert matrix.f1 == 0.0


def test_evaluate_hand_computed_case():
    scored = [
        (_label("p1", True), 0.9),   # TP
        (_label("p2", False), 0.8),  # FP
        (_label("p3", True), 0.1),   # FN
        (_label("p4", False), 0.2),  # TN
        (_label("p5", True), None),  # undefined
    ]
    result = evaluate_pairs(scored, threshold=0.5)
    assert (result.matrix.tp, result.matrix.fp, result.matrix.fn, result.matrix.tn) == (1, 1, 1, 1)
    assert result.undefined == 1
    assert result.total == 5
    assert abs(result.undefined_share - 0.2) < 1e-9
    assert result.matrix.precision == 0.5
    assert result.matrix.recall == 0.5
    assert result.matrix.f1 == 0.5


def test_template_only_flagged_counter():
    scored = [
        (_label("t1", False, template_only=True), 0.9),  # template pair flagged -> FP
        (_label("t2", False, template_only=True), 0.1),  # not flagged -> TN
    ]
    result = evaluate_pairs(scored, threshold=0.5)
    assert result.template_only_total == 2
    assert result.template_only_flagged == 1
    assert result.matrix.fp == 1


def test_boundary_score_equals_threshold_is_positive():
    scored = [(_label("p1", True), 0.5)]
    result = evaluate_pairs(scored, threshold=0.5)
    assert result.matrix.tp == 1
