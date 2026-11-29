import pytest

from app.skill_versions import SkillVersionError, _validate, load_base_config


def test_base_config_contains_full_rule_sources():
    content = load_base_config()
    assert content["rule_profile"] == "full"
    assert {"SKILL.md", "modes.md", "visualizations.md", "gbt7714.md"} <= set(content["documents"])
    assert content["script_manifest"]["scripts/verify_delivery.py"]


def test_full_profile_requires_documents_and_scripts():
    content = load_base_config()
    content["documents"] = {}
    with pytest.raises(SkillVersionError, match="full rule profile"):
        _validate(content)


def test_legacy_profile_remains_valid():
    content = load_base_config()
    content.pop("rule_profile", None)
    content.pop("documents", None)
    content.pop("script_manifest", None)
    _validate(content)