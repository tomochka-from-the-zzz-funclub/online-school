from online_school.similarity.features import build_token_features, three_grams


def tokens_of(code: str, templates: tuple[str, ...] = ()):
    features = build_token_features(code, templates)
    return features


def test_comments_and_service_tokens_excluded():
    with_noise = tokens_of("x = 1  # комментарий\n\ny = 2\n")
    clean = tokens_of("x = 1\ny = 2\n")
    assert with_noise.grams == clean.grams
    assert with_noise.error is None


def test_template_lines_tracked_separately():
    template = "n = int(input())"
    code = template + "\nprint(n % 10)\n"
    features = tokens_of(code, (template,))
    assert features.template_grams, "template tokens must form their own grams"
    main_only = tokens_of("print(n % 10)\n")
    assert features.grams == main_only.grams


def test_empty_code_gives_empty_features():
    features = tokens_of("")
    assert features.is_empty
    assert features.token_count == 0
    assert features.grams == frozenset()


def test_tokenize_error_is_captured():
    broken = "value = int(input()\ntotal = 0\n"
    features = tokens_of(broken)
    assert features.error is not None
    assert "tokenize failed" in features.error
    assert features.grams == frozenset()


def test_line_by_gram_points_into_source():
    code = "value = int(input())\ntotal = 0\nwhile value > 0:\n    total += value\nprint(total)\n"
    features = tokens_of(code)
    lines = code.splitlines()
    assert features.grams
    for gram, line in features.line_by_gram.items():
        assert 1 <= line <= len(lines)
        assert lines[line - 1].strip() != ""


def test_three_grams_windows():
    assert three_grams(["a", "b", "c", "d"]) == frozenset({("a", "b", "c"), ("b", "c", "d")})
    assert three_grams(["a", "b"]) == frozenset()
