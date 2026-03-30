# Balanced Cleanup Design

Date: 2026-03-30
Repo: `/home/andre/CKBOOKING`
Scope: balanced cleanup of `fb_bot/` and selected root-level operational files

Placement rule:

- If a file, helper, test, or config concern is specific to `fb_bot`, it should live in `fb_bot/` or one of its subfolders.
- If it is not `fb_bot`-specific, it should live at the `CKBOOKING` repo root unless there is already a better established home for it.

## Goal

Reduce the highest operational risk in the repo without turning the work into a broad refactor. The batch should make configuration predictable, remove hardcoded secrets from code, fix the Telegram forwarding failure mode, unify database path handling where scripts currently disagree, and bring the root documentation and repo hygiene in line with the current structure.

This design intentionally avoids redesigning the overall architecture of the booking bot, posting system, or Telegram workflows. The aim is a stable, verifiable cleanup pass that improves safety and maintainability while preserving current behavior.

## Non-Goals

- No large-scale architecture rewrite across `fb_bot/`, `fb_post/`, and root scripts
- No migration away from SQLite
- No replacement of the current PM2/nginx deployment model
- No removal of legacy files unless they are directly part of the agreed cleanup
- No changes to guest-facing copy beyond behavior-preserving fixes

## In-Scope File Set

The implementation scope for this batch is limited to the following files unless the user approves an expansion during implementation:

- `/home/andre/CKBOOKING/fb_bot/fb_webhook.py`
- `/home/andre/CKBOOKING/fb_bot/env_config.py`
- `/home/andre/CKBOOKING/fb_bot/scripts/healthcheck.py`
- `/home/andre/CKBOOKING/fb_bot/db.py`
- `/home/andre/CKBOOKING/fb_bot/generate_faq.py`
- `/home/andre/CKBOOKING/fb_bot/refactored-group-bot-enhanced.py`
- `/home/andre/CKBOOKING/reminders.py`
- `/home/andre/CKBOOKING/inspect_db.py`
- `/home/andre/CKBOOKING/db_tool.py`
- `/home/andre/CKBOOKING/README.md`
- `/home/andre/CKBOOKING/.gitignore`
- targeted tests added near the touched modules

`fb_post/` is out of scope for implementation in this batch unless a blocking config dependency is discovered. It was audited during design review and does not currently show the same hardcoded-secret pattern as `reminders.py` and `fb_bot/refactored-group-bot-enhanced.py`.

## Recommended Approach

Use a balanced cleanup strategy:

1. Remove secrets from source files and make env-based loading explicit.
2. Normalize configuration entrypoints so runtime behavior matches documentation.
3. Fix a small number of reliability issues that are directly tied to configuration drift.
4. Improve repo hygiene and documentation so the cleaned state remains understandable.

This approach is preferred over a minimal patch because the current problems are linked: hardcoded secrets, conflicting `.env` usage, and stale docs all reinforce each other. It is preferred over a deep normalization because that would expand scope into a multi-session refactor with higher regression risk.

## Work Areas

### 1. Secret and Env Cleanup

Affected areas:

- `/home/andre/CKBOOKING/fb_bot/refactored-group-bot-enhanced.py`
- `/home/andre/CKBOOKING/reminders.py`
- `/home/andre/CKBOOKING/fb_bot/`
- `/home/andre/CKBOOKING/`

Design:

- Replace hardcoded Telegram and Facebook credentials in code with environment reads.
- Keep the bot runtime using explicit, colocated env loading for `fb_bot/.env`.
- Make root-level scripts explicit about whether they load root `.env` or bot-specific env.
- Preserve current deployment behavior while removing ambiguity about which env file powers which process.

Boundary rule:

- `fb_bot` runtime files should use bot-local config helpers.
- Root operational scripts should either use a root helper or intentionally delegate to bot helpers, but not mix implicit `load_dotenv()` behavior.

Environment contract:

- `fb_bot` PM2 process loads `fb_bot/.env` explicitly.
- `fb_bot/scripts/healthcheck.py` must read the same bot-local env source as the running bot unless there is a documented operational reason not to.
- Root-only utility scripts may load `CKBOOKING/.env`, but that choice must be explicit in code and documented.
- If a key exists in both root `.env` and `fb_bot/.env`, the process-specific file wins for that process. There should be no reliance on implicit fallback between the two.

### 2. Runtime Consistency

Affected areas:

- `/home/andre/CKBOOKING/fb_bot/scripts/healthcheck.py`
- `/home/andre/CKBOOKING/fb_bot/fb_webhook.py`
- PM2-facing runtime assumptions documented in repo files

Design:

- Ensure healthcheck configuration matches the actual running `fb_bot` configuration model.
- Avoid situations where the bot and the healthcheck read different env files for the same values.
- Preserve the existing external probe URL unless there is hard evidence it must change.

Operational constraint:

- Changes must not break the currently working PM2 process definition that uses `/home/andre/venv/bin/python3`.
- Implementation must preserve the explicit PM2 interpreter path because a generic `python` entry caused `spawn python ENOENT`.

Measurable runtime rule:

- After cleanup, the bot and healthcheck must resolve the same values for `FB_VERIFY_TOKEN`, `FB_APP_SECRET`, `TELEGRAM_BOT_TOKEN`, and any bot-specific URL/port values from the same declared env source.

### 3. Telegram Formatting Reliability

Affected areas:

- `/home/andre/CKBOOKING/fb_bot/fb_webhook.py`
- `/home/andre/CKBOOKING/reminders.py`
- Any nearby helper used for Telegram payload construction

Design:

- Stop using unsafe raw Markdown with unescaped guest text.
- Prefer one safe formatting strategy:
  - either plain text for untrusted content, or
  - explicitly escaped Markdown/HTML where formatting is required.

Recommendation:

- Use plain text for forwarded guest content and operational alerts unless formatting adds real value. This keeps failure modes small and predictable.

Acceptance examples:

- A guest message containing `*`, `_`, `` ` ``, `[`, `]`, and parentheses must still forward successfully.
- An operational alert containing a URL must still send successfully.
- Forwarding should prefer reliable delivery over styled output.

### 4. Database Path Unification

Affected areas:

- `/home/andre/CKBOOKING/fb_bot/db.py`
- `/home/andre/CKBOOKING/fb_bot/generate_faq.py`
- `/home/andre/CKBOOKING/inspect_db.py`
- `/home/andre/CKBOOKING/db_tool.py`

Design:

- Introduce one canonical database path rule.
- The path may still default to `/home/andre/CKBOOKING/ck_booking.db`, but access should flow through one shared source of truth instead of per-script literals.
- Any script still needing override behavior should do so via env or an explicit helper, not a second silent default.

Goal:

- Eliminate the risk that one script reads `/home/andre/CKBOOKING/fb_bot/ck_booking.db` while the live app uses `/home/andre/CKBOOKING/ck_booking.db`.

Canonical DB rule:

- Default database path for this repo is `/home/andre/CKBOOKING/ck_booking.db`.
- If override support is introduced, it should use a single env/config name instead of per-script ad hoc behavior.
- There must not be two different hardcoded default paths after the cleanup.

### 5. Repo Hygiene and Docs

Affected areas:

- `/home/andre/CKBOOKING/README.md`
- new root `.gitignore`

Design:

- Add a root `.gitignore` for `.env`, caches, logs, sqlite databases, and common Python artifacts.
- Update the root README so it reflects the current repo layout:
  - `fb_bot/`
  - `fb_post/`
  - root utility scripts
- Remove stale references to root-level entrypoints that no longer exist.

Constraint:

- Documentation should describe the current system, not aspirational architecture.
- This batch adds ignore rules but does not rewrite git history. If `.env` or secrets are already tracked in history, rotation is still required outside this cleanup.

## Data Flow

### Config Flow

1. Bot runtime loads explicit config from `fb_bot/.env`.
2. Root-level scripts load explicit config from the root `.env` only if they are genuinely root-scoped.
3. Shared runtime values that must stay consistent are either documented clearly or routed through shared helpers.

### Telegram Flow

1. Guest or system text is prepared for forwarding.
2. Unsafe formatting characters are either escaped or formatting is disabled.
3. Telegram requests are sent with behavior that cannot be broken by guest-provided punctuation.

### Database Flow

1. Scripts resolve DB path from one shared source.
2. All reads and writes target the same file unless a deliberate override is requested.

## Error Handling

Design principles:

- Configuration failures should fail loudly at startup for required runtime values.
- Optional tooling should degrade clearly, not silently.
- Formatting failures should not prevent delivery of critical operational messages.

Specific handling:

- If a required token is missing for a script, report it clearly and stop rather than silently using stale fallback values.
- If Telegram formatting is invalid, the code path should prefer successful delivery over styled output.
- If a DB path cannot be resolved, the script should emit a direct path-related error rather than falling back to an unintended location.
- `FB_APP_SECRET` should be fail-fast for production bot startup in this cleanup batch. If it is missing, the production bot process must refuse to start rather than silently running with signature verification disabled.

## Testing Strategy

Tests should be small and targeted:

- env/config loader tests for the new explicit loading behavior
- regression test for Telegram payload safety if a helper is introduced
- DB path resolution test if a shared helper/path constant is introduced

Test placement rule:

- Tests for `fb_bot` behavior or helpers should live under `fb_bot/`.
- Tests for root-level utilities should live at repo root unless a more specific existing test location is introduced in the same batch.

Verification commands should include:

- unit tests for any new helpers
- Python compile checks for touched files
- lints on edited files
- runtime verification for `fb_bot` listener and healthcheck if runtime files change

Verification checklist:

1. Run targeted unit tests for any config/path/Telegram helper changes.
2. Run Python compile checks on all touched Python files.
3. Confirm no touched source file still contains hardcoded live tokens for the cleaned paths.
4. Restart `fb_bot` through PM2 if runtime files changed.
5. Verify `fb_bot` is listening on port `5006`.
6. Verify public healthcheck returns `200 OK`.
7. If webhook verification logic is touched, verify an unsigned local POST returns `403`.

## Risks

- Root scripts may currently rely on implicit env behavior; making config explicit could reveal hidden assumptions.
- Removing hardcoded tokens from legacy files may expose scripts that are no longer wired into active env loading.
- Updating README and `.gitignore` is low-risk technically, but can reveal how much live operational data currently sits inside the repo.

## Rollout Plan

Recommended order:

0. Confirm required env values exist before removing hardcoded fallbacks from code.
1. Introduce or reuse explicit config helpers.
2. Remove hardcoded secrets from source files.
3. Fix Telegram formatting reliability.
4. Unify DB path resolution.
5. Add `.gitignore`.
6. Update root README.
7. Run targeted verification.

This order keeps the runtime-sensitive changes first, then moves to hygiene and docs once behavior is stable.

Rollback plan:

- If runtime verification fails after deployment-sensitive changes, restore the previous PM2 process state and revert the cleanup commit or patch set for the affected runtime files first.
- Documentation or `.gitignore` changes should not block runtime rollback.

## Success Criteria

- No live credentials remain hardcoded in the in-scope source files listed in this spec.
- `fb_bot` and `fb_bot/scripts/healthcheck.py` use explicit, documented config loading.
- Production bot startup fails clearly when `FB_APP_SECRET` is missing.
- Telegram forwarding and alerts in the touched files use a formatting strategy that cannot be broken by raw guest punctuation.
- In-scope scripts resolve the same default `ck_booking.db` path.
- Root `.gitignore` exists and includes `.env`, `*.db`, logs, caches, and common Python artifacts.
- Root README reflects the current folder structure and current entrypoints only.
