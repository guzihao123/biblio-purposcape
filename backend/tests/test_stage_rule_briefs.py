from pathlib import Path

import pytest

from app.analysis import AnalysisService
from app.rulepack import compile_rule_package
from app.writing import WritingService, WritingTask


class CapturingModel:
    def __init__(self):
        self.calls = []

    def complete_json(self, prompt, payload):
        self.calls.append((prompt, payload))
        return {"components": {"markdown": "构件", "evidence": []}}


def _package():
    content = {
        "documents": {
            "SKILL.md": "## 硬性约束\n摘要原句\n",
            "modes.md": "## 模式 D · 组会主题调研\n检索概况必须真实\n",
            "visualizations.md": "## 3. 引用网络\n真实互引\n",
            "gbt7714.md": "## 著录\nGB/T\n",
        },
        "script_manifest": {},
    }
    return compile_rule_package(content, "v1", Path("."))


def test_writing_payload_contains_mode_stage_rule_brief(tmp_path):
    model = CapturingModel()
    service = WritingService(tmp_path, model=model, rule_package=_package())
    task = WritingTask(id="t", mode="D", direction="方向", papers=[])

    with pytest.raises(Exception):
        service.produce_components(task)

    prompt, payload = model.calls[0]
    assert "检索概况必须真实" in payload["rule_brief"]
    assert "摘要原句" in prompt


def test_analysis_prompt_prepends_rule_brief():
    model = CapturingModel()
    service = AnalysisService(model, rule_brief="图谱规则：真实互引")

    service._complete("基础提示", [{"ref": 1}])

    prompt, _payload = model.calls[0]
    assert prompt.startswith("基础提示")
    assert "图谱规则：真实互引" in prompt