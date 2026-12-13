# GradScout — graduate admissions research agent

GradScout searches official US university websites for graduate admissions information and builds a source-linked comparison. It is a small read-only research assistant, not an admissions authority. **v0.3.2** adds graduate-school discovery, historical-page and URL deduplication improvements, and bounded supplemental research while retaining the verifier-free architecture; extracted answers remain reviewable against their original sources.

## Quick start

Requires Python 3.11+ (3.11 or 3.12 recommended). Extract the project, open a terminal in its root, and run:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Select **Offline demo** to explore with fictional data and no API keys. For live research:

1. Select OpenAI, OpenRouter, or the operator-configured endpoint. Enter your model ID, LLM API key and Tavily API key. For OpenRouter use a compatible model ID such as `openai/gpt-4.1-mini` if available to your account. Keys and provider usage may incur charges.
2. Use **Test LLM connection**, **Test evidence extraction**, and **Test Tavily connection** before running a full task. The extraction test checks whether the model can return a known GRE answer and matching quote. If auto mode fails, try another model or JSON mode. Passing this small test does not guarantee performance on real pages.
3. Enter an intake (e.g. `Fall 2027`) and one to three lines of `University | exact program | optional official .edu domain`. For unfamiliar university names, enter its actual official domain yourself.
4. Click **Run research**. Review the comparison, source quotes and links, research trace, and CSV/JSON exports.

Example input:

```text
UCSD | MS Computer Science
Stanford | MS Computer Science
```

Start with one program for a faster test. Research is restricted to official HTTPS `.edu` domains, so institutions with other domain suffixes are not currently supported.

## What it researches

| Field | Evidence sought |
|---|---|
| Application deadline | Exact date and requested intake |
| GRE | Program admissions policy |
| English proficiency | Actual test scores or substantive exemption rules |
| Application fee | Amount and applicable applicant categories |
| Program duration | Typical or required time to degree |
| Degree type | Named degree and format if stated |

### Reading results

- **Found**: model-extracted answer with a matching literal quote on an allowed official-domain page and basic field checks. Not independently verified or guaranteed accurate.
- **Uncertain**: a source-backed candidate exists, but the basic field checks did not establish adequate information. The candidate remains visible for review.
- **Conflict**: distinct accepted values were found; inspect both sources. Different wording may cause false conflicts.
- **Not found**: no usable candidate in the research budget.

Research coverage counts only Found fields. This is a coverage metric, not accuracy. Sources may omit relevant exceptions, be outdated, or apply to another program; always check official pages before applying. Conflicts not encountered during bounded research may remain undiscovered. Search snippets are discovery hints only.

## How the agent works

The bounded scheduler selects missing fields and searches official domains. It prioritizes one useful page per targeted search before advancing to another unresolved field. Tavily Extract reads each selected URL, with basic → advanced fallback. Optional direct HTML is off by default and restricted to public HTTPS university pages with robots checks and no redirects. The model extracts unresolved, scope-eligible fields from selected page excerpts using a native `record_findings` tool or JSON fallback. Python checks source scope, quote presence and basic field constraints, then stores the result. The scheduler adapts to missing or uncertain fields until completion or budget exhaustion.

Auto extraction starts with native tools and switches to JSON after repeated native-stage failures; native and JSON can also be selected explicitly. No second LLM verifier is called. The model receives at most 7,500 characters of selected excerpts per page. Input is treated as untrusted data. Search results from clearly unrelated departments, degree tracks and historical admission cycles are excluded before retrieval. Ambiguous sources must pass a second heading/scope check before model extraction. Confirmed department and graduate-policy hosts guide subsequent targeted searches, with a university-wide fallback. If no central policy host is known, a dedicated discovery query can identify a candidate graduate-school hostname from official search results. Such hints affect searches only, never evidence acceptance. Central policy pages are limited to English and fee findings unless the page identifies the target program. Duplicate normalized URLs (including common /index.php/ aliases and tracking parameters) and identical page bodies are skipped. Explicitly dated historical program requirements are excluded. Completed fields are not requested again; conflicts outside the selected evidence may be missed. The scope filter uses general discipline aliases and heading heuristics, not semantic verification, and may exclude relevant interdisciplinary or unusually named programs.

Default budget: 28 scheduler iterations / 300 seconds per program; initially at most 13 searches (including discovery) and 12 page reads. Once per run, if at most two fields remain unresolved and sufficient time/iterations remain, the scheduler may raise these limits to 16 searches and 16 reads, with at most three targeted searches per unresolved field. This does not extend the configured time or iteration limit. The UI exposes iteration, time and extraction timeout settings. Search, read and extraction have default wall-clock caps of 20, 45 and 30 seconds respectively, further limited by remaining time. Increase the extraction cap to 50 seconds for slower models if needed. Each LLM HTTP request has a timeout parameter capped at 25 seconds. The watchdog stops waiting for late results but cannot cancel a remote request or guarantee no billing. Partial results are retained. The activity tab records actions, call durations, extraction recovery and available model response metadata (not raw model reasoning or API keys).

## CLI

```bash
python -m gradscout --demo --output demo.json
```

For live CLI use, copy `.env.example` to `.env` and configure your keys. For OpenRouter set `OPENAI_BASE_URL=https://openrouter.ai/api/v1`, `OPENAI_MODEL` to your chosen OpenRouter ID, and `OPENAI_API_KEY` to your OpenRouter key.

```bash
python -m gradscout --program "UCSD | MS Computer Science" --term "Fall 2027" --action-mode auto --output report.json
```

Use `--max-iterations`, `--max-seconds`, `--evidence-timeout`, or `--direct-html` as needed. v0.3.0 removes the old `--strategy` and `--verifier-model` options. Exported status names are now `found`, `uncertain`, `conflicting`, `not_found`.

## Development

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests use simulated provider responses and fictional data. They are software regression tests, not an independently authored admissions accuracy evaluation. See `docs/ARCHITECTURE.md`, `docs/AI_USAGE.md`, `CHANGELOG.md` and `docs/RELEASE.md`. Live provider and browser checks must be performed separately. The ZIP is source code, not a deployed app.

## Deployment and privacy

Deploy `app.py` on Streamlit Community Cloud or another trusted Python host. Default visitor-provided keys are not written to disk by the app. Only enable server credentials on a trusted or access-controlled deployment with provider quotas. Do not commit `.env`, keys or Streamlit secrets. Queries and page excerpts are sent to the selected providers; do not input private applicant records. See `docs/RELEASE.md` for GitHub, deployment, launch and real-user feedback steps. No external user adoption or launch is claimed here.

MIT license. See `LICENSE`.
