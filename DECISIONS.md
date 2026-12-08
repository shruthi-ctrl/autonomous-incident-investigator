# DECISIONS
1. **Dataclass settings instead of pydantic-settings** — keeps core modules importable/testable with zero installs. Pydantic is used at the API layer (pending).
2. **Python `ast` for Python, regex+brace scanner for JS** — works offline; tree-sitter is the upgrade path for JS/TS accuracy.
3. **Hybrid retrieval via Reciprocal Rank Fusion** — avoids tuning score scales between BM25 and cosine; BM25 catches identifiers, vectors catch intent.
4. **One index per repo_id; `add()` rejects foreign chunks** — enforces isolation in code, not just by convention.
5. **Single `execute_tool` choke point** — whitelist, normalised errors, no shell; every file read goes through `safe_join` and redaction.
6. **LLM decides next tool; rule-based policy is only a fallback** for malformed LLM output (and is logged as such).
7. **Mocked-LLM tests verify orchestration logic (termination, budgets, insufficient evidence, approval flag), not model quality.** Quality is measured later by the evaluation module with a live LLM.
8. **`validate_patch` returns "unverified" unless a network-less, resource-limited Docker run happens.**
9. **`Runner` + two executors.** All agent behaviour lives in one class; a plain loop and a LangGraph graph just drive it. This keeps tests deterministic without LangGraph and avoids two diverging implementations.
10. **Chroma stores chunks and vectors; BM25 is rebuilt in memory.** Restarts reuse persisted embeddings (the expensive part); keyword scoring is cheap to rebuild.
11. **Dependency-free PDF writer** instead of a PDF library: reports are plain text, and one less dependency to pin and secure.
12. **Sandbox runs tests on original AND patched copies** so a "pass" can be compared with the baseline; only allow-listed commands run; a dedicated image has pytest preinstalled because the container has no network.
13. **Tool arguments are validated from function signatures** (stdlib `inspect`), and the same signatures are put in the orchestrator prompt, so the LLM sees exactly which arguments exist and bad calls fail before running.
14. **Cost is reported only when prices are configured**; input and output tokens are tracked separately because they are priced differently.
15. **Evaluation text-match is labelled a proxy**: keywords per incident were fixed before any run; matching them does not prove the explanation is correct.
