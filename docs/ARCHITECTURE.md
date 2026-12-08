# Architecture
ACII is a **modular monolith**: one FastAPI process, one React frontend, MongoDB for records, an in-process hybrid index (optionally persisted in ChromaDB), and an optional Docker sandbox for patch validation.

| Layer | Module | Responsibility |
|---|---|---|
| API | `app/api/routes.py`, `app/main.py` | REST + SSE, validation, rate limit, error handling |
| Ingestion | `services/ingestion.py` | Clone/unzip, filter files, size limits |
| Parsing | `parsers/code_parser.py`, `parsers/log_parser.py` | Symbols, imports, line ranges; tracebacks |
| RAG | `rag/chunker.py`, `rag/retriever.py` | Function-level chunks, BM25 + vector + RRF, per-repo isolation |
| Tools | `tools/registry.py` | 11 whitelisted, read-only tools; one `execute_tool` choke point |
| Workflow | `workflows/investigation.py`, `workflows/graph.py` | `Runner` steps (budgets, RCA, patch) + plain and LangGraph executors |
| Services | `services/llm.py`, `report.py`, `qa.py` | Provider interface, reports, Q&A |
| Storage | `database/store.py` | `InMemoryStore` / `MongoStore` behind one interface |
| Evaluation | `evaluation/runner.py` | Agent vs direct-LLM baseline metrics |
| Security | `security/*` | Redaction, path safety, safe ZIP, URL allow-list |

**Data flow:** add repo → filter + parse + chunk → index → start investigation → orchestrator picks tools → evidence recorded → RCA from evidence only → optional patch → validation (or "unverified") → stored report.

**Why a monolith:** one developer, small repos, easy to run and explain; modules are separated so any one could become a service later.

**Known gaps:** API, frontend, MongoDB, real ChromaDB/LangGraph and the Docker sandbox have not yet been run for real (see PROGRESS.md).
