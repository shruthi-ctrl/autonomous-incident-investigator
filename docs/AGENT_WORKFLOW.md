# Agent workflow
Steps live in `workflows/investigation.py` (`Runner`); the LangGraph graph is in `workflows/graph.py`.

1. **Orchestrator** receives the redacted description and log (fenced as untrusted data) plus an evidence summary, and replies with JSON: call a tool (with args and a reason) or conclude.
2. The tool runs through `execute_tool` (whitelist, validated paths). Success or failure becomes **evidence** and a timeline event.
3. Loop until: the orchestrator concludes, `max_iterations` is reached, the token budget is spent, the timeout hits, or the user cancels.
4. **Root cause analysis** gets only the recorded evidence. If it cannot name a file with sufficient evidence, the status is `insufficient_evidence` and nothing else is claimed.
5. **Fix**: reads the failing function, asks for a corrected version, builds a unified diff, runs `validate_patch` (tests before vs after in Docker when a test command is detected). The patch always starts `approved: false`.

**Autonomy:** the LLM chooses each next tool. A rule-based fallback runs only when the LLM output is invalid, and the timeline says so.

**Two executors, one set of steps.** `Runner` (decide / execute / analyse / fix / finalize) holds all behaviour. `run_investigation` drives it with a plain loop; `workflows/graph.py` wires the same steps into a LangGraph `StateGraph`: `orchestrator` -> conditional edge -> `code_analysis_agent` | `log_analysis_agent` | `git_history_agent` -> back to `orchestrator`; on conclude -> `root_cause_agent` -> (sufficient) `fix_validation_agent` -> `finalize`, or END when evidence is insufficient. `stop` handles cancel/timeout/budget. Tests assert both executors produce identical timelines and patches. The graph wiring was verified against a stand-in for the LangGraph API; the real library is used automatically when installed.

**Termination statuses:** `completed`, `insufficient_evidence`, `cancelled`, `timeout`, `budget_exhausted`, `error`.
