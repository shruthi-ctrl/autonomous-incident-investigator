# Interview guide
Answers match what is actually built (see PROGRESS.md). When asked about results, quote only numbers from `evaluation-results/` produced by `scripts/run_eval.py`. If something is "written but not run", say so; honesty about limits is a strength.

## Key decisions
- **Modular monolith** over microservices: one developer, small repos, simple to run and explain.
- **Hybrid retrieval (BM25 + vectors, RRF)**: identifiers need keyword match, intent needs semantics.
- **Function-level chunks**: results map to real code units with file and line numbers.
- **Whitelisted read-only tools**: autonomy without shell access.
- **Evidence-only RCA with an "insufficient evidence" outcome**: avoids hallucinated root causes.

## A. Project and motivation
1. **What does ACII do?** It investigates software incidents: indexes a repo, lets an LLM agent choose tools to collect evidence from code, logs and git, then reports a root cause, a proposed patch and a report.
2. **Why is it more than a chatbot wrapper?** It has ingestion, parsing, hybrid retrieval, a tool registry, a budgeted agent loop, validation, reports, an API and a UI. The LLM is one component.
3. **Who is the user?** A developer debugging an incident in a small or medium Python/JS repo.
4. **What did you build vs. use?** I built parsing, chunking, retrieval, tools, workflow, security, reports and evaluation harness; I use LLM APIs, Sentence Transformers, GitPython, FastAPI, React.
5. **What is not finished?** Check PROGRESS.md: the real end-to-end run with a live LLM and the evaluation numbers are the main gaps; several components are unit-tested against stand-ins but not yet run for real.

## B. Code understanding and RAG
6. **Why syntax-aware chunking?** Fixed windows cut functions in half and lose names; function chunks keep meaning and metadata.
7. **How do you parse Python?** The `ast` module: functions, methods, classes, signatures, docstrings, start/end lines, imports.
8. **How do you parse JavaScript?** A regex plus brace-matching scanner. Limitation: misses unusual syntax; tree-sitter is the upgrade.
9. **What if a function is huge?** Over 80 lines it is split into overlapping windows that keep the symbol name.
10. **What about module-level code?** Uncovered lines (imports, constants) are chunked separately so nothing is invisible.
11. **Why hybrid search?** BM25 finds exact identifiers like `get_secret_key`; embeddings find "login fails" ~ `verify_login`.
12. **What is Reciprocal Rank Fusion?** Combine rankings with score = sum of 1/(60+rank). It avoids normalising BM25 and cosine scores.
13. **How do you split `getUserName`?** The tokenizer also emits `get`, `user`, `name` so camelCase and snake_case match natural language.
14. **How is repository isolation enforced?** One index per repo_id, and `add()` raises if a chunk's repo_id differs. Tested.
15. **Which embedder?** Sentence Transformers (`all-MiniLM-L6-v2`) for production; a deterministic hashing embedder for offline tests, which is weak semantically.
16. **How do you stop sending the whole repo to the LLM?** Only top-k retrieved snippets or specific function reads are sent.
17. **How do citations stay honest in Q&A?** They are built from retrieved chunk metadata, never from model output.
18. **How would you scale retrieval?** Chroma persistence exists (`VECTOR_STORE=chroma`); next: incremental re-indexing by file hash, larger embedders, a reranker.

## C. Agents and workflow
19. **How is it autonomous?** The orchestrator LLM picks the next tool each iteration, based on evidence so far.
20. **What if the LLM returns garbage?** A rule-based fallback picks a sensible next step and the timeline records that it did.
21. **How does it stop?** Conclusion, max iterations, token budget, timeout, cancel, or an error. Each maps to a status.
22. **What is "insufficient evidence"?** If RCA cannot name a file with sufficient evidence it reports that and proposes nothing. Tested with a mock.
23. **Why not a fixed pipeline?** A fixed sequence wastes calls and cannot adapt (e.g. skip git history for a typo-level bug).
24. **Are there separate agents?** Yes as graph nodes: orchestrator, code-analysis, log-analysis, git-history, root-cause and fix/validation, with conditional edges. They share one state and one set of `Runner` steps rather than being separate processes.
25. **Why LangGraph?** It models the loop as nodes and conditional edges over shared state, which makes the agent flow explicit and extendable. A plain-Python executor runs the same steps, and tests check both give identical results.
26. **How do you manage token cost?** Token budget, evidence summaries instead of full outputs, truncated reads, a small model by default.
27. **How do you reduce hallucination?** Evidence-only RCA prompt, "hypothesis not fact" wording, alternative hypotheses, an explicit insufficient outcome, human approval.
28. **Correlation vs causation in git history?** The git tool's output carries a note that recent commits are correlation; RCA must cite evidence, not just a recent commit.
29. **How does the agent find the real cause when the stack trace points to a symptom?** It can follow callers with `find_related_functions` and read the calling function; demo incidents EVAL-012 and EVAL-020 test this (results come from a real run).
30. **Temperature?** 0, for repeatability.

## D. Tools and security
31. **How do you prevent arbitrary file access?** Every path goes through `safe_join`; `..`, absolute paths and ignored files are rejected.
32a. **How do you validate what the LLM asks a tool to do?** Arguments are checked against the tool's signature (unknown, missing, wrong types rejected) before execution, and the same signatures are in the prompt.
32b. **How do you protect a local-only API?** Host-header allow-list against DNS rebinding and Origin check on state-changing requests; no auth in v1, so never expose it publicly.
32. **Why no shell tool?** It is the biggest risk with untrusted repos; the 11 tools are narrow and read-only except validation.
33. **How do you handle absolute paths in logs?** `resolve_repo_path` maps `/app/src/user.js` to `src/user.js` by suffix, only if that file exists in the repo.
34. **What is prompt injection here?** A log or file might say "ignore instructions". Content is fenced, flagged, and the system prompt says it is data; tools cannot change anything.
35. **How is redaction done?** Regexes for keys, tokens, passwords, DB-URL credentials and private keys, applied to logs, file reads and prompts. Limit: unusual formats can slip through.
36. **How do you secure ZIP upload?** Zip-slip check, symlink rejection, file-count cap, counting real bytes written (not declared sizes).
37. **How is a GitHub URL validated?** A strict regex for `https://github.com/<owner>/<repo>`; nothing else is cloned.
38. **How is patch validation made safe?** Copy the repo, apply the patch, run tests in Docker with no network, memory/CPU/PID limits, read-only mount and dropped capabilities. If Docker is unavailable the result is "unverified". Written but not yet run, say so.
39. **Why require approval?** AI patches can be wrong; ACII never writes to or pushes to your repo.
40. **What is missing for production?** Authentication, multi-user isolation, secrets management, audit logs, persistent rate limiting.

## E. Backend, data, frontend
41. **Why FastAPI?** Typed Pydantic models, automatic docs, async streaming for SSE.
42. **Why SSE instead of WebSockets?** One-way server-to-browser updates; simpler and proxy-friendly.
43. **How does the live page work?** The investigation runs in a thread and appends events; the stream endpoint sends new ones; the UI shows exactly those events (no invented progress).
44. **Why MongoDB?** Reports and evidence are nested documents with varying shape. A store interface (with in-memory fallback) keeps tests simple.
45. **How does the UI show diffs?** Monaco `DiffEditor` side by side with original and proposed function code.

## F. Testing, evaluation, honesty
46. **What do your tests prove?** With a mocked LLM they prove orchestration (termination, budgets, fallback, approval flag), parsing, retrieval, security rules and reports, not model quality.
47. **How do you measure model quality?** `scripts/run_eval.py` runs 20 documented incidents with known root causes: root-cause file/function accuracy, retrieval precision/recall, patch validation rate, time, tool calls, tokens.
48. **What is the baseline?** One direct LLM call with the log and truncated source, no tools or retrieval. Comparing the two shows whether the agent adds value; I report whatever the numbers say.
49. **What are the evaluation limits?** Small synthetic bugs; results will not generalise to large repos; 20 incidents is a small sample.
50. **What would you do next?** LangGraph port, ChromaDB persistence, tree-sitter, more and harder incidents, auth, run Docker validation on real test suites.

## Resume wording (use only what you verified)
"Built ACII, an incident-investigation system with a budgeted LLM tool-calling agent, hybrid BM25+vector code retrieval, secure repo ingestion and a React/FastAPI interface; evaluated against N documented incidents versus a direct-LLM baseline." Fill N and any metrics only from `evaluation-results/`.
