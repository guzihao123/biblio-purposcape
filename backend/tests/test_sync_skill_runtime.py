from pathlib import Path

from dev.sync_skill_runtime import SCRIPT_TARGETS, SkillRuntimeDrift, sync_skill_runtime


def test_sync_copies_documents_and_hashes_runtime_scripts_without_overwrite(tmp_path):
    source = tmp_path / "source"
    runtime = tmp_path / "runtime"
    (source / "references").mkdir(parents=True)
    (runtime / "references").mkdir(parents=True)
    (runtime / "scripts").mkdir(parents=True)

    (source / "SKILL.md").write_text("# Skill\n完整规则\n", encoding="utf-8")
    (source / "references" / "modes.md").write_text("# Modes\nD 模式\n", encoding="utf-8")
    (source / "references" / "visualizations.md").write_text("# Visual\n七类图\n", encoding="utf-8")
    (source / "references" / "gbt7714.md").write_text("# GB/T\n著录\n", encoding="utf-8")
    for relative in SCRIPT_TARGETS:
        target = runtime / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# 网页运行时版本\n", encoding="utf-8")

    report = sync_skill_runtime(source, runtime)

    assert report["copied"] == [
        "SKILL.md",
        "references/gbt7714.md",
        "references/modes.md",
        "references/visualizations.md",
    ]
    assert (runtime / "references" / "SKILL.md").read_text(encoding="utf-8").endswith("完整规则\n")
    assert (runtime / "scripts" / "search_papers.py").read_text(encoding="utf-8") == "# 网页运行时版本\n"
    assert report["scripts"]["scripts/search_papers.py"]

    (source / "SKILL.md").write_text("# Skill\n规则变化\n", encoding="utf-8")
    try:
        sync_skill_runtime(source, runtime, check=True)
    except SkillRuntimeDrift as error:
        assert "SKILL.md" in str(error)
    else:
        raise AssertionError("expected document drift to be rejected")