# Demo guide (3 minutes)
Prepare: `.env` with a real provider key, API and frontend running, a demo repo zipped (e.g. `demo-repositories/demo-division-by-zero`).
1. **(0:00)** Repositories: upload the ZIP. Point out file count, chunk count, secret files excluded.
2. **(0:30)** New investigation: paste `incident.log` and a one-line description.
3. **(0:45)** Live page: narrate the *real* tool calls as they appear (analyse_logs, read_function ...). Mention the iteration/token limits.
4. **(1:30)** Root cause: location, confidence, alternative hypotheses, evidence list. Stress "hypothesis, not confirmed".
5. **(2:00)** Code fix: Monaco diff; validation badge (say honestly if it is "unverified"); click Approve and explain that you apply the diff yourself.
6. **(2:30)** Chat: ask "where is the average computed?" and show the file:line citations. Download the Markdown report.
Show one **insufficient evidence** run (description with no log) to prove it does not hallucinate.
Say only what you measured: after `scripts/run_eval.py --yes`, quote those results and the baseline comparison.
