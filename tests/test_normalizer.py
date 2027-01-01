"""Tests for the skill normalizer."""

from __future__ import annotations

import json

import pytest

from matcher.data_gen import SKILL_VARIANTS, generate_all
from matcher.taxonomy import extract_skills, load_taxonomy


def skills(text: str) -> list[str]:
    return extract_skills(text)["canonical_skills"]


# ---------------------------------------------------------------- taxonomy file
def test_taxonomy_is_large_enough() -> None:
    taxonomy = load_taxonomy()
    assert len(taxonomy) >= 60
    assert sum(len(aliases) for aliases in taxonomy.values()) >= 80


def test_every_alias_maps_to_its_own_skill() -> None:
    for canonical, aliases in load_taxonomy().items():
        for alias in aliases:
            assert skills(alias) == [canonical], alias


def test_duplicate_alias_is_rejected(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"a": ["same"], "b": ["Same"]}), encoding="utf-8")
    with pytest.raises(ValueError, match="same|Same"):
        load_taxonomy(path)


# ---------------------------------------------------------------- the brief's examples
def test_resume_and_job_normalize_to_the_same_skills() -> None:
    resume = skills("NodeJS, Vue 3, C++, sklearn")
    job = skills("Node.js, Vue.js, C++, scikit-learn")
    assert resume == job == ["cpp", "nodejs", "scikit-learn", "vue"]


def test_google_and_good_do_not_match_go() -> None:
    assert skills("Google Sheets & good leadership") == []


# ---------------------------------------------------------------- punctuation
@pytest.mark.parametrize(
    "text, expected",
    [
        ("C++", ["cpp"]),
        ("C#", ["csharp"]),
        (".NET", ["dotnet"]),
        ("ASP.NET Core", ["dotnet"]),
        ("Node.js", ["nodejs"]),
        ("CI/CD", ["ci-cd"]),
        ("(C++/C#/.NET)", ["cpp", "csharp", "dotnet"]),
        ("I know Python. I also use C++.", ["cpp", "python"]),
        ("Python3.11, Vue3, C++17", ["cpp", "python", "vue"]),
    ],
)
def test_punctuation_and_versions(text: str, expected: list[str]) -> None:
    assert skills(text) == expected


# ---------------------------------------------------------------- false-positive traps
@pytest.mark.parametrize(
    "text",
    [
        "Google, MongoLab, Django2Go",
        "ready to go",
        "Go above and beyond",
        "Go and get results",
        "a real go-getter with a go-to attitude",
        "R&D department",
        "R-squared of 0.9 and R2 score",
        "I excel at teamwork",
        "Excel at every task",
        "able to react quickly",
        "the rest of the team",
        "D3.js charts",
    ],
)
def test_lookalikes_are_ignored(text: str) -> None:
    assert not {"go", "r", "react", "excel", "rest-api", "javascript"} & set(skills(text))


def test_r_does_not_match_react() -> None:
    assert skills("React") == ["react"]


def test_java_does_not_match_javascript() -> None:
    assert skills("JavaScript") == ["javascript"]


def test_longest_alias_wins() -> None:
    assert skills("React Native") == ["react-native"]
    assert skills("SQL Server") == ["sqlserver"]


def test_no_sql_is_not_nosql() -> None:
    assert skills("No SQL knowledge") == ["sql"]


# ---------------------------------------------------------------- real uses of ambiguous names
@pytest.mark.parametrize(
    "text, expected",
    [
        ("python, go, docker", ["docker", "go", "python"]),
        ("Services written in Go for 2 years", ["go"]),
        ("Go and Python", ["go", "python"]),
        ("Python and R", ["python", "r"]),
        ("Go developer", ["go"]),
        ("Built dashboards with React for clients", ["react"]),
        ("reports in excel", ["excel"]),
    ],
)
def test_ambiguous_names_match_in_skill_context(text: str, expected: list[str]) -> None:
    assert skills(text) == expected


# ---------------------------------------------------------------- output shape
@pytest.mark.parametrize("text", ["", "   \n\t "])
def test_empty_text(text: str) -> None:
    assert extract_skills(text) == {"canonical_skills": [], "matched_aliases": []}


def test_duplicates_collapse_but_raw_aliases_are_kept() -> None:
    result = extract_skills("sklearn, Scikit Learn, scikit-learn, sklearn")
    assert result["canonical_skills"] == ["scikit-learn"]
    assert result["matched_aliases"] == ["sklearn", "Scikit Learn", "scikit-learn"]


def test_canonical_skills_are_sorted() -> None:
    assert skills("Terraform, AWS, Docker") == ["aws", "docker", "terraform"]


# ---------------------------------------------------------------- Week 1 data
def test_every_week_1_variant_is_recognised() -> None:
    for variants in SKILL_VARIANTS.values():
        for variant in variants:
            assert len(skills(variant)) == 1, variant


def test_every_generated_skill_is_recognised() -> None:
    data = generate_all(seed=42)
    for candidate in data["candidates"]:
        for raw in candidate["raw_skills"]:
            assert skills(raw), raw
