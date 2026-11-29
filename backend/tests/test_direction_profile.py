from app.context_bundle import load_or_build_direction_profile
from app.search import merge_records


class ProfileModel:
    def __init__(self):
        self.calls = 0

    def complete_json(self, prompt, payload):
        self.calls += 1
        return {
            "queries": ["traffic accident severity", "road crash injury"],
            "expanded_queries": ["crash injury severity", "traffic crash outcome"],
            "match_terms": ["traffic", "crash", "injury"],
            "exclude_terms": ["food toxicology", "bee colony"],
            "topic_terms_zh": ["交通事故", "严重程度"],
            "topic_synonyms_zh": ["事故严重度", "交通事故", "研究"],
            "exclude_terms_zh": ["蜜蜂", "食品"],
        }


def test_direction_profile_is_persisted_and_reused(tmp_path):
    model = ProfileModel()
    first = load_or_build_direction_profile(tmp_path, model, "道路交通事故严重程度", "D")
    second = load_or_build_direction_profile(tmp_path, model, "道路交通事故严重程度", "D")

    assert first == second
    assert model.calls == 1
    assert "traffic" in first.match_terms
    assert first.topic_terms_zh == ("交通事故", "严重程度")
    assert first.topic_synonyms_zh == ("事故严重度",)
    assert first.exclude_terms_zh == ("蜜蜂", "食品")
    assert (tmp_path / "direction_profile.json").is_file()


def test_exclusion_terms_filter_only_strict_anchor_papers():
    records = [
        {
            "title": "Traffic crash risk severity",
            "abstract": "Traffic crash risk severity study.",
            "doi": "10.1/traffic",
            "year": 2024,
            "type": "article",
        },
        {
            "title": "Traffic injury risk factors",
            "abstract": "Traffic injury risk factors study.",
            "doi": "10.1/traffic2",
            "year": 2024,
            "type": "article",
        },
        {
            "title": "Traffic crash outcome models",
            "abstract": "Traffic crash outcome risk models.",
            "doi": "10.1/traffic3",
            "year": 2024,
            "type": "article",
        },
        {
            "title": "Bee colony risk collapse",
            "abstract": "Bee colony risk collapse study.",
            "doi": "10.1/bee",
            "year": 2024,
            "type": "article",
        },
    ]

    pool = merge_records(
        records,
        limit=10,
        terms=["risk"],
        anchor_terms=["traffic"],
        exclude_terms=["bee"],
        require_anchor=True,
    )

    assert [paper["title"] for paper in pool["papers"]] == [
        "Traffic crash risk severity",
        "Traffic injury risk factors",
        "Traffic crash outcome models",
    ]