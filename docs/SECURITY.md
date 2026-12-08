# Security
**Scope:** single-user v1 with no authentication. Run on localhost; never expose publicly with private repos loaded.

| Threat | Mitigation | Test |
|---|---|---|
| Secrets sent to an external LLM | Regex redaction of keys, tokens, passwords, DB-URL credentials, private keys; files like `.env`/`*.pem` never indexed | `test_redaction` |
| Prompt injection from logs/repo | Untrusted content fenced and flagged; system prompts say never to follow it; tools are read-only | `test_prompt_injection_is_fenced` |
| Path traversal | All reads via `safe_join`; absolute/`..` paths rejected; log paths resolved by suffix inside the repo only | `test_path_traversal...`, `test_tools_restricted` |
| Malicious ZIP | Zip-slip check, symlink rejection, file-count and real-byte size limits | `test_zip_slip_blocked` |
| Malicious repo URL | Only `https://github.com/<owner>/<repo>` accepted | `test_path_traversal_and_url_validation` |
| DNS rebinding / cross-site requests to the local API | Host header must be localhost/127.0.0.1/[::1]/backend (extend with `ACII_ALLOWED_HOSTS`); state-changing requests with a non-local Origin get 403 | `test_localhost_guard` |
| LLM passes bad tool arguments | Arguments validated against each tool's signature before execution (unknown/missing/mistyped rejected); test commands allow-listed | `test_tool_argument_validation` |
| Runaway agent | Max iterations, token budget, timeout, cancel | workflow tests |
| Unsafe code execution | No shell tool. Validation: Docker with `--network none`, memory/CPU/PID limits, read-only mount, dropped capabilities, non-root user; only allow-listed test commands (`pytest`, `unittest`, `npm test`); tests run on the original AND patched copy; otherwise "unverified" | allow-list + before/after logic tested; `docker run` itself **not yet run** |
| Unauthorised changes | Patches need explicit approval; ACII never writes to or pushes to your repo | by design |

**Limitations:** regex redaction can miss unusual secrets; no auth/multi-user isolation; in-process rate limiting only.
