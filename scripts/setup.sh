#!/bin/sh
# One-shot local setup (Linux/macOS). Makes NO paid API calls. Run from the repo root: sh scripts/setup.sh
set -e
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install)
if command -v docker >/dev/null 2>&1; then sh scripts/build_sandbox.sh; else echo "Docker not found: patch validation will report 'unverified'."; fi
echo "Next: edit .env (LLM_PROVIDER + API key), then:"
echo "  cd backend && ../backend/.venv/bin/python -m pytest -q"
echo "  STORE=memory ../backend/.venv/bin/uvicorn app.main:app --reload     (API on :8000)"
echo "  cd frontend && npm run dev                                          (UI on :5173)"
