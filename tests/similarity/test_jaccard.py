from online_school.similarity.jaccard import jaccard


def test_identical_sets_give_one():
    grams = frozenset({("a", "b", "c")})
    assert jaccard(grams, grams) == 1.0


def test_disjoint_sets_give_zero():
    assert jaccard(frozenset({("a", "b", "c")}), frozenset({("d", "e", "f")})) == 0.0


def test_empty_union_is_insufficient_data():
    assert jaccard(frozenset(), frozenset()) is None


def test_partial_overlap_known_value():
    a = frozenset({("a",), ("b",), ("c",)})
    b = frozenset({("a",), ("b",), ("d",)})
    # |A ∩ B| = 2, |A ∪ B| = 4
    assert abs(jaccard(a, b) - 2 / 4) < 1e-9


def test_symmetric():
    a = frozenset({("a",), ("b",)})
    b = frozenset({("b",), ("c",)})
    assert jaccard(a, b) == jaccard(b, a)
