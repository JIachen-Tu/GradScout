# Changelog

## v0.3.3 — Source scope follow-up

- Added delivery-mode filtering and academic-school checks; improved engineering policy discovery.
- Added four synthetic regression tests targeting the Columbia scope issues.
- Live validation: Columbia 4/6 in 203.61 s; UCSD 6/6 in 114.19 s and 5/6 in 169.58 s.
- The previously problematic online source was rejected and the Engineering Bulletin fee was found. MS Bridge contamination and FAQ false exclusions remain. See [FEEDBACK.md](FEEDBACK.md) for details and traces.

## v0.3.2 — Release polish

- Add a dedicated graduate-school discovery query and central-host search hints, preserving full official-domain and page-scope checks for evidence. No university-specific answers or guessed hostnames.
- Normalize common `/index.php/` URL variants and tracking parameters; exclude explicitly outdated program requirement pages and dated archives.
- Allow one bounded supplemental search/read budget when only one or two fields remain and sufficient time and iterations remain. Default iteration limit is 28, overall time remains 300 seconds.
- Set a configurable 30-second default model extraction stage cap (previously 50 seconds); retain native/JSON fallback and partial results.
- 15 additional simulated software regression cases (77 total), including graduate-school discovery, a fee found on a third targeted query, a thirteenth read, and extraction timeout behavior. No live provider or browser testing.

## v0.3.1 — Program scope and research efficiency

- Reject explicitly unrelated discipline/degree-track and historical admission results before page retrieval; check page scope before extraction and reject explicitly mismatched quotes.
- Discover department and central policy hostnames from confirmed official pages and narrow subsequent field searches, retaining university-domain fallback.
- Restrict graduate-wide policy pages to English/fee findings; request unresolved fields only and prioritize the current field.
- Deduplicate normalized URLs and identical page bodies, reduce selected context to 7,500 characters, and clarify ISO closing-date output.
- Add regression cases based on the student's v0.3.0 trace, including synthetic six-field replay with unrelated hits, central policy boundaries and duplicate pages. No live provider evaluation claimed.

## v0.3.0 — Simplified research release

- Removed independent LLM verification from all live and demo execution paths; removed verifier model and legacy/field selection. Coverage now uses Found, Uncertain, Conflict and Not found rather than Verified.
- Kept field-driven scheduling, official-scope sources, source quotes, exports and bounded time windows. Use one prioritized read per search before targeting another missing field.
- Reused native structured tool extraction with JSON fallback; support complete arrays, objects and fenced/prose-wrapped JSON. Removed the fixed 1,400-token extraction cap; request timeouts remain. Added standalone extraction test and response diagnostics.
- Added basic program-scope and numeric/date guards; these do not establish semantic accuracy. Updated mock tests, demo output and UI labels. Default UI starts with one program.
- Live provider/browser validation and real external-user use still pending. Do not interpret research coverage as accuracy.

## v0.2.2 — Field-driven research and evidence quality

- Default field scheduler with targeted searches, relevance ranking, combined-program scope filtering and page excerpt selection; legacy tool loop remains available.
- Field-specific verifier criteria, literal quote checks, actual English/fee evidence guards, empty extraction as a normal outcome.
- Per-call wall-clock watchdog, request-window limits, output token caps, measured call latency, optional separate verifier model.
- Nine new offline regression tests (35 total). No live API or browser testing.

## v0.2.1 — Adaptive research

- Auto, native and JSON action modes; auto switches after two consecutive native failures per program.
- Prioritize processing read pages and reading discovered sources over further searches; rank unread sources by missing-field keywords.
- Trace recovery, elapsed time and interval between events; distinguish time and iteration limits.
- Added regression tests. Live provider validation remains pending.

## v0.2.0

- Basic/Advanced extraction recovery, failed-results diagnostics, optional restricted HTML fallback.
- Schema validation, multiple-call selection, JSON action repair and bounded state-based fallback.
- Failed-source cache, alternate discovery, preserved partial findings and discovery-only snippets.
- Independent chat/action tests, configurable iteration/time budgets and extraction diagnostics UI.
- 15 new mocked regression test cases; original outside-domain test now permits alternate scoped searches while checking the search cap.
- No live provider or browser integration test performed in the generation environment.

## v0.1.1

- Added OpenRouter selector, model input and separate connection tests.
- Provider-specific HTTP errors and fail-fast on authentication/credit/permission errors.
- Updated Streamlit width parameters.

## v0.1.0 — initial source tree

- Bounded single-agent graduate admissions research loop.
- Scoped search and page extraction; literal evidence and separate verification checks.
- Streamlit dashboard, CLI, CSV/JSON exports and offline synthetic demo.
- Software unit tests and open-source deployment documentation.

Not yet a published GitHub release or external-user-tested deployment.
