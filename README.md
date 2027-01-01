# resume-matcher-ai

Resume-to-job matching that runs on a normal laptop CPU with **no paid API keys**.
Week 1 adds the base of the repo: a seeded synthetic dataset generator, plus tests showing it is reproducible.

## Quick start (3 steps)

```bash
# 1. Clone and create a virtual environment (Python 3.10+)
git clone https://github.com/<your-username>/resume-matcher-ai.git
cd resume-matcher-ai
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate

# 2. Install pinned dependencies
pip install -r requirements.txt

# 3. Run the tests (also proves two seed-42 runs are byte-identical)
python -m pytest -q
```

To regenerate the dataset:

```bash
PYTHONPATH=src python -m matcher.data_gen            # seed 42 -> data/synthetic/
PYTHONPATH=src python -m matcher.data_gen --seed 7 --out /tmp/synth
```

On Windows PowerShell, use `$env:PYTHONPATH="src"` first. You can also run `pip install -e .` once and drop `PYTHONPATH`.

### Expected output

```text
$ PYTHONPATH=src python -m matcher.data_gen
seed=42 -> .../resume-matcher-ai/data/synthetic
  candidates      300 rows  sha256=e6a3477a64746f7d
  jobs             60 rows  sha256=4d88fe833921beec
  applications   1200 rows  sha256=bf79c09b0b71bc0c

$ python -m pytest -q
61 passed in 0.3s
```

If your hashes match these, your machine reproduces the dataset exactly. `test_seed_42_matches_golden_hashes_across_machines` checks this automatically. Output was verified identical on Python 3.10, 3.11, 3.12 and 3.13.

Sample rows:

```json
{"candidate_id":"C0002","city":"Islamabad","years_exp":0,"raw_skills":["python"],"resume_text":"Fresh graduate (BS Computer Science) based in Islamabad. Coursework and projects using python."}
{"job_id":"J001","title":"Senior Full Stack Developer","required_skills":["node.js ","js ","React"],"preferred_skills":["Docker ","Amazon Web Services","GitHub"],"created_at":"2026-01-17T15:37:01Z"}
{"candidate_id":"C0297","job_id":"J049","applied_at":"2026-01-04T05:16:42Z","shortlisted":0}
```

## Synthetic dataset (`data/synthetic/`, seed 42)

| File | Rows | Fields |
|---|---|---|
| `candidates.jsonl` | 300 | `candidate_id`, `city`, `years_exp`, `raw_skills`, `resume_text` |
| `jobs.jsonl` | 60 | `job_id`, `title`, `required_skills`, `preferred_skills`, `created_at` |
| `applications.jsonl` | 1,200 | `candidate_id`, `job_id`, `applied_at`, `shortlisted` (0/1) |

- **Time window:** applications run from Jan to Jun 2026 (six calendar months). Each one comes after its job's `created_at`.
- **Built-in messiness:** mixed casing and stray spaces (`"Python"`, `"python "`, `"PYTHON"`), and aliases (`"Node.js"`, `"NodeJS"`, `"nodejs"`; `"k8s"`; `"sklearn"`). About 20% of candidates are fresh grads with 0 years and 1–2 skills, and some have one-line resumes.
- **Realistic outcomes:** `shortlisted` is drawn from a logistic model. Inputs are required-skill coverage, preferred-skill coverage, experience and noise. The overall shortlist rate is about 27%, so Week 3 ranking has a real signal to learn.

### How determinism is guaranteed

- A private `random.Random(seed)` is used everywhere instead of the global RNG.
- The date window is fixed in code; `datetime.now()` is never used.
- No values are chosen by iterating over a `set`.
- JSONL is written with fixed key order, ASCII only and `\n` line endings.
- CI regenerates the data and `cmp`s it against the committed files.

## Skill normalizer (Week 2)

`extract_skills` finds skills in free text and maps each spelling to one canonical ID from `data/taxonomy.json`.

```python
from matcher.taxonomy import extract_skills

extract_skills("NodeJS, Vue 3, C++, sklearn")
# {'canonical_skills': ['cpp', 'nodejs', 'scikit-learn', 'vue'],
#  'matched_aliases': ['NodeJS', 'Vue', 'C++', 'sklearn']}
```

Token lookarounds keep `Go` out of `Google`. Names that are also English words (`go`, `react`, `excel`) must appear in a skill context.

## Layout

```
src/matcher/
  data_gen.py   # Week 1 - seeded generator (this PR)
  taxonomy/     # Week 2 - skill normalizer (reads data/taxonomy.json)
  ranking/      # Week 3 - hybrid matcher
  safety/       # Week 4 - fairness & prompt guardrails
  api/          # Week 3 - FastAPI routes
tests/test_data_gen.py
data/synthetic/
```

## Configuration

Copy `.env.example` to `.env` for local settings. Never commit `.env`; it is git-ignored.
