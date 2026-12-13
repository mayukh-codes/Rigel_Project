# Maa by Rigel

Menstrual health awareness, period tracker, Q&A, and community platform by **Rigel Foundation**.

## Local Development

1. Copy `.env.example` to `.env` and set `MAA_ADMIN_PASSWORD` (or `MAA_ADMIN_PASSWORD_HASH`):
   ```bash
   cp .env.example .env
   ```
2. Start the local dev server (do **not** use `server.py` in production):
   ```bash
   MAA_ADMIN_PASSWORD="your-dev-password" python server.py
   ```
3. Open `http://127.0.0.1:8000/`.

## Production Deployment (Hostinger / PHP)

- Upload the site files (excluding `.env`, `server.py`, `tests/`, and `__pycache__/`).
- Configure `MAA_ADMIN_PASSWORD_HASH` in `.env` or server environment variables.
- Ensure `.htaccess` is active so `/data/*.json` (user submissions), `logs/`, and `api/_*.php` are blocked from direct HTTP access and security headers are applied.
- Enable daily backups and error log monitoring (`logs/app.log`).

## Running Tests

```bash
python tests/test_api.py
```
