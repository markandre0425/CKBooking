# v2 Branch Creation Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a new branch `v2` from `main` to begin major version updates, while ensuring current work is preserved and system health is verified.

**Architecture:** Standard Git branching strategy. We will ensure the working directory is clean or changes are intentionally carried over before branching.

**Tech Stack:** Git, Bash, Python (for healthcheck).

---

### Task 1: Environment Preparation and Branching

**Files:**
- Modify: Git Branch state

- [ ] **Step 1: Check current Git status**
Run: `git status`
Expected: Identify modified/deleted files in `fb_bot/`.

- [ ] **Step 2: Commit current changes to main (Optional but recommended)**
Run: `git add . && git commit -m "chore: save current work before v2 branching"`
Expected: Clean working directory.

- [ ] **Step 3: Create and switch to v2 branch**
Run: `git checkout -b v2`
Expected: Switched to a new branch 'v2'.

- [ ] **Step 4: Verify branch creation**
Run: `git branch`
Expected: Output shows `* v2`.

### Task 2: Post-Branching Health Audit

**Files:**
- Test: `fb_bot/scripts/healthcheck.py`

- [ ] **Step 1: Run system healthcheck**
Run: `python3 fb_bot/scripts/healthcheck.py`
Expected: All services status OK.

- [ ] **Step 2: Run security and port audit**
Run: `netstat -tuln && ps aux | grep gunicorn`
Expected: Verify services are bound to correct ports and restricted to localhost where applicable.

- [ ] **Step 3: Trigger verification-before-completion skill**
Run: `@verification-before-completion`
Expected: Final sign-off on system stability.

- [ ] **Step 4: Commit branch state**
Run: `git push origin v2`
Expected: Branch pushed to remote repository.
