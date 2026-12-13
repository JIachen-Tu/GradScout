# GradScout v0.3.3 architecture

## Scope

One read-only agent gathers six graduate admissions fields for a user-selected program and intake. The UI presents a comparison and source audit. It does not apply to universities, assess admission chances, or promise accuracy.

```mermaid
flowchart TD
    A[Program and intake] --> B[Missing-field scheduler]
    B --> C[Scoped search]
    C --> D[Rank and read official page]
    D --> E[Native tool extraction or JSON fallback]
    E --> F[Python provenance and basic field checks]
    F --> G[Update report and trace]
    G --> H{Done or budget reached?}
    H -->|No| B
    H -->|Yes| I[Comparison and exports]
```

`agent.py` is the entry point. `field_research.py` manages state, search ranking, read/extraction budgets, literal quote matching, and basic field guards. `scope.py` classifies URL/title and retrieved page scope, discovers eligible department/policy hosts, and normalizes URLs. `providers.py` manages Tavily and OpenAI-compatible endpoints, bounded calls, response parsing and adaptive extraction. `direct.py` implements opt-in public HTTPS HTML retrieval with DNS and robots restrictions. `models.py` contains input validation, findings, statuses and report aggregation. `app.py` is the dashboard; `exports.py` emits JSON/CSV; `demo.py` is synthetic.

## Evidence semantics

No independent LLM verifier exists in the runtime. The extractor returns field, value and contiguous quote. The scheduler requires an allowed official URL, matching extracted URL and matching normalized literal quote. Field heuristics check intake/date for deadlines, relevant GRE wording, substantive English evidence, fee amounts, numeric consistency and named degrees. A passing guard produces Found, not verified truth. A questionable literal candidate is retained as Uncertain; invented quotes are rejected. Distinct found values generate Conflict. Missing information remains Not found. This is necessary-check logic, not an entailment proof. Program-scope filtering is conservative and incomplete: obvious mismatches are excluded before retrieval; uncertain scope is checked again using the page heading, and explicitly mismatched degree quotes are rejected. Graduate-wide pages can contribute English and application fee only; completed fields are not requested again. Users must review source context and current applicability. The agent may miss contradictory sources or report false conflicts for differently worded values.

## Reliability

Default per-program budget: 28 iterations / 300s, initially 13 searches (including discovery) and 12 distinct read attempts. If one or two fields remain unresolved and sufficient budget remains, a one-time extension permits up to 16 searches and 16 read attempts, without increasing the time or iteration limit. Search 20s, page retrieval 45s, evidence extraction defaults to 30s (configurable), all capped by remaining wall-clock budget. LLM HTTP timeout capped at 25s. Native extraction permits empty results; auto mode falls back to JSON and adapts after repeated failures. Complete object/array payloads and fenced JSON are supported; truncated or ambiguous payloads are rejected. The watchdog discards late results; remote work may still be billed. Failed URLs are not repeatedly read. Authentication/credit/permission errors stop research. Partial reports survive budget exhaustion. Timings and response metadata are recorded without storing raw model output or keys in the trace.

The scheduler chooses a targeted search for unresolved fields, uses one preferred source per search before the next field, and considers remaining candidates within the budget. School-wide English and fee searches omit the program name. Subsequent first-pass queries use confirmed department or graduate-policy hostnames where available; a dedicated graduate-school discovery query can supply a provisional central hostname. Hints guide queries only, never evidence checks. Retries use the university domain or a known policy host for the third targeted query. Explicit dated historical requirement pages and common front-controller URL aliases are excluded or deduplicated. Exact normalized page-body duplicates are not re-extracted; excerpts are limited to 7,500 characters. This is adaptive state-based orchestration rather than a free-form tool planner; the model performs evidence interpretation and structured extraction. Scope filtering and ranking are heuristics, not general semantic classification.

## Trust and privacy

External pages are untrusted data; the extractor has no executable network tools beyond its structured reporting function. The scheduler alone executes web requests with official-domain limits. Search snippets are never used as final evidence. Direct fallback is optional; no redirects or non-public DNS destinations. Provider keys are not placed in agent prompts. Public deployment should use visitor keys or operator-controlled access and quotas. Read-only; no application submissions.

Mock tests exercise transport shapes, extraction fallback, quote rejection, budget and state handling. Actual provider/model compatibility, browser behavior, admissions accuracy and real-user use require separate live checks.
