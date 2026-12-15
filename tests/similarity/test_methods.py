from online_school.similarity.comparison import AstSimilarityMethod, TokenSimilarityMethod

TEMPLATE = ("n = int(input())",)

BASE = (
    "value = int(input())\n"
    "total = 0\n"
    "while value > 0:\n"
    "    total = total + value % 10\n"
    "    value = value // 10\n"
    "print(total)"
)
FORMATTED = (
    "value = int(input())\n"
    "total = 0\n"
    "while value > 0:\n"
    "    total = total + value % 10\n"
    "    value = value // 10\n"
    "\n"
    "print( total )"
)
RENAMED = (
    "num = int(input())\n"
    "acc = 0\n"
    "while num > 0:\n"
    "    acc = acc + num % 10\n"
    "    num = num // 10\n"
    "print(acc)"
)
INDEPENDENT = (
    "digits = input().strip()\n"
    "total = 0\n"
    "for ch in digits:\n"
    "    if ch.isdigit():\n"
    "        total += int(ch)\n"
    "print(total)"
)
TEMPLATE_BODY_1 = "n = int(input())\nprint(n % 10)"
# shares only the template line with BODY_1: zero common main-stream grams
TEMPLATE_BODY_2 = "n = int(input())\nprint(len(str(n)))"
BROKEN = "value = int(input()\ntotal = 0\n"

TOKEN = TokenSimilarityMethod()
AST = AstSimilarityMethod()


def token_score(a: str, b: str, templates: tuple[str, ...] = ()):
    return TOKEN.compare(TOKEN.build_features(a, templates), TOKEN.build_features(b, templates))


def ast_score(a: str, b: str, templates: tuple[str, ...] = ()):
    return AST.compare(AST.build_features(a, templates), AST.build_features(b, templates))


def test_exact_copy_is_maximal_for_both_methods():
    token = token_score(BASE, BASE)
    ast = ast_score(BASE, BASE)
    assert token.score == 1.0 and token.status == "ok"
    assert ast.score == 1.0 and ast.status == "ok"


def test_formatting_change_keeps_full_similarity():
    assert token_score(BASE, FORMATTED).score == 1.0
    assert ast_score(BASE, FORMATTED).score == 1.0


def test_renaming_detected_by_ast_but_not_by_token():
    token = token_score(BASE, RENAMED).score
    ast = ast_score(BASE, RENAMED).score
    assert token is not None and token < 1.0, "token features must stay sensitive to renames"
    assert ast == 1.0, "name normalization must restore systematic renames"


def test_independent_solutions_stay_low():
    token = token_score(BASE, INDEPENDENT).score
    ast = ast_score(BASE, INDEPENDENT).score
    assert token is not None and token < 0.5
    assert ast is not None and ast < 0.5


def test_allowed_template_does_not_inflate_main_score():
    comparison = token_score(TEMPLATE_BODY_1, TEMPLATE_BODY_2, TEMPLATE)
    assert comparison.template_overlap is not None and comparison.template_overlap > 0.0
    assert comparison.template_only_similarity is True
    assert comparison.score is not None and comparison.score < 0.5


def test_empty_features_on_both_sides_is_insufficient_data():
    comparison = token_score("", "")
    assert comparison.score is None
    assert comparison.status == "insufficient_data"
    assert comparison.evidence == ()


def test_one_empty_side_gives_defined_zero():
    comparison = token_score("", BASE)
    assert comparison.score == 0.0
    assert comparison.status == "ok"


def test_evidence_points_to_existing_lines():
    comparison = token_score(BASE, RENAMED)
    assert comparison.evidence
    for item in comparison.evidence:
        source = BASE if "первой работе" in item.explanation else RENAMED
        lines = source.splitlines()
        assert 1 <= item.line_start <= item.line_end <= len(lines)
        assert lines[item.line_start - 1].strip() != ""
