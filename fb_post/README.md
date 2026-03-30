# fb_post — Facebook page posting

Entry point: `fb_poster.py` (Telegram preview, scheduling helpers, posting).

## Configuration

- Environment is loaded explicitly from **`fb_post/.env`** (same folder as `fb_poster.py`), so you can run the script from the repo root without relying on the current working directory.
- Required variables are validated at startup (see `_REQUIRED_VARS` in `fb_poster.py`), including `FB_PAGE_ACCESS_TOKEN`, `WEATHER_API_KEY`, `BOT_TOKEN`, `GROUP_ID`, `GEMINI_API_KEY`.

## Run

```bash
/home/andre/venv/bin/python3 /home/andre/CKBOOKING/fb_post/fb_poster.py
```

Use flags and behavior documented in `fb_poster.py` (or `--help` if implemented).

## Relation to `fb_bot/`

- **`fb_bot/`** handles Messenger guest webhooks (Joy).
- **`fb_post/`** handles page posting workflows. They share concepts (tokens, calendar) but use separate colocated `.env` files unless you intentionally sync keys.
