from app.quality_gates import GateResult, Issue, RepairEngine, run_rework


def test_rework_stops_on_pass_and_records_attempts():
    calls = []

    def operation(attempt, feedback):
        calls.append((attempt, feedback))
        if attempt == 0:
            return None, GateResult("ppt", "delivery", "fail", "PPT_STRUCTURE", "结构失败", True, True, 1, 2)
        return "ok", GateResult("ppt", "delivery", "pass", "OK", "通过", False, False, 2, 2)

    outcome = run_rework("delivery", operation, max_attempts=2)

    assert outcome.result == "ok"
    assert outcome.gate.status == "pass"
    assert [gate.status for gate in outcome.attempts] == ["fail", "pass"]
    assert calls[1][1] == "PPT_STRUCTURE: 结构失败"


def test_repair_engine_uses_l0_code_fix_and_writes_receipt(tmp_path):
    calls = []

    def fix_citation(issue, context):
        calls.append(issue.code)
        return {"body": "修正后的正文", "removed": 1}

    engine = RepairEngine(receipt_path=tmp_path / "repair_receipt.json")
    engine.register("CITATION_UNKNOWN", fix_citation, level=0, max_attempts=2)
    issue = Issue("CITATION_UNKNOWN", "writing", "quality", "引用不在池内", "body", ("[9]",), (9,))

    outcome = engine.repair(issue, {"body": "原正文"})

    assert outcome.status == "repaired"
    assert outcome.result["removed"] == 1
    assert calls == ["CITATION_UNKNOWN"]
    assert "CITATION_UNKNOWN" in (tmp_path / "repair_receipt.json").read_text(encoding="utf-8")


def test_repair_engine_escalates_after_max_attempts_without_generating_evidence(tmp_path):
    def still_broken(issue, context):
        return {"body": context["body"]}

    engine = RepairEngine(receipt_path=tmp_path / "repair_receipt.json")
    engine.register("QUOTE_NOT_VERBATIM", still_broken, level=0, max_attempts=2)
    issue = Issue("QUOTE_NOT_VERBATIM", "writing", "safety", "引文不符", "claim-1", (), (1,))

    outcome = engine.repair(issue, {"body": "原正文", "already_repaired": True})

    assert outcome.status == "blocked"
    assert outcome.action.level == 3
    assert "不得生成新证据" in outcome.receipt["policy"]