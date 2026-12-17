# THERŌ Routine Coach

A Flask-based grooming routine recommendation demo with a six-question quiz, product catalogue, assessment insights, PDF reports, CSV exports, and day 7/21/45 check-ins.

## Project structure

```text
thero-routine-coach/
├── app.py
├── requirements.txt
├── Procfile
├── runtime.txt
├── render.yaml
├── .gitignore
├── README.md
├── instance/              # Created automatically; SQLite database lives here
├── static/
│   ├── app.js
│   └── style.css
└── templates/
    └── index.html
```

## Run locally

Python 3.12 is recommended.

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000.

## Deploy on Render

1. Push the contents of this project folder to the **root** of your GitHub repository.
2. In Render, create a **New Web Service** and select that repository.
3. Leave **Root Directory** blank (or `.`).
4. Build command: `pip install -r requirements.txt`
5. Start command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120`
6. Deploy. The `/health` endpoint should return `{"status":"ok"}`.

The included `render.yaml` provides the same build/start configuration for Render Blueprint deployment.

## Database persistence

SQLite is created automatically at `instance/thero.db`. Render's normal filesystem is ephemeral, so data can be lost when the service restarts or redeploys. For persistent production data, attach a Render persistent disk mounted at `/opt/render/project/src/instance` (adjust the mount path if your service uses a different root), or migrate to a managed PostgreSQL database.

## Notes

- Product names, benefits, and prices are illustrative sample data.
- This demo provides general grooming information, not medical advice.
- Never commit `.env` files, API keys, credentials, or real customer data.
