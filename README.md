# CompanyShortlisting — Auth Demo (Flask)

This is a minimal Flask project demonstrating:

- User registration and login
- User dashboard
- Admin login and admin dashboard

Quick setup (macOS, zsh):

1. Create and activate a virtualenv:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Initialize the database and run the app:

```bash
python app.py
```

4. Open http://127.0.0.1:5000 in your browser.

Tests:

```bash
pytest -q
```

Notes:

- For demo purposes this uses SQLite (file `app.db`).
- Default admin can be created via the register form and then set `is_admin` manually in the DB, or you can extend the script to create a seeded admin.
- By default the app falls back to SQLite (`app.db`). To use MySQL set either a full `DATABASE_URL` env var (for example `mysql+pymysql://user:pass@host/dbname`) or set the following env vars: `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_HOST` (optional, defaults to `localhost`), and `MYSQL_DB`.
  Example using zsh:

```bash
export MYSQL_HOST=localhost
export MYSQL_USER=root
export MYSQL_PASSWORD=''
export MYSQL_DB=comsho
python app.py
```
