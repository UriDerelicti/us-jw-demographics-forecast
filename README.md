# U.S. Jehovah's Witness Demographic & Network Contraction Forecast (`v7.0-R8`)

An open, fully reproducible, pure-Python demographic and congregation-network contraction model for Jehovah's Witnesses in the United States (`1950–2036`), paired with a single self-contained SQLite database containing:

1. **76-Year U.S. Watchtower Historical Panel (`1950–2025`)** — verified from primary Watchtower Yearbook / Service Year reports.
2. **Exact CDC/NCHS `2024` Period Life Tables (`NVSR 75-05`, Tables 2–3)** — single-year male/female mortality schedules (`ages 0–100+`) weighted by JW age/sex composition.
3. **Pew `2023–24` Religious Landscape Study (`RLS-III`) PUF Cross-Tabs (`N = 36,908`)** — weighted current/raised-in JW retention, conversion share, birth-decade cohorts, in-person vs. online attendance, party ID, and same-sex marriage support.
4. **Complete `Dec 2026` U.S. Kingdom Hall & Congregation Snapshot (`5,248` physical halls / `11,753` congregations / `340` groups)** — collected from `hub.jw.org`'s public meeting-search API (`0` tile errors).
5. **Complete `2027` U.S. Regional Convention Baseline (`506` conventions / `123` venues)** — showing JW-owned Assembly Halls (`64.0%`) vs. rented civic arenas (`36.0%`).

Zero external Python packages required (`Python 3.10+` standard library only).

---

## Key Empirical & Forecast Highlights

### Model Forecasts (`M = 40` CRN Seeds × `N = 400` Congregation Nodes, `v7.0-R8`)
Both passing branches share identical `2015→2025` backcast residuals (`P_rep: -1.0 pp`, `M: +1.0 pp`, `C: -0.2 pp`; `±2.0 pp` gate):

| Branch | `SY2026` `P_rep` (YoY) | `SY2026` Baptisms (YoY) | `2036` vs. `2015` **E1** (2015 Rules) | `2036` vs. `2015` **E3** (`J_full` In-Person) | `2036` vs. `2015` **E5** (`P_rep`) | `2036` vs. `2015` Congregations `C` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`LB-1`** (Trend Floor) | `1,246,709` (`-0.22%`) | `24,290` (`+1.85%`) | **`-47.4%`** | **`-45.9%`** | **`-1.1%`** | **`-32.1%`** (Rural `-80.6%`) |
| **`LB-2`** (Realistic Stress) | `1,237,976` (`-0.92%`) | `21,291` (`-10.72%`) | **`-60.2%`** | **`-59.4%`** | **`-17.0%`** | **`-37.6%`** (Rural `-87.8%`) |

### New External Empirical Benchmarks (`2023–2027`)
* **Pew `2023–24` `RLS-III` (`N = 36,908`, `n = 113` current JWs, `n = 158` raised-in JWs):**
  * U.S. adult JW self-ID fell to **`0.42%`** (`1,071,097` adults, **`-45.4%`** vs. Pew 2014).
  * Raised-in retention: **`34.43%`** (`65.57%` left). Convert share of current JWs fell from `65%` (`2014`) to **`46.53%`**.
  * `2000s` birth cohort (`18–23`) collapsed to **`0.2%`** (`n = 1`), while **`35.0%`** were born in the `1950s` or earlier (`64+`).
  * Weekly online attendance: **`42.51%`**; Party ID (Dem/Rep + leaners) rose from `25%` to **`46.46%`**; Same-sex marriage favorability: **`15.73%`**.
* **Live U.S. Kingdom Halls (`Dec 2026`):** **`11,753`** congregations across **`5,248`** physical halls (`2.24` congs/hall; `1,845` single-congregation halls = `35.2%`; `64.3%` English / `28.3%` Spanish).
* **Scheduled `2027` U.S. Regional Conventions:** **`506`** conventions across **`123`** venues — **`64.0%`** (`324`) packed into **`38` JW-owned Assembly Halls/Convention Centers**.

---

## Quick Start (Reproduce Everything)

```bash
# 1. Run the full CRN ensemble (M=40 x N=400), 66-param OAT sweep, & 14 axiom ablations (~5 min)
python3 scripts/run_model.py

# 2. Regenerate 2.math.md and 3.rationale.md byte-identically from outputs/results.json
python3 scripts/render_docs.py

# 3. Re-collect live U.S. Kingdom Halls or Regional Conventions from hub.jw.org
python3 scripts/scrape_jw_halls_us.py
python3 scripts/scrape_jw_conventions_us.py
```

---

## Inside the SQLite Database (`data/us_watchtower_panel_1950_2025.sqlite`)

SQLite is a single portable file containing named **tables** (just like tabs in an Excel spreadsheet). You can open it with `sqlite3`, DB Browser for SQLite, Python, or R:

| Table Name | Rows | Contents |
| :--- | :---: | :--- |
| `watchtower_panel` / `watchtower_panel_wide` | `76 yrs` | Verified `1950–2025` U.S. Service Year statistics (`avg_publishers`, `baptisms`, `memorial_attendance`, `congregations`, `hours`, `pioneers`) |
| `nvsr_2024_hazard_schedule` | `101` | Exact CDC/NCHS `NVSR 75-05` single-year mortality rates (`ages 10–100+`) + 2014 JW age weights |
| `weighted_mortality_curve` | `30` | Annual age/sex-weighted JW congregation mortality & implied deaths (`2007–2036`) |
| `pimi_quadrant_estimates` | `17` | Survey-anchored & composite PIMI/PIMO/POMI/POMO estimates (`ARIS`, `Pew`, `PRRI`) |
| `pew_rls_2023_24_jw_crosstabs` | `64` | Weighted & unweighted Pew `2023–24` `RLS-III` JW vs. U.S. cross-tabs (attendance, birth decade, gender, education, party ID, SSM, retention) |
| `jw_kingdom_halls` | `6,742` | Physical Kingdom Hall locations (`hall_id`, GPS `latitude`/`longitude`) |
| `jw_congregations` | `15,384` | All scraped congregations & groups (`11,753` U.S. 50+DC congs + `340` groups + border tiles; address, state, language, meeting days/times) |
| `jw_languages` | `762` | `hub.jw.org` language GUID → name lookup |
| `jw_conventions` | `662` | Scheduled `2027` Regional Conventions (`506` U.S. 50+DC + `23` PR + border; venue, Assembly Hall flag, dates, language) |

---

## Repository Guide

* [`1.thesis.md`](1.thesis.md) — Original structural thesis, axioms (`AX1–AX9`), and notes (`N1–N5`).
* [`2.math.md`](2.math.md) — Programmatically generated mathematical specification, scenario tables (`3.0–3F`), sensitivity branches, and Data-Alignment Map.
* [`3.rationale.md`](3.rationale.md) — Programmatically generated technical appendix (`1950–2025` era summary, `1977–2025` residual flow ledger, ablations, falsification watchlist).
* [`4.critic.md`](4.critic.md) & [`5.decisions.md`](5.decisions.md) — Independent adversarial audit rounds (`R1–R8`) and full decision log.
* [`6.sensitivity_ledger.md`](6.sensitivity_ledger.md) & [`params_registry.json`](params_registry.json) — Complete `66`-parameter `UNOBSERVED` OAT sensitivity ledger across all `7` reported estimands.
* [`outputs/reddit_us_kingdom_halls_2026.md`](outputs/reddit_us_kingdom_halls_2026.md) & [`outputs/reddit_us_conventions_2027_archive.md`](outputs/reddit_us_conventions_2027_archive.md) — Public summary write-ups of the `Dec 2026` Kingdom Hall and `2027` Convention datasets.

*(Note: Raw Pew `2023–24` RLS-III Public Use File CSV/SAV files are excluded via `.gitignore` due to size and Pew's redistribution terms; download them directly from Pew Research Center to re-run `scripts/extract_pew_2023_24_rls3.py`.)*

## License
MIT License — see [`LICENSE`](LICENSE). Feel free to fork, audit, extend, or re-run longitudinally.
