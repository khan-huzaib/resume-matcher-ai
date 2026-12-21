"""Seeded synthetic data generator for candidates, jobs and application outcomes.

Run from the repository root:

    python -m matcher.data_gen                 # seed 42 -> data/synthetic/
    python -m matcher.data_gen --seed 7 --out /tmp/synth

Determinism rules followed here (so two runs are byte-identical):
* one private ``random.Random(seed)`` instance - never the global RNG
* a fixed reference window (no ``datetime.now()``)
* no iteration over sets or unordered structures when choosing values
* JSON written with a fixed key order, ``ensure_ascii=True`` and ``\\n`` newlines
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_SEED = 42
N_CANDIDATES = 300
N_JOBS = 60
N_APPLICATIONS = 1200

# Fixed 6-month window (Jan 1 - Jun 30 2026, UTC). Never use "now".
WINDOW_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 6, 30, 23, 59, 59, tzinfo=timezone.utc)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "synthetic"

# Canonical skill -> messy surface forms seen in real resumes / postings.
# Week 2's taxonomy normalizer will map these variants back to the key.
SKILL_VARIANTS: dict[str, list[str]] = {
    "python": ["Python", "python", "python ", "PYTHON", "Python3", "py"],
    "javascript": ["JavaScript", "javascript", "JS", "Javascript", "js "],
    "typescript": ["TypeScript", "typescript", "TS", "Typescript"],
    "node.js": ["Node.js", "NodeJS", "nodejs", "Node", "node.js "],
    "react": ["React", "ReactJS", "React.js", "react"],
    "sql": ["SQL", "sql", "Sql", "MySQL", "PostgreSQL", "postgres"],
    "machine learning": ["Machine Learning", "ML", "machine-learning", "machine learning "],
    "deep learning": ["Deep Learning", "DL", "deep learning"],
    "nlp": ["NLP", "Natural Language Processing", "nlp"],
    "pytorch": ["PyTorch", "pytorch", "Torch"],
    "tensorflow": ["TensorFlow", "tensorflow", "TF"],
    "scikit-learn": ["scikit-learn", "sklearn", "Scikit Learn", "SciKit-Learn"],
    "pandas": ["Pandas", "pandas", "pandas "],
    "docker": ["Docker", "docker", "Docker "],
    "kubernetes": ["Kubernetes", "k8s", "K8S", "kubernetes"],
    "aws": ["AWS", "aws", "Amazon Web Services"],
    "git": ["Git", "git", "GitHub", "git "],
    "fastapi": ["FastAPI", "fastapi", "Fast API"],
    "django": ["Django", "django"],
    "java": ["Java", "java", "JAVA"],
    "c++": ["C++", "cpp", "c++"],
    "excel": ["Excel", "MS Excel", "excel"],
    "power bi": ["Power BI", "PowerBI", "powerbi"],
    "linux": ["Linux", "linux", "Ubuntu"],
    "rest api": ["REST API", "REST", "RESTful APIs", "rest api"],
}
CANONICAL_SKILLS: list[str] = sorted(SKILL_VARIANTS)

# Role templates: (title, core skills, nice-to-have skills).
ROLES: list[tuple[str, list[str], list[str]]] = [
    ("Backend Engineer", ["python", "sql", "rest api", "git"], ["docker", "fastapi", "django", "aws"]),
    ("Frontend Developer", ["javascript", "react", "git"], ["typescript", "node.js", "rest api"]),
    ("Full Stack Developer", ["javascript", "node.js", "react", "sql"], ["typescript", "docker", "aws", "git"]),
    ("Data Analyst", ["sql", "excel", "python"], ["pandas", "power bi"]),
    ("Data Scientist", ["python", "machine learning", "pandas", "sql"], ["scikit-learn", "deep learning", "nlp"]),
    ("ML Engineer", ["python", "machine learning", "pytorch", "docker"], ["tensorflow", "kubernetes", "aws", "fastapi"]),
    ("NLP Engineer", ["python", "nlp", "deep learning"], ["pytorch", "fastapi", "docker"]),
    ("DevOps Engineer", ["linux", "docker", "kubernetes", "aws"], ["python", "git"]),
    ("Java Developer", ["java", "sql", "git"], ["rest api", "docker", "linux"]),
    ("Systems Engineer", ["c++", "linux", "git"], ["python", "docker"]),
]

SENIORITY = [("Junior", 0, 2), ("", 2, 5), ("Senior", 5, 12)]

# Weighted so large cities appear more often (not equal-probability).
CITIES: list[tuple[str, int]] = [
    ("Karachi", 22), ("Lahore", 20), ("Islamabad", 14), ("Rawalpindi", 10),
    ("Faisalabad", 7), ("Peshawar", 7), ("Multan", 5), ("Hyderabad", 4),
    ("Quetta", 3), ("Sialkot", 3), ("Haripur", 2), ("Remote", 3),
]

EDUCATION = [
    "BS Computer Science", "BS Software Engineering", "BS Artificial Intelligence",
    "BS Data Science", "BE Electrical Engineering", "MS Computer Science",
]

CANDIDATE_FIELDS = ["candidate_id", "city", "years_exp", "raw_skills", "resume_text"]
JOB_FIELDS = ["job_id", "title", "required_skills", "preferred_skills", "created_at"]
APPLICATION_FIELDS = ["candidate_id", "job_id", "applied_at", "shortlisted"]


# --------------------------------------------------------------------------- helpers
def _iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def _messy(rng: random.Random, skill: str) -> str:
    """Return a random surface form (casing / alias / trailing space) of a skill."""
    return rng.choice(SKILL_VARIANTS[skill])


def _weighted_city(rng: random.Random) -> str:
    names = [c for c, _ in CITIES]
    weights = [w for _, w in CITIES]
    return rng.choices(names, weights=weights, k=1)[0]


def _random_ts(rng: random.Random, start: datetime, end: datetime) -> datetime:
    span = int((end - start).total_seconds())
    return start + timedelta(seconds=rng.randint(0, span))


# --------------------------------------------------------------------------- generators
def generate_candidates(rng: random.Random, n: int = N_CANDIDATES) -> list[dict[str, Any]]:
    candidates = []
    for i in range(1, n + 1):
        role_title, core, nice = rng.choice(ROLES)
        profile = rng.random()

        if profile < 0.20:  # fresh grad: 0 years, sparse skills, short resume
            years = 0
            skills = rng.sample(core, k=min(len(core), rng.randint(1, 2)))
        elif profile < 0.30:  # sparse profile: few skills, little text
            years = rng.randint(1, 4)
            skills = rng.sample(core + nice, k=rng.randint(1, 2))
        else:  # typical profile
            years = rng.randint(1, 12)
            pool_core = rng.sample(core, k=rng.randint(2, len(core)))
            pool_nice = rng.sample(nice, k=rng.randint(0, len(nice)))
            noise = rng.sample(CANONICAL_SKILLS, k=rng.randint(0, 2))  # off-role skills
            skills = pool_core + pool_nice + noise

        # De-duplicate while keeping first-seen order (deterministic, unlike set()).
        skills = list(dict.fromkeys(skills))
        raw_skills = [_messy(rng, s) for s in skills]

        city = _weighted_city(rng)
        edu = rng.choice(EDUCATION)
        if years == 0:
            resume_text = (
                f"Fresh graduate ({edu}) based in {city}. "
                f"Coursework and projects using {', '.join(raw_skills)}."
            )
            if rng.random() < 0.4:  # some fresh grads write almost nothing
                resume_text = f"{edu} graduate. Looking for {role_title.lower()} roles."
        elif len(raw_skills) <= 2:
            resume_text = f"{role_title} with {years} yrs experience. Skills: {'; '.join(raw_skills)}"
        else:
            highlight = raw_skills[: rng.randint(2, min(4, len(raw_skills)))]
            resume_text = (
                f"{role_title} with {years} years of experience in {city}. "
                f"Built and shipped production systems using {', '.join(highlight)}. "
                f"Holds a {edu}. Also familiar with {', '.join(raw_skills[len(highlight):]) or 'agile delivery'}."
            )

        candidates.append({
            "candidate_id": f"C{i:04d}",
            "city": city,
            "years_exp": years,
            "raw_skills": raw_skills,
            "resume_text": resume_text,
        })
    return candidates


def generate_jobs(rng: random.Random, n: int = N_JOBS) -> list[dict[str, Any]]:
    jobs = []
    # Jobs are posted during the first ~5 months so later applications still fit the window.
    post_end = WINDOW_END - timedelta(days=30)
    for i in range(1, n + 1):
        role_title, core, nice = rng.choice(ROLES)
        level, _, _ = rng.choice(SENIORITY)
        title = f"{level} {role_title}".strip()
        required = rng.sample(core, k=rng.randint(max(2, len(core) - 1), len(core)))
        preferred = rng.sample(nice, k=rng.randint(1, len(nice)))
        jobs.append({
            "job_id": f"J{i:03d}",
            "title": title,
            "required_skills": [_messy(rng, s) for s in required],
            "preferred_skills": [_messy(rng, s) for s in preferred],
            "created_at": _iso(_random_ts(rng, WINDOW_START, post_end)),
            # Hidden canonical copies used only to make outcomes realistic.
            "_req_canon": required,
            "_pref_canon": preferred,
        })
    return jobs


def _canon_from_raw(raw: list[str]) -> set[str]:
    """Map messy strings back to canonical skills (used only for outcome simulation)."""
    lookup = {v.strip().lower(): k for k, vs in SKILL_VARIANTS.items() for v in vs}
    return {lookup[r.strip().lower()] for r in raw if r.strip().lower() in lookup}


def generate_applications(
    rng: random.Random,
    candidates: list[dict[str, Any]],
    jobs: list[dict[str, Any]],
    n: int = N_APPLICATIONS,
) -> list[dict[str, Any]]:
    """Sample unique (candidate, job) pairs; shortlisting depends on skill fit + noise."""
    cand_skills = {c["candidate_id"]: _canon_from_raw(c["raw_skills"]) for c in candidates}
    seen: set[tuple[str, str]] = set()
    apps = []
    while len(apps) < n:
        cand = rng.choice(candidates)
        job = rng.choice(jobs)
        key = (cand["candidate_id"], job["job_id"])
        if key in seen:
            continue
        seen.add(key)

        posted = datetime.strptime(job["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        applied = _random_ts(rng, posted, min(posted + timedelta(days=45), WINDOW_END))

        have = cand_skills[cand["candidate_id"]]
        req, pref = job["_req_canon"], job["_pref_canon"]
        req_cov = sum(s in have for s in req) / len(req)
        pref_cov = sum(s in have for s in pref) / len(pref)
        exp = min(cand["years_exp"], 10) / 10
        logit = -2.6 + 3.2 * req_cov + 0.8 * pref_cov + 0.9 * exp + rng.gauss(0, 0.6)
        shortlisted = int(rng.random() < 1 / (1 + math.exp(-logit)))

        apps.append({
            "candidate_id": cand["candidate_id"],
            "job_id": job["job_id"],
            "applied_at": _iso(applied),
            "shortlisted": shortlisted,
        })
    apps.sort(key=lambda a: (a["applied_at"], a["candidate_id"], a["job_id"]))
    return apps


def generate_all(seed: int = DEFAULT_SEED) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    candidates = generate_candidates(rng)
    jobs = generate_jobs(rng)
    applications = generate_applications(rng, candidates, jobs)
    public_jobs = [{k: j[k] for k in JOB_FIELDS} for j in jobs]  # drop hidden fields
    return {"candidates": candidates, "jobs": public_jobs, "applications": applications}


# --------------------------------------------------------------------------- I/O
def write_jsonl(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n")


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_dataset(out_dir: Path = DEFAULT_OUT_DIR, seed: int = DEFAULT_SEED) -> dict[str, Path]:
    data = generate_all(seed)
    paths = {}
    for name, rows in data.items():
        path = Path(out_dir) / f"{name}.jsonl"
        write_jsonl(rows, path)
        paths[name] = path
    return paths


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate the seeded synthetic dataset.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    paths = write_dataset(args.out, args.seed)
    print(f"seed={args.seed} -> {args.out}")
    for name, path in paths.items():
        rows = sum(1 for _ in path.open(encoding="utf-8"))
        print(f"  {name:<13} {rows:>5} rows  sha256={sha256_of(path)[:16]}")


if __name__ == "__main__":
    main()
