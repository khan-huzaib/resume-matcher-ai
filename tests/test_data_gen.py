"""Tests for the seeded synthetic data generator."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from matcher import data_gen
from matcher.data_gen import (
    APPLICATION_FIELDS,
    CANDIDATE_FIELDS,
    JOB_FIELDS,
    generate_all,
    sha256_of,
    write_dataset,
)


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture(scope="module")
def data() -> dict[str, list[dict]]:
    return generate_all(seed=42)


# ---------------------------------------------------------------- reproducibility
def test_two_runs_with_seed_42_are_byte_identical(tmp_path: Path) -> None:
    run_a = write_dataset(tmp_path / "a", seed=42)
    run_b = write_dataset(tmp_path / "b", seed=42)
    for name in run_a:
        assert run_a[name].read_bytes() == run_b[name].read_bytes(), name
        assert sha256_of(run_a[name]) == sha256_of(run_b[name])


# Golden SHA-256 of the seed-42 output. Verified identical on Python 3.10-3.13
# (Linux). If this fails on another machine, reproducibility is broken.
GOLDEN_SHA256 = {
    "candidates": "e6a3477a64746f7d19d62d4c111d6e18f1b5a0f7eb01ad02273009abe69a98ac",
    "jobs": "4d88fe833921beec3a1f1aac8b827f406814fcd6d58cfb9c4ba240ece89c88e1",
    "applications": "bf79c09b0b71bc0c8b4c2461df2ab5936954d52faff187c85f4079447792c4d7",
}


def test_seed_42_matches_golden_hashes_across_machines(tmp_path: Path) -> None:
    paths = write_dataset(tmp_path, seed=42)
    for name, expected in GOLDEN_SHA256.items():
        assert sha256_of(paths[name]) == expected, name


def test_committed_dataset_matches_generator() -> None:
    committed = Path(__file__).resolve().parents[1] / "data" / "synthetic"
    for name, expected in GOLDEN_SHA256.items():
        path = committed / f"{name}.jsonl"
        if path.exists():
            assert sha256_of(path) == expected, f"{name}.jsonl is stale - regenerate it"


def test_different_seed_gives_different_data(tmp_path: Path) -> None:
    a = write_dataset(tmp_path / "a", seed=42)
    b = write_dataset(tmp_path / "b", seed=7)
    assert a["candidates"].read_bytes() != b["candidates"].read_bytes()


def test_global_random_state_does_not_leak(tmp_path: Path) -> None:
    import random

    random.seed(999)
    a = write_dataset(tmp_path / "a", seed=42)
    random.seed(123)
    b = write_dataset(tmp_path / "b", seed=42)
    assert a["applications"].read_bytes() == b["applications"].read_bytes()


def test_cli_writes_three_files(tmp_path: Path) -> None:
    data_gen.main(["--seed", "42", "--out", str(tmp_path)])
    for name in ("candidates", "jobs", "applications"):
        assert (tmp_path / f"{name}.jsonl").exists()


# ---------------------------------------------------------------- counts & schema
def test_row_counts(data) -> None:
    assert len(data["candidates"]) == 300
    assert len(data["jobs"]) == 60
    assert len(data["applications"]) == 1200


@pytest.mark.parametrize(
    "table, fields",
    [("candidates", CANDIDATE_FIELDS), ("jobs", JOB_FIELDS), ("applications", APPLICATION_FIELDS)],
)
def test_schema_exact_fields(data, table, fields) -> None:
    for row in data[table]:
        assert list(row) == fields


def test_ids_unique(data) -> None:
    assert len({c["candidate_id"] for c in data["candidates"]}) == 300
    assert len({j["job_id"] for j in data["jobs"]}) == 60
    pairs = {(a["candidate_id"], a["job_id"]) for a in data["applications"]}
    assert len(pairs) == 1200


def test_referential_integrity(data) -> None:
    cids = {c["candidate_id"] for c in data["candidates"]}
    jids = {j["job_id"] for j in data["jobs"]}
    for a in data["applications"]:
        assert a["candidate_id"] in cids and a["job_id"] in jids


def test_shortlisted_is_binary_and_mixed(data) -> None:
    values = [a["shortlisted"] for a in data["applications"]]
    assert set(values) == {0, 1}
    rate = sum(values) / len(values)
    assert 0.1 < rate < 0.7, rate


# ---------------------------------------------------------------- time window
def test_applications_span_about_six_months(data) -> None:
    times = [_ts(a["applied_at"]) for a in data["applications"]]
    span_days = (max(times) - min(times)).days
    assert 150 <= span_days <= 182, span_days
    months = {t.month for t in times}
    assert len(months) == 6


def test_applied_after_job_created(data) -> None:
    created = {j["job_id"]: _ts(j["created_at"]) for j in data["jobs"]}
    for a in data["applications"]:
        assert _ts(a["applied_at"]) >= created[a["job_id"]]


# ---------------------------------------------------------------- realistic messiness
def test_mixed_casing_and_whitespace(data) -> None:
    raw = [s for c in data["candidates"] for s in c["raw_skills"]]
    assert "Python" in raw or "PYTHON" in raw
    assert any(s != s.strip() for s in raw), "expected trailing-space variants"
    assert any(s.islower() for s in raw) and any(s.isupper() for s in raw)


def test_aliases_present(data) -> None:
    raw = {s.strip() for c in data["candidates"] for s in c["raw_skills"]}
    raw |= {s.strip() for j in data["jobs"] for s in j["required_skills"] + j["preferred_skills"]}
    assert {"Node.js", "NodeJS"} & raw
    assert len({"Node.js", "NodeJS", "nodejs", "Node"} & raw) >= 2


def test_sparse_and_fresh_grad_profiles(data) -> None:
    fresh = [c for c in data["candidates"] if c["years_exp"] == 0]
    sparse = [c for c in data["candidates"] if len(c["raw_skills"]) <= 2]
    assert len(fresh) >= 30
    assert len(sparse) >= 30
    assert min(len(c["resume_text"]) for c in data["candidates"]) < 80
