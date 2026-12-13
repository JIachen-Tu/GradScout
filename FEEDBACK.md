# User Feedback

## Feedback #001 — Program-specific source filtering

### User testing and feedback
External reviewer: Yiyao

Version tested: v0.3.2

Test date: 12/13

Program tested: Columbia MSCS

### User feedback

I think GradScout is pretty useful, especially when comparing graduate programs without having to go through multiple university websites manually. I also like that it provides links to the original sources so I can double-check the information.

One issue I noticed when reviewing the Columbia MSCS results was that some of the admissions information came from the online program instead of the regular on-campus program. The agent also searched the Graduate School of Arts and Sciences for some requirements, even though the CS program belongs to Columbia Engineering.

I think the agent should be more careful about which program and school the information actually applies to. Getting fewer results from the right sources would be more useful to me than getting a complete report with potentially incorrect information.


The developer initially identified the source-filtering issue during a v0.3.2 Columbia MSCS run. Yiyao subsequently reviewed the results and confirmed that program-specific and school-specific source selection was important to the user experience. His feedback informed the source-filtering improvements implemented in v0.3.3.
### Issue and response

The v0.3.2 trace attributed deadline and GRE information from an online NLP master's page to the general MSCS query. It also discovered GSAS as a policy host and rejected relevant Engineering policy pages.

In v0.3.3, `gradscout/scope.py` adds delivery-mode and academic-school checks and recognizes engineering graduate policy pages. `gradscout/field_research.py` focuses policy discovery on engineering where applicable. Four regression tests in `tests/test_feedback_update.py` cover the new scope rules. The overall agent architecture remains unchanged.

### Validation

The following developer-run live tests used Fall 2027 MS Computer Science queries. Coverage counts fields marked Found, not independently verified accuracy.

| University / run | Version | Found | Runtime | Stop reason |
|---|---|---:|---:|---|
| Columbia | v0.3.2 | 4/6 | 182.86 s | Iteration limit |
| Columbia | v0.3.3 | 4/6 | 203.61 s | Iteration limit |
| UCSD | v0.3.2 | 6/6 | 96.78 s | Completed |
| UCSD, run 1 | v0.3.3 | 6/6 | 114.19 s | Completed |
| UCSD, run 2 | v0.3.3 | 5/6 | 169.58 s | Iteration limit |

#### Columbia

- Step 1 rejected the previously problematic online NLP MSCS source (`different delivery mode`).
- No GSAS policy host was discovered in the new run; the earlier GSAS issue concerned discovery and search targeting, not a confirmed accepted finding.
- Step 19 accepted the Engineering Bulletin and extracted an $85 application fee, which was missing in the earlier run.
- Overall coverage remained 4/6; deadline was missing and English was uncertain. GRE was marked Found using an MS Bridge FAQ, which is not sufficient evidence for the general MSCS program.
- Engineering Admissions FAQ was still rejected at step 17; the CS application FAQ was rejected at step 28 as online. A CVN page entered the research loop but timed out without a finding.
- Four extraction timeouts occurred in each Columbia run.

#### UCSD

The first updated run completed all fields. The second rejected an English quote that could not be located in the extracted text, then timed out while processing the English proficiency page. It retained five findings. Duration findings describe minimum residency rather than typical completion time.

#### Evidence

- [Columbia v0.3.2 trace](docs/evidence/columbia-v0.3.2.csv)
- [Columbia v0.3.3 trace](docs/evidence/columbia-v0.3.3.csv)
- [UCSD v0.3.3 run 1](docs/evidence/ucsd-v0.3.3-run1.csv)
- [UCSD v0.3.3 run 2](docs/evidence/ucsd-v0.3.3-run2.csv)

### Outcome and remaining limitations

The update blocked the specific online source and improved school-level policy retrieval in the Columbia retest. It did not eliminate program-identity errors or improve overall Columbia coverage. Mixed-mode pages, special tracks, policy FAQ recognition and model timeouts remain limitations. These individual runs are not controlled benchmarks. The live regression tests were conducted by the developer to evaluate the changes implemented in response to the user feedback.
