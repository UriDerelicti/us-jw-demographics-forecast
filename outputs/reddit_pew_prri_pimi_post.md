# Estimating PIMO / PIMI / POMI / POMO From the Pew 2023–24 Religious Landscape Study Microdata

**TL;DR:** Pulling the raw Pew 2023–24 Religious Landscape Study Public Use File (`N = 36,908` U.S. adults; `n = 113` current JWs; `n = 158` raised-in JWs) and splitting respondents by weekly meeting attendance:
* **PIMO floor among weekly-attending JWs (`n = 87`):**
  * **26.2% ± 6.4 pp (`30/87`)** trip at least one **hard** PIMO marker (explicitly identify as Rep/Dem/Ind on the first question, are registered to vote, favor same-sex marriage, or do not say religion is "very important" & "absolutely certain" God exists).
  * **45.9% ± 7.2 pp (`39/87`)** trip at least one marker once political leaners (`PARTYLN`) are included.
  * **Among Pew's respondents, both are floors** (PIMOs who are apolitical, unregistered, still believe in God, and oppose same-sex marriage won't trip these questions)—though PIMI non-response on outside surveys pushes in the opposite direction (see §1).
* **Non-weekly / fading self-identified JWs (`n = 26`, fading PIMO / PIMQ / POMI):** **86.0%** identify as or lean Republican/Democrat (`77.3%` explicitly Rep/Dem/Ind) and **33.7%** favor same-sex marriage — consistent with people fading out who still keep the JW label (and often still show up occasionally) to avoid being kicked out.
* **Total U.S. adult JW self-ID:** Dropped from **0.8%** (~1.96M) in 2014 to **0.416%** (**1.07M**) in 2023–24—now below Watchtower's reported U.S. publisher count (`1.24M` in SY2024).
* **Aging & POMO crossover:** **35.0%** of current adult JWs were born in the 1940s–50s (age ~64+, up from 23% in 2014), **65.6%** of raised-in JWs leave, and **raised-in POMOs alone** (`1.09M`, not counting adult converts who left) now roughly match all current self-identified adult JWs (`1.07M`, within sampling error)—meaning total POMOs including adult converts clearly outnumber current adult JWs.

---

## Why the Public Use File Matters
Pew didn't publish a dedicated online breakdown page for JWs in 2023–24 because the unweighted sample dropped to `n = 113` (effective sample size `n_eff = 57.7`, so individual percentages carry standard errors of roughly `±5 to ±7 pp` — 1 SE, or roughly `×2` for a 95% margin of error). Pulling the cross-tabs straight from the Public Use File (`CURREL = 40001`, `FRMREL = 40001`) lets us separate **weekly attendees** from **non-weekly / fading self-identifiers** directly.

---

## 1. The Logic for the PIMO Floor
The four quadrants (`PIMI`, `PIMO`, `POMI`, `POMO`) come from two binary axes: Physically In/Out (`PI`/`PO`) and Mentally In/Out (`MI`/`MO`). A PIMI JW is strictly politically neutral (does not identify as Republican, Democrat, or Independent — which in U.S. polling is a swing-voter political identity, whereas politically neutral JWs select "Something else" or refuse — and does not register to vote), opposes legalizing same-sex marriage (both doctrinally and as a political position), and holds strong religious certainty. Therefore, a weekly-attending JW who breaks any of those lines is logically **PIMO**, not PIMI.

Pew asks political affiliation in two steps:
1. **`PARTY`:** *"In politics today, do you consider yourself a Republican, Democrat, Independent, or something else?"*
2. **`PARTYLN` (asked of those who didn't pick Rep/Dem):** *"As of today do you lean more to the Republican Party or the Democratic Party?"*

Splitting Pew's 113 self-identified JWs by weekly attendance (in-person or online):

| PIMO Indicator (Pew 2023–24 PUF) | Weekly Attendees (`n = 87`, `77.8%`) | Non-Weekly / Fading (`n = 26`, `22.2%`) | All Self-ID JWs (`n = 113`) |
| :--- | :---: | :---: | :---: |
| **Explicit Rep / Dem (`PARTY`)** | **8.0%** (`9/87`) | **64.7%** | 20.6% |
| **Explicit Rep / Dem / Ind (`PARTY`)** | **13.0% ± 4.9 pp** (`14/87`) | **77.3% ± 12.7 pp** | 27.3% ± 5.9 pp |
| **Rep / Dem + Leaners (`PARTY` + `PARTYLN`)** | **35.1% ± 6.9 pp** (`38.0%` of US rate) | **86.0% ± 10.5 pp** | 46.5% ± 6.6 pp |
| **Registered to Vote (`REG`)** | **11.8% ± 4.7 pp** (`19/87`) | **30.2% ± 13.9 pp** | 15.9% ± 4.8 pp |
| **Favor Same-Sex Marriage (`GAYMARR`)** | **10.6% ± 4.5 pp** (`15.9%` of US rate) | **33.7% ± 14.3 pp** | 15.7% ± 4.8 pp |
| **Not "Very Important" / "Abs. Certain" God** | **4.6% ± 3.0 pp** (`4/87`) | — | — |
| **Strict PIMO Floor** *(explicit party, vote reg, SSM, or weak belief)* | **26.2% ± 6.4 pp** (`30/87`) | — | — |
| **Full PIMO Floor** *(adding party leaners)* | **45.9% ± 7.2 pp** (`39/87`) | — | — |

**Biases in both directions:**
* **Why PIMO can skew higher (false negatives):** These markers catch PIMOs who are politically engaged, favor same-sex marriage, or express weak general theism. They *miss* PIMOs who remain apolitical, still believe in God/religion, don't support same-sex marriage, or give cautious answers on surveys—which pushes the true PIMO share above `26.2%–45.9%`.
* **Why Pew could slightly overstate PIMO (PIMI non-response):** Many strict PIMIs distrust outside surveys and simply refuse to answer them, which can under-represent the most insular PIMIs in Pew's sample (and also helps explain why Pew's `1.07M` self-ID sits below Watchtower's `1.24M` publishers). An interesting contrast is the 2024 Japan JW survey (`JWJ-QS`, `n > 7,000`), run by JWs for JWs and distributed through elders: even under maximal elder-backed participation and social-desirability pressure, a measurable PIMO slice (~3%–4% reporting regret) still showed up—showing the two extremes of survey selection bias.
* **Why separating weekly vs. non-weekly matters:** Non-weekly / fading self-identifiers are `86%` politically partisan (`77%` explicitly Rep/Dem/Ind) — mostly fading PIMOs/PIMQs keeping up appearances (still attending occasionally or keeping the label so they aren't kicked out) alongside a smaller share of politically neutral POMIs. Separating them lets us isolate the PIMO floor strictly among people attending every single week.
* **Cross-check with PRRI:** PRRI (2024) independently finds `16%` of JWs favor same-sex marriage (matching Pew's `15.7%`). PRRI's `1%` (~2.6M) total headcount diverges from Pew's `0.416%` (`1.07M`) because PRRI rounds to whole percents (anything `≥0.5%` prints as `1%`, which sits right at the upper edge of Pew's `0.32%–0.51%` 95% CI).

---

## 2. U.S. Adult PIMI / PIMO / POMI / POMO Breakdown (2024–2025)
Combining Pew 2023–24 (`~833k` weekly attendees out of `1.07M` self-ID adults) with Watchtower's `SY2024–2025` U.S. publisher count (`1.24M–1.25M`, or `~1.15M` adults assuming ~8% minors):

* **PIMO (weekly attendees):** **26%–46%+** of weekly attendees (**~220k–380k** on Pew's `833k` weekly base, or **~300k–530k** scaled to all `1.15M` adult publishers)
* **PIMI (weekly attendees):** **~54%–74%** of weekly attendees (**~450k–615k** on Pew's `833k` weekly base, or **~620k–850k** scaled to all `1.15M` adult publishers)
* **POMI / Fading PIMO (non-weekly self-IDs):** **~22%** of Pew's `1.07M` self-ID pool (**~235k** adults — overwhelmingly fading PIMOs/PIMQs at `86%` partisan, with the politically neutral remainder being POMI)
* **POMO:** **1,090,587+** adults (raised-in POMOs who no longer identify as JW; excludes adult converts who left)

---

## 3. Other High-Level Inferences From the Data

* **Self-ID dropped -45% since 2014:** Pew's U.S. adult JW share went from `0.7%` (2007) → `0.8%` (2014, ~1.96M) → **`0.416%` (2023–24, 1.07M)**. Self-identified adult JWs are now fewer than Watchtower's reported U.S. publishers, consistent with POMIs dropping the JW label while reporting-rule changes (Zoom in 2020, checkbox in Nov 2023) keep official publisher counts flat.
* **Raised-in POMOs alone now roughly match current self-identified adult JWs:** People raised as JWs who no longer identify as JW (`n = 109`) total **`1,090,587`** (`0.423%` of U.S. adults; `68.5%` now unaffiliated), roughly matching all current self-identified adult JWs (`1,071,097`, `0.416%`, within sampling error) — meaning total POMOs including adult converts who joined later and left clearly outnumber current adult JWs. That wasn't true for raised-in POMOs in 2014, when ~65% of the `1.96M` current JWs were from the 1970s–90s adult-convert wave. Now `53.5%` of current JWs are raised-in, and two-thirds of raised-in youth (`65.6%`) still leave (`34.4% ± 5.3 pp` retention, flat vs. `34%` in 2014).
* **Steep aging profile:** **35.0% ± 6.3 pp** of current adult JWs were born in the 1940s–50s (age ~64+), up from `23%` (age 65+) in 2014.
* **Marriage & attendance:** `66.1%` of married JWs have a JW spouse (`36.6%` of all adult JWs). Among self-identified JWs, `74.8%` attend in person weekly (`68.3%` more than once a week) and `42.5%` join online weekly—though nearly all weekly online attenders also attend in person (Zoom-only weekly is `3.0% ± 2.2 pp` in Pew's self-ID pool).

---

## 4. Simple Time-Evolution Logic
Tracking how the PIMI core changes year to year comes down to one stock-flow balance:

```text
PIMI(t+1) = PIMI(t) * (1 - mortality) * (1 - exit_rate) * (1 - belief_erosion) + Baptisms(t+1) * pimi_share_of_new
```

With `35%` of adult JWs already `64+`, annual mortality is climbing every year while two-thirds of raised-in youth leave (`34.4%` retention) and adult conversions have slowed—so PIMI outflow steadily outpaces new PIMI inflow.
