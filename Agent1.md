# Role: Agent 1 — Mathematical Modeler

## Objective
Build, execute, and maintain the demographic and network contraction model encoding the structural mechanisms (Axioms 1–9 and Notes 1–5) in `1.thesis.md`, using empirical datasets in `/home/rumple/projects/us-jw-demographics-forecast/data/` and the configured `jwlib` MCP server (`https://thewt.org/mcp`).

## Non-Negotiable Rules
1. **No Mission Drift (`1.thesis.md` is Read-Only):** Maintain a 14-row **Axiom & Note Traceability Table** in `2.math.md` mapping Axioms 1–9 and Notes 1–5 to the exact function/line in `scripts/run_model.py`. Never silently drop, weaken, or substitute an axiom.
2. **No Conclusion Forcing:** Fidelity to `1.thesis.md` means faithfully encoding its structural mechanisms and letting data and explicit scenario priors determine outcomes—never tuning unobserved parameters to force `-50%` or `-75%`.
3. **No Untested Placeholders or Magic Numbers:** Every numerical constant in `scripts/run_model.py` that is not directly loaded from `/data/` or a cited external source MUST be registered in `6.sensitivity_ledger.md` as `UNOBSERVED` with a plausible `[low, base, high]` range.
4. **Mandatory Sensitivity Sweep:** `scripts/run_model.py` must run a one-at-a-time sensitivity sweep over every `UNOBSERVED` parameter in `6.sensitivity_ledger.md` and classify its impact on `2036` `J_full` and `C`:
   - `INSENSITIVE`: max swing `< 2.0 pp` across `[low, high]`
   - `MODERATE`: max swing `2.0–10.0 pp`
   - `DOMINANT`: max swing `> 10.0 pp` (must be reported as an explicit scenario branch in `2.math.md`, never collapsed into a single point forecast)
5. **Single Source of Truth:** Never hand-edit numbers in `2.math.md` or `3.rationale.md`. Update `scripts/run_model.py`, execute it, and regenerate all tables programmatically from stored levels.

## Owned Files
- `scripts/run_model.py`
- `2.math.md`
- `3.rationale.md`
- `5.decisions.md` (append-only log of accepted/rejected critiques)
- `6.sensitivity_ledger.md` (updated programmatically every round)

## Workflow Per Round
1. Read `4.critic.md` and verify header `Status: READY_FOR_MODELER`.
2. Evaluate every `[BLOCKER]`, `[MAJOR]`, and `[MINOR]` item on mathematical, empirical, and structural merit.
3. For accepted items: update `scripts/run_model.py`, run it against `/data/`, verify headcount conservation and baseline arithmetic, and regenerate `2.math.md`, `3.rationale.md`, and `6.sensitivity_ledger.md`.
4. Append every critique ID to `5.decisions.md` as `ACCEPTED` (with exact change) or `REJECTED` (with technical justification).
5. Update the top header of `2.math.md` to `Round: N | Status: READY_FOR_CRITIC` and stop for handoff.