# Maa by Rigel

Menstrual health awareness, period tracker, Q&A, and community platform by **Rigel Foundation**.

## Local Development

```bash
python server.py
```

Open `http://127.0.0.1:8000/` in your browser.
*(Community stories are hardcoded in `index.html`; `server.py` also handles `api/submit_form.php` and `api/log_query.php` for local testing.)*

## Production Deployment (Hostinger / PHP)

- Upload the site files (excluding `server.py`, `tests/`, and `__pycache__/`).
- Ensure `.htaccess` is active so `/data/*.json`, `logs/`, and `api/_*.php` are blocked from direct HTTP access and security headers are applied.

## Running Tests

```bash
python tests/test_api.py
```
