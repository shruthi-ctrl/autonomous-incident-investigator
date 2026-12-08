# API reference
Interactive docs: `http://localhost:8000/docs` (Swagger). All paths are under `/api`. Single-user, no authentication.

| Method & path | Purpose |
|---|---|
| GET `/health` | Status, provider, store type |
| POST `/repositories/github` `{url}` | Clone a public GitHub repo and index it (400 invalid URL, 502 clone failure) |
| POST `/repositories/upload` (multipart `file`) | Upload a ZIP (400 bad zip, 413 too large) |
| GET `/repositories` | List repositories |
| GET `/repositories/{id}/files` | Indexed source file list |
| POST `/repositories/{id}/reindex` | Rebuild the index |
| DELETE `/repositories/{id}` | Delete repo and index |
| POST `/investigations` `{repo_id, description, log_text}` | Start (202). 503 if no LLM configured |
| GET `/investigations/{id}/stream` | Server-Sent Events: workflow events, then `done` |
| POST `/investigations/{id}/cancel` | Request cancellation |
| GET `/investigations?status=&severity=&q=` | History with filters |
| GET `/investigations/{id}` | Full report (JSON) |
| GET `/investigations/{id}/report?format=md\|json\|pdf` | Download report |
| GET `/investigations/{id}/patch` | Original and proposed code, diff |
| POST `/investigations/{id}/patch/approve` | Record human approval (does not modify any repo) |
| DELETE `/investigations/{id}` | Delete record |
| POST `/qa` `{repo_id, question, session_id?}` | Repository Q&A with citations; returns `session_id` (turns persisted) |
| GET `/qa/sessions/{id}` | Stored chat session |

Errors: `{"detail": "..."}`. Requests with a non-local Host header, or a non-local Origin on POST/DELETE, get 403. POST requests are limited to 30/min per IP. Status: written and `py_compile` checked; `tests/test_api.py` exercises the full flow but has not been run yet (needs FastAPI).
