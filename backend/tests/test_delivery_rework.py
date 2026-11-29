from types import SimpleNamespace

from app.delivery import DeliveryResult, DeliveryService


def test_deliver_with_rework_retries_once_then_passes(tmp_path):
    service = DeliveryService(tmp_path)
    results = [
        DeliveryResult(artifacts={}, clean=False, failures=["PPT 结构失败"], warnings=[]),
        DeliveryResult(artifacts={"ok": tmp_path / "ok"}, clean=True, failures=[], warnings=[]),
    ]
    service.deliver = lambda task: results.pop(0)

    outcome = service.deliver_with_rework(SimpleNamespace(id="t"), max_attempts=2)

    assert outcome.clean is True
    assert outcome.gate.status == "pass"
    assert len(outcome.rework_attempts) == 2
    assert outcome.rework_attempts[0].code == "DELIVERY_GATE"


def test_deliver_with_rework_keeps_final_failure_visible(tmp_path):
    service = DeliveryService(tmp_path)
    service.deliver = lambda task: DeliveryResult(
        artifacts={"draft": tmp_path / "draft"},
        clean=False,
        failures=["PPT 结构失败"],
        warnings=[],
    )

    outcome = service.deliver_with_rework(SimpleNamespace(id="t"), max_attempts=2)

    assert outcome.clean is False
    assert outcome.gate.status == "fail"
    assert len(outcome.rework_attempts) == 2
    assert outcome.artifacts["draft"]