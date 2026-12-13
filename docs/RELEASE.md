# Release and delivery guide

The course rewards a working public repo, external execution, a public community launch, and feedback-driven iteration. This guide is a checklist, not evidence of completion.

## 1. Publish the source

Create an empty **public** repository named GradScout on GitHub under your account (or choose another available name). In the extracted directory:

```bash
git init
git add .
git status
git commit -m "Initial GradScout implementation" -m "Co-authored-by: GPT-6.2 (ChatGPT) <openai-assistant@users.noreply.github.com>"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/GradScout.git
git push -u origin main
```

The remote is a placeholder; replace it. The suggested attribution is a textual trailer identifying the actual model/harness, not a verified GitHub identity. Check the course's required convention and add trailers for other AI-generated commits. Inspect `git status` and ensure `.env`, `.streamlit/secrets.toml`, keys and personal data are not tracked. Review the code and license, and retain the AI interaction logs as required by your instructor.

## 2. Deploy the app

- Sign in at https://share.streamlit.io/ and connect GitHub.
- Choose Create app, select your public repository, branch `main`, and main file `app.py`. Use Python 3.11 or 3.12 if available.
- The default configuration works with visitor-provided API keys; offline demo needs none.
- In Advanced settings / Secrets, optionally configure `OPENAI_MODEL`, `OPENAI_BASE_URL`, and `FEEDBACK_URL` (your actual repo Issues URL). Keep `ALLOW_SERVER_KEYS = "false"` for public BYOK use.
- For an access-controlled or trusted private deployment, server keys can be enabled explicitly and stored in Secrets, not Git. Configure provider-side spending limits before doing this.
- Open the deployed URL on another machine/browser. Ask an actual user to run **live** research on a program they are interested in (with credentials or a controlled hosted configuration). Offline demo is useful for onboarding but does not demonstrate live admissions functionality.

Official deployment instructions: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy

## 3. Launch

Post the genuine GitHub link and live URL in a relevant applicant community where project sharing is permitted. Suggested wording (only after confirming functionality):

> I built GradScout, a small open-source agent for graduate school applicants. It searches university websites, checks source excerpts and admission cycles, and compares requirements with links to the original evidence. I'd appreciate feedback from anyone researching US graduate programs.
>
> GitHub: [actual URL] | Demo: [actual URL]

Save the real post URL and date. Do not fabricate users, posts or screenshots.

## 4. Listen and iterate

Ask real users what worked, what was confusing and what they wanted to see. Record feedback in `FEEDBACK.md`, with consent or anonymous identifiers. Fix a genuine issue, run tests, update `CHANGELOG.md` and link the relevant commit. Do not claim a change before it is made.

## Submission evidence (fill in after doing the work)

| Rubric | Evidence to collect | Points |
|---|---|---:|
| Built | Public repository URL, README, license, working run | 1 |
| Shipped | Deployed URL or external user's successful live run | 2 |
| Launch | Real public community post URL | 1 |
| Listen | Genuine feedback, change and commit URL | 1 |

Confirm the actual submission deadline in CourseWorks. Packaging alone does not satisfy the last three rows.
