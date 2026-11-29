from app.fulltext_plan import plan_fulltext


def test_mode_specific_fulltext_targets():
    papers = [
        {"ref_no": index, "title": f"Paper {index}", "cited_by_count": 100 - index}
        for index in range(1, 11)
    ]

    assert [entry.ref_no for entry in plan_fulltext("A", papers, {}).entries] == [1, 2, 3]
    assert len(plan_fulltext("B", papers, {}).entries) == 5
    assert len(plan_fulltext("C2", papers, {}).entries) == 5
    d_plan = plan_fulltext("D", papers, {})
    assert len(d_plan.entries) == 5
    assert d_plan.minimum_assets == 2
    assert d_plan.required_for_delivery is True


def test_d_plan_uses_preflight_refs_only():
    papers = [
        {"ref_no": index, "title": f"Paper {index}", "cited_by_count": 100 - index}
        for index in range(1, 11)
    ]

    plan = plan_fulltext("D", papers, {}, refs=[4, "2", 4, 0, "bad", 7, 8, 9, 10, 11])

    assert [entry.ref_no for entry in plan.entries] == [4, 2, 7, 8, 9, 10, 11]
    assert {entry.purpose for entry in plan.entries} == {"D_READING_CARD"}