# PROGRESS

**Sandbox limits:** the build environment had no network, no pytest, no FastAPI/LangGraph/ChromaDB/MongoDB/npm packages, no Docker. `python scripts/mini_pytest.py` → **39 passed, 2 skipped, 0 failed** here (the 2 skipped are the FastAPI end-to-end API tests; they run under real pytest once FastAPI is installed). All passing tests use a **mocked LLM**: they verify logic, not model quality.

## Verified here (tests pass)
- Security: redaction, untrusted-content fencing, path-traversal guard, URL allow-list, safe ZIP
- Python AST / JS parsing, syntax-aware chunks, hybrid BM25+vector retrieval (RRF), per-repo isolation
- Python/Node log analysis; 13 whitelisted tools with typed argument schemas (unknown/missing/wrong-typed args rejected; signatures shown to the orchestrator LLM); test-command allow-list; `validate_patch` before/after comparison logic (Docker call faked); `generate_patch`; `run_tests` returns "unverified" without Docker
- `Runner` investigation steps + plain-Python executor; LangGraph executor wiring (agent nodes + conditional edges) checked against a small stand-in that mirrors the LangGraph API, and the **real** langgraph is used automatically when installed
- ChromaDB adapter logic (persist, reload after restart, isolation, clear) checked against a fake client
- Token accounting (input/output split, optional cost from PRICE_INPUT_PER_M/PRICE_OUTPUT_PER_M, never guessed), localhost-only Host/Origin guard, evaluation text-match *proxy* (keywords defined per incident before any run), setup scripts for Windows and Linux/macOS
- Reports (JSON/MD), dependency-free PDF export (validated with `pdftotext`), persistence into 7 collections, chat-session persistence, Q&A citations
- 6 demo repos, 20 documented incidents (every log parses and points to a real file/function), evaluation harness math, frontend syntax (tsc: 0 syntax errors)

## Written but NEVER run (needs your machine)
- FastAPI app and all endpoints; `tests/test_api.py` (full flow incl. SSE, PDF, sessions) — skipped here
- React frontend build/runtime (`npm install && npm run build` not done)
- Real `langgraph`, real `chromadb`/`sentence-transformers`, MongoDB (`MongoStore`), Docker sandbox (`sandbox/Dockerfile`, `docker run` flags), GitPython tools
- OpenAI/Gemini providers; `scripts/run_eval.py`
- docker-compose and CI workflow

## Not done
- **No evaluation results exist.** Run `python scripts/run_eval.py --yes` with a live LLM; only then quote numbers.
- No end-to-end investigation with a real LLM has ever run. Do not call the project "complete" until one does.
- JS parsing is regex-based (tree-sitter not integrated); validation of JS patches is syntax-less (tests only, via `npm test` if present and the sandbox image has Node, which it currently does not).
- Single-user, no authentication.

## Next steps
1. `pip install -r backend/requirements.txt && cd backend && pytest` (real pytest, real langgraph, FastAPI API tests)
2. `sh scripts/build_sandbox.sh`; `STORE=memory VECTOR_STORE=chroma uvicorn app.main:app`; `cd frontend && npm install && npm run build && npm run dev`
3. One real investigation from the UI; fix whatever breaks
4. `python scripts/run_eval.py --yes`; put measured results into README and docs/INTERVIEW_GUIDE.md
