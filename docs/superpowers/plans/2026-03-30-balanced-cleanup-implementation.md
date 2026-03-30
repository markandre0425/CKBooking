# Balanced Cleanup Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove hardcoded secrets from the scoped cleanup files, make config loading explicit and consistent, fix Telegram formatting failures, unify the default database path behavior, and align root repo hygiene/docs with the real runtime layout.

**Architecture:** Keep the current `fb_bot` deployment model and folder layout, but normalize how configuration is loaded and how shared operational values are resolved. The implementation should favor small helper modules and behavior-preserving edits instead of broad refactors.

**Tech Stack:** Python, Flask, PM2, SQLite, requests, python-dotenv

---

## File Structure

**Create:**
- `fb_bot/root_env_config.py`
- `fb_bot/db_paths.py`
- `fb_bot/telegram_formatting.py`
- `fb_bot/test_root_env_config.py`
- `fb_bot/test_db_paths.py`
- `fb_bot/test_telegram_formatting.py`
- `/.gitignore`

**Modify:**
- `fb_bot/fb_webhook.py`
- `fb_bot/scripts/healthcheck.py`
- `fb_bot/db.py`
- `fb_bot/generate_faq.py`
- `fb_bot/refactored-group-bot-enhanced.py`
- `reminders.py`
- `inspect_db.py`
- `db_tool.py`
- `README.md`
- `docs/superpowers/specs/2026-03-30-balanced-cleanup-design.md`

**Verification targets:**
- `fb_bot/test_env_config.py`
- `fb_bot/test_property_facts.py`
- `fb_bot/test_webhook_security.py`
- new targeted tests listed above

---

## Chunk 1: Config and Secret Normalization

### Task 1: Add explicit root config loader

**Files:**
- Create: `fb_bot/root_env_config.py`
- Test: `fb_bot/test_root_env_config.py`

- [ ] **Step 1: Write the failing test**

```python
def test_load_root_env_file_sets_root_scoped_value(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=root-token\n", encoding="utf-8")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")

    from root_env_config import load_root_env_file

    load_root_env_file(env_path)

    assert os.environ["TELEGRAM_BOT_TOKEN"] == "root-token"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: FAIL because `root_env_config` does not exist yet

- [ ] **Step 3: Write minimal implementation**

Create a helper mirroring `fb_bot/env_config.py`, but explicitly loading `/home/andre/CKBOOKING/.env` with `override=True`.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/root_env_config.py fb_bot/test_root_env_config.py
git commit -m "refactor: add explicit root env loader"
```

### Task 2: Remove hardcoded secrets from scoped source files

**Files:**
- Modify: `fb_bot/refactored-group-bot-enhanced.py`
- Modify: `reminders.py`
- Test: `fb_bot/test_root_env_config.py`

- [ ] **Step 1: Write the failing test**

```python
def test_refactored_group_bot_reads_tokens_from_env():
    path = Path("/home/andre/CKBOOKING/fb_bot/refactored-group-bot-enhanced.py")
    text = path.read_text(encoding="utf-8")
    assert 'BOT_TOKEN = "' not in text
    assert 'FB_PAGE_ACCESS_TOKEN = "' not in text
```

Add an equivalent assertion for `reminders.py`.

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: FAIL because the hardcoded literals still exist

- [ ] **Step 3: Write minimal implementation**

- Replace hardcoded token literals with explicit env reads.
- For `fb_bot/refactored-group-bot-enhanced.py`, load `fb_bot/.env` explicitly.
- For `reminders.py`, load root `.env` explicitly.
- Fail clearly if required values are missing.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/refactored-group-bot-enhanced.py reminders.py fb_bot/test_root_env_config.py
git commit -m "refactor: remove hardcoded bot credentials"
```

### Task 3: Make production `FB_APP_SECRET` fail fast

**Files:**
- Modify: `fb_bot/fb_webhook.py`
- Test: `fb_bot/test_env_config.py`

- [ ] **Step 1: Write the failing test**

```python
def test_bot_requires_fb_app_secret_for_startup():
    # Assert the startup config path no longer allows an empty FB_APP_SECRET
    assert True  # replace with concrete env/loader assertion in test module
```

Use the existing env loader tests to assert that bot startup configuration treats `FB_APP_SECRET` as required.

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_env_config.py`
Expected: FAIL because `fb_webhook.py` currently only warns when the secret is missing

- [ ] **Step 3: Write minimal implementation**

- Move `FB_APP_SECRET` into the required bot runtime contract.
- Replace warning-only startup behavior with a clear startup failure for production bot process initialization.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_env_config.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/fb_webhook.py fb_bot/test_env_config.py
git commit -m "fix: require app secret for bot startup"
```

---

## Chunk 2: Telegram Reliability and DB Path Unification

### Task 4: Add Telegram-safe formatting helper

**Files:**
- Create: `fb_bot/telegram_formatting.py`
- Test: `fb_bot/test_telegram_formatting.py`

- [ ] **Step 1: Write the failing test**

```python
def test_plain_text_formatter_preserves_guest_text_without_markdown_rules():
    text = "hello *_[]()` test"
    result = prepare_plain_telegram_text(text)
    assert result == text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_telegram_formatting.py`
Expected: FAIL because helper does not exist yet

- [ ] **Step 3: Write minimal implementation**

Create a small helper that returns safe plain text payload data and a parse-mode choice appropriate for untrusted text.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_telegram_formatting.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/telegram_formatting.py fb_bot/test_telegram_formatting.py
git commit -m "fix: add telegram-safe text helper"
```

### Task 5: Use safe Telegram formatting in webhook and reminders

**Files:**
- Modify: `fb_bot/fb_webhook.py`
- Modify: `reminders.py`
- Modify: `fb_bot/scripts/healthcheck.py`
- Test: `fb_bot/test_telegram_formatting.py`

- [ ] **Step 1: Write the failing test**

```python
def test_forwarded_guest_text_with_markdown_chars_no_longer_requires_markdown_parse_mode():
    payload = build_telegram_payload("guest *_[]() message")
    assert payload.get("parse_mode") in (None, "")
```

Adapt this to the helper or payload-building shape you implement.

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_telegram_formatting.py`
Expected: FAIL because current callers still rely on parse-mode behavior unsafe for raw text

- [ ] **Step 3: Write minimal implementation**

- Route Telegram-bound user/alert content through the helper.
- Prefer plain text for guest-forwarded content and operational alerts.
- Keep the change focused on reliability, not cosmetic formatting.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_telegram_formatting.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/fb_webhook.py reminders.py fb_bot/scripts/healthcheck.py fb_bot/test_telegram_formatting.py
git commit -m "fix: make telegram forwarding resilient"
```

### Task 6: Add canonical DB path helper

**Files:**
- Create: `fb_bot/db_paths.py`
- Test: `fb_bot/test_db_paths.py`

- [ ] **Step 1: Write the failing test**

```python
def test_default_db_path_points_to_repo_root_db():
    from db_paths import get_default_db_path
    assert str(get_default_db_path()) == "/home/andre/CKBOOKING/ck_booking.db"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_db_paths.py`
Expected: FAIL because helper does not exist yet

- [ ] **Step 3: Write minimal implementation**

Create a focused DB path helper with:
- default path `/home/andre/CKBOOKING/ck_booking.db`
- single override env name: `CKBOOKING_DB_PATH`

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_db_paths.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/db_paths.py fb_bot/test_db_paths.py
git commit -m "refactor: centralize booking db path"
```

### Task 7: Update scoped DB callers to use canonical path helper

**Files:**
- Modify: `fb_bot/db.py`
- Modify: `fb_bot/generate_faq.py`
- Modify: `inspect_db.py`
- Modify: `db_tool.py`
- Test: `fb_bot/test_db_paths.py`

- [ ] **Step 1: Write the failing test**

```python
def test_generate_faq_uses_same_default_db_as_runtime():
    from db_paths import get_default_db_path
    assert str(get_default_db_path()) == "/home/andre/CKBOOKING/ck_booking.db"
```

Add assertions appropriate to the updated modules if helper-level tests are not enough.

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_db_paths.py`
Expected: FAIL until all DB consumers use the shared path behavior

- [ ] **Step 3: Write minimal implementation**

- Replace per-script hardcoded DB defaults with the shared helper.
- Keep override behavior consistent and limited to `CKBOOKING_DB_PATH`.

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_db_paths.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add fb_bot/db.py fb_bot/generate_faq.py inspect_db.py db_tool.py fb_bot/test_db_paths.py
git commit -m "refactor: unify default booking db path"
```

---

## Chunk 3: Repo Hygiene and Documentation

### Task 8: Add root `.gitignore`

**Files:**
- Create: `.gitignore`

- [ ] **Step 1: Write the failing test**

Use a file-content assertion in an existing small test module or a one-off test that checks the new file includes expected patterns:

```python
def test_root_gitignore_covers_runtime_artifacts():
    text = Path("/home/andre/CKBOOKING/.gitignore").read_text(encoding="utf-8")
    assert ".env" in text
    assert "*.db" in text
    assert "__pycache__/" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: FAIL because `.gitignore` does not exist yet

- [ ] **Step 3: Write minimal implementation**

Create `.gitignore` with entries for:
- `.env`
- `*.db`
- `*.log`
- `__pycache__/`
- `*.pyc`
- other obvious Python/runtime artifacts used in this repo

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add .gitignore fb_bot/test_root_env_config.py
git commit -m "chore: add root gitignore for runtime artifacts"
```

### Task 9: Rewrite root README to match current structure

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Write the failing test**

Use a lightweight assertion in a nearby test module or manual doc verification checklist if a doc test would add too much noise:

```python
def test_root_readme_mentions_fb_bot_and_fb_post_structure():
    text = Path("/home/andre/CKBOOKING/README.md").read_text(encoding="utf-8")
    assert "fb_bot/" in text
    assert "fb_post/" in text
    assert "fb_poster.py" not in text or "fb_post/fb_poster.py" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: FAIL because the README still reflects stale root-level entrypoints

- [ ] **Step 3: Write minimal implementation**

Update `README.md` so it:
- reflects current repo structure
- names the current bot/posting entrypoints accurately
- explains the env split clearly
- avoids stale architecture claims not backed by the repo

- [ ] **Step 4: Run test to verify it passes**

Run: `/home/andre/venv/bin/python3 -m unittest fb_bot/test_root_env_config.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add README.md fb_bot/test_root_env_config.py
git commit -m "docs: update root architecture and setup guide"
```

---

## Chunk 4: Full Verification

### Task 10: Run consolidated verification and runtime checks

**Files:**
- Modify only if verification exposes real defects in touched files

- [ ] **Step 1: Run targeted unit tests**

Run:

```bash
/home/andre/venv/bin/python3 -m unittest \
  fb_bot/test_env_config.py \
  fb_bot/test_root_env_config.py \
  fb_bot/test_db_paths.py \
  fb_bot/test_telegram_formatting.py \
  fb_bot/test_property_facts.py \
  fb_bot/test_webhook_security.py
```

Expected: all pass

- [ ] **Step 2: Run Python compile checks**

Run:

```bash
/home/andre/venv/bin/python3 -m py_compile \
  fb_bot/fb_webhook.py \
  fb_bot/env_config.py \
  fb_bot/root_env_config.py \
  fb_bot/db_paths.py \
  fb_bot/telegram_formatting.py \
  fb_bot/scripts/healthcheck.py \
  fb_bot/db.py \
  fb_bot/generate_faq.py \
  fb_bot/refactored-group-bot-enhanced.py \
  reminders.py \
  inspect_db.py \
  db_tool.py
```

Expected: exit 0

- [ ] **Step 3: Check touched files for lints**

Run the available lint/diagnostic tooling on the edited paths.
Expected: no new diagnostics

- [ ] **Step 4: Verify no hardcoded live credentials remain in scoped files**

Run a targeted search for the known token-bearing symbols and direct string assignments in the in-scope files.
Expected: no remaining hardcoded secrets in the cleaned file set

- [ ] **Step 5: Restart and verify `fb_bot` runtime**

Run:

```bash
pm2 restart fb_bot --update-env
lsof -nP -iTCP:5006 -sTCP:LISTEN
/home/andre/venv/bin/python3 /home/andre/CKBOOKING/fb_bot/scripts/healthcheck.py
python3 - <<'PY'
import requests
r = requests.post(
    "http://127.0.0.1:5006/webhook",
    data='{"object":"page"}',
    headers={"Content-Type": "application/json"},
    timeout=10,
)
print(r.status_code, r.text)
PY
```

Expected:
- listener present on `5006`
- healthcheck returns `200 OK`
- unsigned POST returns `403 Invalid signature`

- [ ] **Step 6: Commit final verification-only fixes if needed**

```bash
git add <any remaining touched files>
git commit -m "chore: complete balanced cleanup verification"
```

---

Plan complete and saved to `docs/superpowers/plans/2026-03-30-balanced-cleanup-implementation.md`. Ready to execute?
