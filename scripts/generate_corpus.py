"""Deterministic generator of the lab-2 study corpus.

Creates data/corpus/ with:
  assignments.json      - assignments with allowed template lines
  submissions.jsonl     - submissions in the lab-1 intake schema (exact fields only)
  provenance.json       - submission_id -> {family_id, variant, derived_from, note}
  pairs.jsonl           - labeled same-assignment cross-student pairs
  corpus_manifest.json  - seed, counts, family split, label semantics, resubmissions

Label semantics (origin of an example, not a plagiarism verdict):
  derivation_relation=true  - both submissions come from the same original solution
                              (same family_id);
  template_only=true        - families differ, but both submissions are built on the
                              allowed template, so the template is their only common
                              origin;
  otherwise                 - independent origins (negative for derivation detection).

The family split (tuning/eval) is recorded per family in the manifest; a pair
belongs to a split only when both of its families belong to it, otherwise it is
cross_split and is excluded from threshold tuning and final evaluation.

Run: python3 scripts/generate_corpus.py
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED = 42
CORPUS_DIR = Path(__file__).resolve().parent.parent / "data" / "corpus"
MOSCOW_TZ = timezone(timedelta(hours=3))

TEMPLATE_LAB1 = ["# Лабораторная 1. Сумма цифр числа", "n = int(input())"]
TEMPLATE_LAB2 = ["# Лабораторная 2. Частотный словарь", "text = input()"]
TEMPLATE_LAB3 = ["# Лабораторная 3. Скобочные последовательности", "sequence = input()"]


@dataclass
class CorpusSubmission:
    submission_id: str
    student_id: str
    assignment_id: str
    submitted_at: datetime
    text: str
    code: str
    family_id: str
    variant: str
    derived_from: str | None
    note: str


def _submissions_lab1() -> list[CorpusSubmission]:
    base_a = (
        "value = int(input())\n"
        "total = 0\n"
        "while value > 0:\n"
        "    total = total + value % 10\n"
        "    value = value // 10\n"
        "print(total)"
    )
    base_b = (
        "digits = input().strip()\n"
        "total = 0\n"
        "for ch in digits:\n"
        "    if ch.isdigit():\n"
        "        total += int(ch)\n"
        "print(total)"
    )
    base_c = (
        "def digit_sum(value):\n"
        "    if value < 10:\n"
        "        return value\n"
        "    return value % 10 + digit_sum(value // 10)\n"
        "\n"
        "print(digit_sum(int(input())))"
    )
    copy_a = base_a
    format_a = (
        "value = int(input())\n"
        "total = 0\n"
        "while value > 0:\n"
        "    total = total + value % 10\n"
        "    value = value // 10\n"
        "\n"
        "print( total )"
    )
    rename_a = (
        "num = int(input())\n"
        "acc = 0\n"
        "while num > 0:\n"
        "    acc = acc + num % 10\n"
        "    num = num // 10\n"
        "print(acc)"
    )
    resubmission_a = (
        "value = int(input())\n"
        "if value == 0:\n"
        "    print(0)\n"
        "else:\n"
        "    total = 0\n"
        "    while value > 0:\n"
        "        total = total + value % 10\n"
        "        value = value // 10\n"
        "    print(total)"
    )
    rename_b = (
        "number = input().strip()\n"
        "acc = 0\n"
        "for symbol in number:\n"
        "    if symbol.isdigit():\n"
        "        acc += int(symbol)\n"
        "print(acc)"
    )
    format_c = (
        "def digit_sum(value):\n"
        "    if value < 10:\n"
        "        return value\n"
        "    return value % 10 + digit_sum(value // 10)\n"
        "print( digit_sum(int(input())) )"
    )
    template_1 = TEMPLATE_LAB1[0] + "\n" + TEMPLATE_LAB1[1] + "\nprint(n % 10)"
    template_2 = TEMPLATE_LAB1[0] + "\n" + TEMPLATE_LAB1[1] + "\nprint(n // 10)"
    template_3 = TEMPLATE_LAB1[0] + "\nN = int(input())\nprint(N % 100)"
    broken = (
        "value = int(input()\n"
        "total = 0\n"
        "while value > 0:"
    )
    day = datetime(2026, 11, 20, 10, 0, 0, tzinfo=MOSCOW_TZ)
    return [
        CorpusSubmission("sub-101", "student-101", "lab-001", day, "Цикл с делением", base_a, "f-lab1-a", "base", None, "Исходное решение семьи A"),
        CorpusSubmission("sub-101b", "student-101", "lab-001", day + timedelta(days=1, hours=3), "Цикл с делением, учтён ноль", resubmission_a, "f-lab1-a", "resubmission", "sub-101", "Повторная сдача того же студента: добавлена ветка нуля"),
        CorpusSubmission("sub-102", "student-102", "lab-001", day + timedelta(hours=1), "Цикл с делением", copy_a, "f-lab1-a", "copy", "sub-101", "Точная копия base семьи A"),
        CorpusSubmission("sub-103", "student-103", "lab-001", day + timedelta(hours=2), "Цикл с делением", format_a, "f-lab1-a", "formatting", "sub-101", "Изменено форматирование: пустая строка и пробелы в print"),
        CorpusSubmission("sub-104", "student-104", "lab-001", day + timedelta(hours=4), "Цикл с делением", rename_a, "f-lab1-a", "renamed", "sub-101", "Переименованы переменные value->num, total->acc"),
        CorpusSubmission("sub-105", "student-105", "lab-001", day + timedelta(hours=5), "Строковый проход", base_b, "f-lab1-b", "base", None, "Независимое решение семьи B"),
        CorpusSubmission("sub-106", "student-106", "lab-001", day + timedelta(hours=6), "Строковый проход", rename_b, "f-lab1-b", "renamed", "sub-105", "Переименованы переменные digits->number, ch->symbol, total->acc"),
        CorpusSubmission("sub-107", "student-107", "lab-001", day + timedelta(hours=7), "Строковый проход", base_b, "f-lab1-b", "copy", "sub-105", "Точная копия base семьи B"),
        CorpusSubmission("sub-108", "student-108", "lab-001", day + timedelta(hours=8), "Рекурсия", base_c, "f-lab1-c", "base", None, "Независимое решение семьи C"),
        CorpusSubmission("sub-109", "student-109", "lab-001", day + timedelta(hours=9), "Рекурсия", base_c, "f-lab1-c", "copy", "sub-108", "Точная копия base семьи C"),
        CorpusSubmission("sub-110", "student-110", "lab-001", day + timedelta(hours=10), "Рекурсия", format_c, "f-lab1-c", "formatting", "sub-108", "Изменено форматирование: убрана пустая строка, пробелы в print"),
        CorpusSubmission("sub-111", "student-111", "lab-001", day + timedelta(hours=11), "Решение на шаблоне", template_1, "f-lab1-tpl-1", "template_base", None, "Разрешённый шаблон без изменений + простое тело"),
        CorpusSubmission("sub-112", "student-112", "lab-001", day + timedelta(hours=12), "Решение на шаблоне", template_2, "f-lab1-tpl-2", "template_base", None, "Разрешённый шаблон без изменений + простое тело"),
        CorpusSubmission("sub-113", "student-113", "lab-001", day + timedelta(hours=13), "Решение на шаблоне", template_3, "f-lab1-tpl-3", "template_base", None, "Строка шаблона набрана с большой буквы (N = int(input())) и не совпадает с разрешённой дословно"),
        CorpusSubmission("sub-114", "student-114", "lab-001", day + timedelta(hours=14), "Незаконченная вставка", broken, "f-lab1-broken", "broken", None, "Код с SyntaxError: незакрытая скобка и обрыв"),
    ]


def _submissions_lab2() -> list[CorpusSubmission]:
    base_a = (
        "words = input().lower().split()\n"
        "counts = {}\n"
        "for word in words:\n"
        "    counts[word] = counts.get(word, 0) + 1\n"
        "for word in sorted(counts):\n"
        "    print(word, counts[word])"
    )
    resubmission_a = (
        "words = input().lower().split()\n"
        "counts = {}\n"
        "for word in words:\n"
        "    counts[word] = counts.get(word, 0) + 1\n"
        "if not counts:\n"
        "    print('нет слов')\n"
        "for word in sorted(counts):\n"
        "    print(word, counts[word])"
    )
    rename_a = (
        "tokens = input().lower().split()\n"
        "freq = {}\n"
        "for token in tokens:\n"
        "    freq[token] = freq.get(token, 0) + 1\n"
        "for token in sorted(freq):\n"
        "    print(token, freq[token])"
    )
    base_b = (
        "line = input()\n"
        "stat = {}\n"
        "for item in line.split():\n"
        "    if item in stat:\n"
        "        stat[item] = stat[item] + 1\n"
        "    else:\n"
        "        stat[item] = 1\n"
        "ordered = sorted(stat.items())\n"
        "for key, value in ordered:\n"
        "    print(key, value)"
    )
    format_b = (
        "line = input()\n"
        "stat = {}\n"
        "\n"
        "for item in line.split():\n"
        "    if item in stat:\n"
        "        stat[item] = stat[item] + 1\n"
        "    else:\n"
        "        stat[item] = 1\n"
        "\n"
        "ordered = sorted(stat.items())\n"
        "for key, value in ordered:\n"
        "    print(key, value)"
    )
    template_1 = TEMPLATE_LAB2[0] + "\n" + TEMPLATE_LAB2[1] + "\nprint(len(text.split()))"
    template_2 = TEMPLATE_LAB2[0] + "\n" + TEMPLATE_LAB2[1] + "\nprint(text.upper())"
    broken = (
        "words = input().lower().split()\n"
        "counts = {}\n"
        "for word in words\n"
        "    counts[word] = 1\n"
        "print(counts)"
    )
    day = datetime(2026, 11, 27, 10, 0, 0, tzinfo=MOSCOW_TZ)
    return [
        CorpusSubmission("sub-201", "student-201", "lab-002", day, "Словарь и get", base_a, "f-lab2-a", "base", None, "Исходное решение семьи A"),
        CorpusSubmission("sub-201b", "student-201", "lab-002", day + timedelta(days=1, hours=2), "Словарь и get, пустой ввод", resubmission_a, "f-lab2-a", "resubmission", "sub-201", "Повторная сдача: добавлена ветка пустого ввода"),
        CorpusSubmission("sub-202", "student-202", "lab-002", day + timedelta(hours=1), "Словарь и get", base_a, "f-lab2-a", "copy", "sub-201", "Точная копия base семьи A"),
        CorpusSubmission("sub-203", "student-203", "lab-002", day + timedelta(hours=3), "Словарь и get", rename_a, "f-lab2-a", "renamed", "sub-201", "Переименованы переменные words->tokens, counts->freq, word->token"),
        CorpusSubmission("sub-204", "student-204", "lab-002", day + timedelta(hours=4), "Ручные ветки", base_b, "f-lab2-b", "base", None, "Независимое решение семьи B"),
        CorpusSubmission("sub-205", "student-205", "lab-002", day + timedelta(hours=5), "Ручные ветки", format_b, "f-lab2-b", "formatting", "sub-204", "Изменено форматирование: добавлены пустые строки"),
        CorpusSubmission("sub-206", "student-206", "lab-002", day + timedelta(hours=6), "Ручные ветки", base_b, "f-lab2-b", "copy", "sub-204", "Точная копия base семьи B"),
        CorpusSubmission("sub-207", "student-207", "lab-002", day + timedelta(hours=7), "Решение на шаблоне", template_1, "f-lab2-tpl-1", "template_base", None, "Разрешённый шаблон + простое тело"),
        CorpusSubmission("sub-208", "student-208", "lab-002", day + timedelta(hours=8), "Решение на шаблоне", template_2, "f-lab2-tpl-2", "template_base", None, "Разрешённый шаблон + простое тело"),
        CorpusSubmission("sub-209", "student-209", "lab-002", day + timedelta(hours=9), "Незаконченная вставка", broken, "f-lab2-broken", "broken", None, "Код с SyntaxError: пропущено двоеточие"),
    ]


def _submissions_lab3() -> list[CorpusSubmission]:
    base_a = (
        "stack = []\n"
        "line = input()\n"
        "match = {')': '(', ']': '[', '}': '{'}\n"
        "valid = True\n"
        "for ch in line:\n"
        "    if ch in '([{':\n"
        "        stack.append(ch)\n"
        "    elif ch in ')]}':\n"
        "        if not stack or stack.pop() != match[ch]:\n"
        "            valid = False\n"
        "            break\n"
        "print('valid' if valid and not stack else 'invalid')"
    )
    resubmission_a = (
        "stack = []\n"
        "line = input()\n"
        "match = {')': '(', ']': '[', '}': '{'}\n"
        "valid = True\n"
        "for ch in line:\n"
        "    if ch in '([{':\n"
        "        stack.append(ch)\n"
        "    elif ch in ')]}':\n"
        "        if not stack or stack.pop() != match[ch]:\n"
        "            valid = False\n"
        "            break\n"
        "if valid and not stack:\n"
        "    print('valid')\n"
        "else:\n"
        "    print('invalid')"
    )
    base_b = (
        "line = input()\n"
        "depth = 0\n"
        "valid = True\n"
        "for symbol in line:\n"
        "    if symbol == '(':\n"
        "        depth += 1\n"
        "    elif symbol == ')':\n"
        "        depth -= 1\n"
        "        if depth < 0:\n"
        "            valid = False\n"
        "            break\n"
        "print('valid' if valid and depth == 0 else 'invalid')"
    )
    rename_b = (
        "data = input()\n"
        "counter = 0\n"
        "ok = True\n"
        "for ch in data:\n"
        "    if ch == '(':\n"
        "        counter += 1\n"
        "    elif ch == ')':\n"
        "        counter -= 1\n"
        "        if counter < 0:\n"
        "            ok = False\n"
        "            break\n"
        "print('valid' if ok and counter == 0 else 'invalid')"
    )
    format_b = (
        "line = input()\n"
        "\n"
        "depth = 0\n"
        "valid = True\n"
        "for symbol in line:\n"
        "    if symbol == '(':\n"
        "        depth += 1\n"
        "    elif symbol == ')':\n"
        "        depth -= 1\n"
        "        if depth < 0:\n"
        "            valid = False\n"
        "            break\n"
        "\n"
        "print( 'valid' if valid and depth == 0 else 'invalid' )"
    )
    template_1 = TEMPLATE_LAB3[0] + "\n" + TEMPLATE_LAB3[1] + "\nprint(sequence.count('(') == sequence.count(')'))"
    template_2 = TEMPLATE_LAB3[0] + "\n" + TEMPLATE_LAB3[1] + "\nprint(sequence.startswith('('))"
    template_3 = TEMPLATE_LAB3[0] + "\n" + TEMPLATE_LAB3[1] + "\nprint(len(sequence) % 2 == 0)"
    day = datetime(2026, 12, 4, 10, 0, 0, tzinfo=MOSCOW_TZ)
    return [
        CorpusSubmission("sub-301", "student-301", "lab-003", day, "Стек", base_a, "f-lab3-a", "base", None, "Исходное решение семьи A"),
        CorpusSubmission("sub-301b", "student-301", "lab-003", day + timedelta(days=2, hours=1), "Стек, явные ветки", resubmission_a, "f-lab3-a", "resubmission", "sub-301", "Повторная сдача: тернарник заменён на if/else"),
        CorpusSubmission("sub-302", "student-302", "lab-003", day + timedelta(hours=1), "Стек", base_a, "f-lab3-a", "copy", "sub-301", "Точная копия base семьи A"),
        CorpusSubmission("sub-303", "student-303", "lab-003", day + timedelta(hours=2), "Счётчик глубины", base_b, "f-lab3-b", "base", None, "Независимое решение семьи B (только круглые скобки)"),
        CorpusSubmission("sub-304", "student-304", "lab-003", day + timedelta(hours=3), "Счётчик глубины", rename_b, "f-lab3-b", "renamed", "sub-303", "Переименованы переменные depth->counter, line->data, symbol->ch, valid->ok"),
        CorpusSubmission("sub-305", "student-305", "lab-003", day + timedelta(hours=4), "Счётчик глубины", format_b, "f-lab3-b", "formatting", "sub-303", "Изменено форматирование: пустые строки и пробелы в print"),
        CorpusSubmission("sub-306", "student-306", "lab-003", day + timedelta(hours=5), "Решение на шаблоне", template_1, "f-lab3-tpl-1", "template_base", None, "Разрешённый шаблон + простое тело"),
        CorpusSubmission("sub-307", "student-307", "lab-003", day + timedelta(hours=6), "Решение на шаблоне", template_2, "f-lab3-tpl-2", "template_base", None, "Разрешённый шаблон + простое тело"),
        CorpusSubmission("sub-308", "student-308", "lab-003", day + timedelta(hours=7), "Решение на шаблоне", template_3, "f-lab3-tpl-3", "template_base", None, "Разрешённый шаблон + простое тело"),
        CorpusSubmission("sub-309", "student-309", "lab-003", day + timedelta(hours=8), "Пустая сдача", "", "f-lab3-empty", "empty", None, "Код отсутствует: признаки пустые"),
    ]


TUNING_FAMILIES = {
    "f-lab1-a", "f-lab1-c", "f-lab1-tpl-1", "f-lab1-tpl-3",
    "f-lab2-a", "f-lab3-b", "f-lab3-empty",
}
ASSIGNMENTS = [
    {
        "assignment_id": "lab-001",
        "title": "Сумма цифр числа",
        "requirements": ["Код должен быть представлен текстом", "Решение читает число из стандартного ввода"],
        "allowed_templates": TEMPLATE_LAB1,
    },
    {
        "assignment_id": "lab-002",
        "title": "Частотный словарь слов",
        "requirements": ["Код должен быть представлен текстом", "Слова выводятся в алфавитном порядке"],
        "allowed_templates": TEMPLATE_LAB2,
    },
    {
        "assignment_id": "lab-003",
        "title": "Проверка скобочной последовательности",
        "requirements": ["Код должен быть представлен текстом", "Ответ valid/invalid"],
        "allowed_templates": TEMPLATE_LAB3,
    },
]


def family_split(family_id: str) -> str:
    return "tuning" if family_id in TUNING_FAMILIES else "eval"


def build_pairs(submissions: list[CorpusSubmission], provenance: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    by_assignment: dict[str, list[CorpusSubmission]] = {}
    for submission in submissions:
        by_assignment.setdefault(submission.assignment_id, []).append(submission)
    pairs: list[dict[str, object]] = []
    for assignment_id in sorted(by_assignment):
        group = sorted(by_assignment[assignment_id], key=lambda item: item.submission_id)
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a.student_id == b.student_id:
                    continue  # self-match excluded; resubmissions handled separately
                same_family = a.family_id == b.family_id
                template_only = not same_family and a.variant == "template_base" and b.variant == "template_base"
                splits = {family_split(a.family_id), family_split(b.family_id)}
                split = splits.pop() if len(splits) == 1 else "cross_split"
                pairs.append({
                    "pair_id": f"{a.submission_id}__{b.submission_id}",
                    "assignment_id": assignment_id,
                    "submission_a": a.submission_id,
                    "submission_b": b.submission_id,
                    "student_a": a.student_id,
                    "student_b": b.student_id,
                    "family_a": a.family_id,
                    "family_b": b.family_id,
                    "derivation_relation": same_family,
                    "template_only": template_only,
                    "split": split,
                })
    pairs.sort(key=lambda item: (item["assignment_id"], item["pair_id"]))
    assert provenance, "provenance must be provided"
    return pairs


def repeated_versions(submissions: list[CorpusSubmission]) -> list[dict[str, object]]:
    grouped: dict[tuple[str, str], list[str]] = {}
    for submission in submissions:
        grouped.setdefault((submission.student_id, submission.assignment_id), []).append(submission.submission_id)
    rows = []
    for (student_id, assignment_id), ids in sorted(grouped.items()):
        if len(ids) > 1:
            rows.append({"student_id": student_id, "assignment_id": assignment_id, "submission_ids": sorted(ids)})
    return rows


def main() -> None:
    submissions = _submissions_lab1() + _submissions_lab2() + _submissions_lab3()
    provenance = {
        item.submission_id: {
            "family_id": item.family_id,
            "variant": item.variant,
            "derived_from": item.derived_from,
            "note": item.note,
        }
        for item in submissions
    }
    pairs = build_pairs(submissions, provenance)
    template_pairs = sum(1 for pair in pairs if pair["template_only"])
    derivation_pairs = sum(1 for pair in pairs if pair["derivation_relation"])
    split_counts: dict[str, int] = {}
    for pair in pairs:
        split_counts[pair["split"]] = split_counts.get(pair["split"], 0) + 1

    manifest = {
        "seed": SEED,
        "generator": "scripts/generate_corpus.py",
        "counts": {
            "submissions": len(submissions),
            "unique_students": len({item.student_id for item in submissions}),
            "pairs": len(pairs),
            "derivation_relation_pairs": derivation_pairs,
            "template_only_pairs": template_pairs,
            "assignments": len(ASSIGNMENTS),
            "split": split_counts,
        },
        "label_semantics": {
            "derivation_relation": "оба варианта происходят из одного исходного решения (одинаковый family_id)",
            "template_only": "семьи различны, оба решения построены на разрешённом шаблоне задания: шаблон - единственное общее происхождение",
            "negative": "семьи различны и хотя бы одно решение не построено на шаблоне",
            "note": "метки описывают происхождение примера, а не вердикт о плагиате",
        },
        "split": {
            "rule": "пары попадают в tuning/eval только когда обе семьи из одного набора; иначе cross_split и исключаются из настройки и оценки",
            "tuning_families": sorted(TUNING_FAMILIES),
            "eval_families": sorted({item.family_id for item in submissions} - TUNING_FAMILIES),
        },
        "repeated_versions": repeated_versions(submissions),
    }

    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    (CORPUS_DIR / "assignments.json").write_text(json.dumps(ASSIGNMENTS, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (CORPUS_DIR / "submissions.jsonl").open("w", encoding="utf-8") as file:
        for item in submissions:
            row = {
                "submission_id": item.submission_id,
                "student_id": item.student_id,
                "assignment_id": item.assignment_id,
                "submitted_at": item.submitted_at.isoformat(),
                "text": item.text,
                "code": item.code,
                "ai_declaration": False,
            }
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (CORPUS_DIR / "pairs.jsonl").open("w", encoding="utf-8") as file:
        for pair in pairs:
            file.write(json.dumps(pair, ensure_ascii=False) + "\n")
    (CORPUS_DIR / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (CORPUS_DIR / "corpus_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
