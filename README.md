# Autonomous Codebase & Incident Investigator (ACII)

An AI platform that investigates software incidents: it ingests a Python/JavaScript repository, indexes it with syntax-aware chunking and hybrid retrieval, lets an LLM-driven agent choose read-only tools to gather evidence from code, logs and git history, and produces an evidence-backed root cause, a proposed patch and a report. If the evidence is not enough, it says so instead of guessing.

> **Status: work in progress.** See [PROGRESS.md](PROGRESS.md) for exactly what is verified. Not yet run end to end with a live LLM, so no accuracy or performance numbers are reported here.

## Problem
Debugging production incidents means jumping between stack traces, source files and commit history. ACII automates the evidence gathering and keeps humans in control: it never edits your repository, and every patch needs explicit approval.

## Features (built)
Repository ingestion (GitHub URL / ZIP, safe extraction, size limits, secret-file exclusion) - Python AST + JS parsing - function-level chunks with file/line metadata - BM25 + vector retrieval fused by RRF, isolated per repository - Python/Node log and stack-trace analysis with secret redaction - 11 whitelisted read-only tools - LangGraph investigation workflow (orchestrator + code/log/git/RCA/fix agent nodes) with iteration/token/time limits and cancellation - evidence-based root cause with alternative hypotheses and "insufficient evidence" outcome - patch + unified diff, validation compares tests before vs after the patch inside a network-less Docker sandbox (marked *unverified* when Docker is unavailable) - Markdown/JSON/PDF incident reports - codebase Q&A with citations - evaluation harness with direct-LLM baseline - FastAPI REST + SSE API - React dark-theme dashboard with Monaco diff viewer.

## Architecture
```mermaid
flowchart LR
  UI[React + Monaco] -->|REST / SSE| API[FastAPI]
  API --> ING[Ingestion: clone / safe ZIP]
  ING --> PARSE[Parsers + chunker]
  PARSE --> IDX[Hybrid index per repo]
  API --> WF[Investigation workflow]
  WF --> TOOLS[Whitelisted tools]
  TOOLS --> IDX
  TOOLS --> GIT[GitPython]
  WF --> LLM[OpenAI / Gemini]
  API --> DB[(MongoDB)]
  TOOLS --> SBX[Docker sandbox, no network]
```

## Agent workflow
```mermaid
flowchart TD
  S[Start] --> O{Orchestrator picks next step}
  O -->|tool| T[Execute whitelisted tool] --> E[Record evidence] --> B{Budget / iterations / cancel?}
  B -->|continue| O
  B -->|stop| R
  O -->|conclude| R[Root cause analysis from evidence only]
  R -->|insufficient| X[Report insufficient evidence]
  R -->|sufficient| F[Propose patch + diff] --> V[validate_patch] --> D[Done: needs human approval]
```
Logs, repo files and tool outputs are fenced as untrusted data before reaching any prompt.

## Run locally
Quick path: `sh scripts/setup.sh` (Windows: `powershell -ExecutionPolicy Bypass -File scripts/setup.ps1`), then edit `.env`. Manual steps:
```bash
cp .env.example .env            # set LLM_PROVIDER=openai|gemini and the API key
cd backend && pip install -r requirements.txt
STORE=memory uvicorn app.main:app --reload      # or start MongoDB and omit STORE
cd ../frontend && npm install && npm run dev    # http://localhost:5173
```
Docker: `docker compose up --build` (UI on :5173, API on :8000, docs at :8000/docs). First run `sh scripts/build_sandbox.sh` to build the test-runner image used for patch validation. Set `VECTOR_STORE=chroma` to persist vectors in ChromaDB.

## Tests
`cd backend && pytest` (or `python scripts/mini_pytest.py` without pytest; API tests need FastAPI). LLM calls are mocked, so these verify workflow logic, security rules and tooling, not model quality.

## Security
Secret redaction before LLM calls, localhost-only Host/Origin guard, typed tool-argument validation, path-traversal guard, GitHub-URL allow-list, safe ZIP extraction, size limits, tool whitelist (no shell), rate limiting, prompt-injection fencing, human approval for patches, no authentication in v1 (**single-user: do not expose publicly**).

## Known limitations
No end-to-end run with a live LLM yet, so no accuracy numbers - API, frontend, MongoDB, ChromaDB, LangGraph and the Docker sandbox are written and unit-tested against stand-ins but have not been run for real - JS parsing is regex-based (tree-sitter planned) - sandbox image has Python/pytest only (JS patch tests need a Node image) - single-user, no authentication.
