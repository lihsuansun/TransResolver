# TransResolver — CLAUDE.md

## Git Workflow (Git Flow)

Branch structure:
```
main        ← production only; what's deployed on Render
develop     ← integration branch; reviewed features land here first
feature/*   ← new features, branch off develop → PR → develop
fix/*       ← bug fixes, branch off develop → PR → develop
hotfix/*    ← urgent production fixes, branch off main → PR → main (+ backport to develop)
chore/*     ← config, tooling, docs → PR → main or develop as appropriate
```

Rules:
- **Never commit directly to `main` or `develop`**
- Branch off `develop` for all new features and fixes: `git checkout -b feature/<topic> develop`
- **Before any `git push`: stop and get Sarah's explicit approval first**
- When Sarah approves a push, that also covers opening the PR immediately — no need to ask separately
- PR targets `develop` (or `main` for hotfixes/chores)
- Sarah reviews the PR and approves before merge
- This applies to Claude Code as well — I create a branch, get approval, then push + open PR; I never push or open PRs unilaterally

Example branch names: `feature/sprint-f-book-cover`, `fix/harness-ol-search`, `hotfix/render-crash`, `chore/update-deps`

## Security Constraints

- `.env` files must NOT be in git
- `PLAN.md` and `DEV_NOTES.md` are gitignored — never commit
- No hardcoded env var names or values in application code — all through `Settings(BaseSettings)`
- API keys must NEVER be pasted in chat or code — only in `.env`
- No commercial scraping of 博客來 for bulk data
