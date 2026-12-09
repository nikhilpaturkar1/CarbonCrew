import random
from datetime import date, timedelta

import pytest

from carbon_crew.evidence import RANK, Item, grade
from carbon_crew.evidence_demo import EXPECTED, YEAR, invented_item, scenarios

START, END = YEAR  # 365 days


def doc(doc_id, start, end, *, documented=True, assumption=False, category="electricity"):
    return Item(doc_id, category, start, end, documented, assumption)


def test_scenarios_get_the_expected_grades() -> None:
    result = scenarios()
    assert {k: v.overall for k, v in result.items()} == {
        "Complete, all checked": "A",
        "Gas bill states no basis": "B",
        "Same invoice sent twice": "B",
        "Second-half electricity missing": "C",
        "Gas bill never provided": "C",
        "A model invents an electricity value": "C",
    }


def test_gaps_and_overlaps_are_listed_exactly() -> None:
    items = [doc("a", date(2025, 1, 1), date(2025, 3, 31)),
             doc("b", date(2025, 3, 15), date(2025, 6, 30))]
    category = grade(items, START, END, expected=["electricity"]).categories[0]

    assert [(g.start, g.end) for g in category.gaps] == [(date(2025, 7, 1), date(2025, 12, 31))]
    assert [(o.start, o.end) for o in category.overlaps] == [(date(2025, 3, 15), date(2025, 3, 31))]
    assert category.coverage == pytest.approx(181 / 365, abs=1e-4)


def test_threshold_boundaries() -> None:
    def covering(days: int) -> str:
        item = doc("x", START, START + timedelta(days=days - 1))
        return grade([item], START, END, expected=["electricity"]).overall

    assert covering(365) == "A"
    assert covering(274) == "B"  # 75.07 %
    assert covering(273) == "C"  # 74.79 %


def test_an_invented_value_cannot_earn_credit() -> None:
    item = invented_item()
    assert item.documented is False
    result = grade([item], START, END, expected=["electricity"])
    assert result.overall == "C" and result.categories[0].documents_needing_review == 1


def test_an_undocumented_item_never_improves_a_grade() -> None:
    rng = random.Random(0)
    for _ in range(300):
        items = []
        for i in range(rng.randint(0, 4)):
            start = START + timedelta(days=rng.randint(0, 364))
            end = min(END, start + timedelta(days=rng.randint(0, 200)))
            items.append(doc(f"d{i}", start, end, assumption=rng.random() < 0.3))
        extra = doc("bad", START, END, documented=False)
        before = grade(items, START, END, expected=["electricity"]).overall
        after = grade(items + [extra], START, END, expected=["electricity"]).overall
        assert RANK[after] >= RANK[before]


def test_missing_expected_category_is_graded_c_and_overall_is_the_worst() -> None:
    items = [doc("a", START, END)]
    result = grade(items, START, END, expected=EXPECTED)
    grades = {c.category: c.grade for c in result.categories}
    assert grades == {"electricity": "A", "natural_gas": "C"} and result.overall == "C"
    assert "not an audit or a certification" in result.statement


def test_unexpected_or_invalid_input_is_rejected() -> None:
    with pytest.raises(ValueError):
        grade([], END, START)
    with pytest.raises(ValueError):
        grade([], START, END)
