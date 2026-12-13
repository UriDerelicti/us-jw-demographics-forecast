# Two-Agent Modeler vs. Critic Runbook

## 1. Why Manual Handoffs Beat Polling
- **Zero race conditions or timeouts:** Neither agent reads a half-written file or burns context in a `sleep` loop.
- **You act as Referee (30 seconds/round):** You prevent both agents from drifting away from `1.thesis.md` or agreeing on untested magic numbers.

## 2. Folder Layout & Ownership
| File | Owner | Role |
| :--- | :--- | :--- |
| `1.thesis.md` | **Read-Only (You)** | Immutable axioms (1–9) and notes (1–5). Neither agent may edit. |
| `scripts/run_model.py` | **Agent 1 (Modeler)** | Single source of truth for all calculations and sensitivity sweeps. |
| `2.math.md` | **Agent 1 (Modeler)** | Main model spec, Axiom Traceability Table, and programmatic results. |
| `3.rationale.md` | **Agent 1 (Modeler)** | Technical appendix, calibration tables, and falsification watchlist. |
| `5.decisions.md` | **Agent 1 (Modeler)** | Append-only log of every accepted/rejected critique. |
| `6.sensitivity_ledger.md` | **Agent 1 (Modeler)** | Mandatory `[low, base, high]` sweep table for every `UNOBSERVED` placeholder. |
| `4.critic.md` | **Agent 2 (Critic)** | Current round's open audit findings (`[BLOCKER]`, `[MAJOR]`, `[MINOR]`). |

## 3. Step-by-Step Execution (2 Antigravity Windows)
1. **Setup:** Place `Agent1.md`, `Agent2.md`, `4.critic.md`, `5.decisions.md`, and `6.sensitivity_ledger.md` in `/home/rumple/projects/us-jw-demographics-forecast/` alongside `1.thesis.md`, `2.math.md`, and `3.rationale.md`.
2. **Open Window B (Agent 2 — Critic) FIRST** (since `2.math.md` already has a draft). Select a claude model. Paste:
   > Read `Agent2.md` and execute Round 1. Audit `2.math.md`, `3.rationale.md`, and `scripts/run_model.py` (if present) against `1.thesis.md` and write your findings to `4.critic.md`.
3. **Open Window A (Agent 1 — Modeler)** once Agent 2 finishes. Select a gemini neon model. Paste:
   > Read `Agent1.md` and execute Round 1. Review `4.critic.md`, update `scripts/run_model.py`, `2.math.md`, `3.rationale.md`, `5.decisions.md`, and `6.sensitivity_ledger.md`.
   
   
   
4. **Your 30-Second Referee Check (between every round):**
   - Check `6.sensitivity_ledger.md`: Did any `UNOBSERVED` placeholder swing the 2036 result by `> 10 pp` (`DOMINANT`)? If yes, make sure it is shown as a scenario branch, not hidden as a single number.
   - Check `5.decisions.md`: Did Agent 1 reject a legitimate critique or quietly drop an axiom from `1.thesis.md`? If yes, add a 1-line note at the bottom of `4.critic.md` before triggering Agent 2.
   
   
5. **Trigger Next Round in Window B:**
   > Execute Round 2 per `Agent2.md`. Check `5.decisions.md`, re-run `scripts/run_model.py`, verify `6.sensitivity_ledger.md`, and overwrite `4.critic.md`.
6. **Stop Condition:** Halt when `4.critic.md` shows `Status: CONVERGED` (`BLOCKERS=0` and `MAJORS=0`) or after **Round 5**.



re-run python3 scripts/add_pimi_and_mortality_to_db.py after any full panel rebuild to restore these four tables.
