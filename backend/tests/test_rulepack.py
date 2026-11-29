from pathlib import Path

from app.rulepack import compile_rule_package, stage_brief


def _content():
    return {
        "rule_profile": "full",
        "documents": {
            "SKILL.md": "# SKILL\n\n## 硬性约束\n\n文献事实必须挂摘要原句。\n\n## 第 11 步\n\n交付前必须复核。\n",
            "modes.md": "# 模式\n\n## 模式 D · 组会主题调研\n\n检索概况必须真实；精读 3–5 篇。\n",
            "visualizations.md": "# 图谱\n\n引用边只认 referenced_works。\n",
            "gbt7714.md": "# 著录\n\n顺序编码制。\n",
        },
        "script_manifest": {"scripts/verify_delivery.py": "abc"},
    }


def test_compiles_mode_evidence_graph_and_stage_rules():
    package = compile_rule_package(_content(), "v1", Path("."))

    assert "精读 3–5 篇" in package.mode_rules["D"]
    assert "摘要原句" in package.evidence_rules
    assert "referenced_works" in package.graph_rules
    assert package.delivery_rules["D"]
    assert "检索概况必须真实" in stage_brief(package, "components", "D")
    assert package.script_manifest["scripts/verify_delivery.py"] == "abc"