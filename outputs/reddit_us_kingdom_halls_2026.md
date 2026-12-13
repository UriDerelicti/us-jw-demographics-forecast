# Complete Map & Breakdown of Every U.S. Kingdom Hall and Congregation (Dec 2026 Snapshot)

I pulled a complete, deduplicated snapshot of every publicly listed Jehovah's Witness Kingdom Hall and congregation in the United States (all 50 states + DC) from `hub.jw.org`'s public meeting-search API using an adaptive geographic quadtree sweep (`0` tile errors).

Since Watchtower only publishes a single national congregation total once a year (and never publishes physical Kingdom Hall counts, congregations-per-hall, language shares, or state-by-state breakdowns), I'm sharing the full breakdown here for anyone tracking closures, real estate consolidation, language shifts, or rural isolation.

---

## TL;DR — Headline Numbers (50 States + DC)

* **Total U.S. Congregations:** **`11,753`** (plus **`340`** language groups; `0` private-home congregations listed)
* **Total Physical Kingdom Halls:** **`5,248`**
* **Average Congregations per Hall:** **`2.24`** (ranging from `1.12` in Vermont to `3.39` in Nevada)
* **vs. `SY2025` Official Report (`11,803`):** **`-50` net congregations (`-0.42%`)** since the 2025 Service Year report.
* **Language Split:** **`64.3%` English** (`7,560`), **`28.3%` Spanish** (`3,326`), **`7.4%` other** (`867` across `57` other languages). **Texas actually has more Spanish congregations (`49.0%`) than English (`47.3%`).**
* **Remaining Consolidation Slack:** **`1,845` physical halls (`35.2%` of all U.S. halls)** host only **1 congregation** — representing `15.7%` of all U.S. congregations.
* **Geographic Isolation:** The median U.S. Kingdom Hall is **`7.1` miles** (straight-line) from the next nearest hall; **`15.9%`** (`833` halls) are **`20+` miles** from the nearest other hall, and **`68` halls** are **`50+` miles** away.

---

## 1. Physical Hall Utilization (Congregations per Kingdom Hall)

One of the biggest questions in tracking real estate sales is how much "consolidation slack" is left in the U.S. portfolio. Just over a third of all U.S. Kingdom Halls are single-congregation buildings, while nearly a quarter host 3 congregations:

| Congregations per Hall | Physical Halls | % of Halls | Congregations | % of Congregations |
| :---: | :---: | :---: | :---: | :---: |
| **1** | `1,845` | `35.2%` | `1,845` | `15.7%` |
| **2** | `1,395` | `26.6%` | `2,790` | `23.7%` |
| **3** | `1,288` | `24.5%` | `3,864` | `32.9%` |
| **4** | `543` | `10.3%` | `2,172` | `18.5%` |
| **5** | `69` | `1.3%` | `345` | `2.9%` |
| **6** | `59` | `1.1%` | `354` | `3.0%` |
| **7** | `25` | `0.5%` | `175` | `1.5%` |
| **8+** *(max 12)* | `24` | `0.5%` | `208` | `1.8%` |
| **Total** | **`5,248`** | **`100.0%`** | **`11,753`** | **`100.0%`** |

### Busiest Multi-Auditorium Complexes in the U.S.
1. **Hialeah, FL** (7790 W 4th Ave) — **12 congregations** (`11` Spanish, `1` English)
2. **Miami, FL** (11699 W Flagler St) — **11 congregations** (`8` Spanish, `2` English, `1` Portuguese)
3. **Mililani, HI** (239 Palii St) — **10 congregations** (`5` English, `2` Hawaiʻi Pidgin, `1` Chuukese, `2` other)
4. **Las Vegas, NV** (6775 W Patrick Ln) — **10 congregations** (`4` English, `2` Spanish, `4` other)
5. **Tamarac, FL** (5811 NW 88th Ave) — **10 congregations** (`4` Spanish, `4` English, `2` other)

---

## 2. Language Breakdown (`59` Unique Languages)

Nearly **3 out of every 10** U.S. congregations are Spanish-speaking (`28.3%`), and in **Texas (`49.0%` vs `47.3%`)** Spanish congregations outnumber English congregations. California (`42.3%` Spanish), Utah (`42.4%`), Florida (`39.5%`), New Mexico (`38.7%`), Arizona (`36.1%`), and Nevada (`35.2%`) all exceed one-third Spanish.

| Rank | Language | Congregations | % of U.S. |
| :---: | :--- | :---: | :---: |
| 1 | **English** | `7,560` | `64.32%` |
| 2 | **Spanish** | `3,326` | `28.30%` |
| 3 | **Haitian Creole** | `131` | `1.11%` |
| 4 | **Tagalog** | `106` | `0.90%` |
| 5 | **American Sign Language (ASL)** | `104` | `0.88%` |
| 6 | **Portuguese (Brazil)** | `64` | `0.54%` |
| 7 | **Russian** | `60` | `0.51%` |
| 8 | **Chinese (Mandarin)** | `44` | `0.37%` |
| 9 | **Korean** | `43` | `0.37%` |
| 10 | **French** | `34` | `0.29%` |
| 11 | **Swahili** | `30` | `0.26%` |
| 12 | **Twi** | `30` | `0.26%` |
| 13 | **Hawaiʻi Pidgin** | `27` | `0.23%` |
| 14 | **Jamaican Creole** | `22` | `0.19%` |
| 15 | **Iloko** | `18` | `0.15%` |
| — | *44 other languages* | `154` | `1.31%` |

**Top Language Groups (`340` total nationwide):** ASL (`38`), Russian (`20`), Korean (`19`), Chinese Mandarin (`19`), Swahili (`14`), Spanish (`14`), Vietnamese (`13`), Haitian Creole (`13`), French (`11`), West African Pidgin (`10`).

---

## 3. Geographic Isolation (Nearest-Neighbor Hall Distance)

Using the exact GPS coordinates of all `5,248` U.S. halls, I computed the straight-line (Haversine) distance from each Kingdom Hall to the closest *other* U.S. Kingdom Hall (note: actual driving distance is typically `20–35%` longer):

* **Median:** `7.1` miles | **Mean:** `10.9` miles | **75th percentile:** `15.9` miles | **90th percentile:** `23.8` miles
* **`>= 10` miles from nearest hall:** `2,122` halls (`40.4%`)
* **`>= 15` miles:** `1,423` halls (`27.1%`)
* **`>= 20` miles:** `833` halls (`15.9%`)
* **`>= 30` miles:** `276` halls (`5.3%`)
* **`>= 50` miles:** `68` halls (`1.3%`)

**Most Isolated Halls (Lower 48):**
* **Ely, NV** — `111.0` mi to nearest hall (`1` cong)
* **Winnemucca, NV** — `102.5` mi (`1` cong)
* **Havre, MT** — `98.8` mi (`1` cong)
* **Wendover, UT** — `90.3` mi (`1` cong)
* **Elko, NV** — `90.3` mi (`2` congs)

**Most Isolated Halls (Alaska):** Bethel, AK (`361.8` mi), Kodiak, AK (`131.0` mi), Valdez, AK (`106.7` mi), Sitka, AK (`94.9` mi).

---

## 4. Meeting Schedule Patterns

* **Weekend Meetings:** **`82.0%` Sunday** (`9,633`) vs. **`18.0%` Saturday** (`2,117`) — Saturday slots are concentrated in 3+ congregation halls where Sunday time slots are full.
* **Midweek Meetings:** **Wednesday** `33.2%` (`3,904`), **Tuesday** `32.2%` (`3,783`), **Thursday** `28.9%` (`3,397`), **Monday** `3.8%` (`445`), **Friday** `1.9%` (`221`).

---

## 5. Full State-by-State Breakdown (All 50 States + DC)

| State | Congregations | Physical Halls | Congs / Hall | English % | Spanish % |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **CA** | `1,812` | `628` | `2.89` | `49.2%` | `42.3%` |
| **TX** | `1,173` | `422` | `2.78` | `47.3%` | `49.0%` |
| **FL** | `1,106` | `337` | `3.28` | `50.5%` | `39.5%` |
| **NY** | `653` | `281` | `2.32` | `62.5%` | `24.0%` |
| **GA** | `443` | `192` | `2.31` | `74.3%` | `19.6%` |
| **NC** | `421` | `179` | `2.35` | `67.7%` | `26.6%` |
| **IL** | `368` | `152` | `2.42` | `62.2%` | `31.0%` |
| **PA** | `319` | `173` | `1.84` | `82.1%` | `11.9%` |
| **WA** | `316` | `144` | `2.19` | `66.1%` | `22.5%` |
| **OH** | `299` | `157` | `1.90` | `87.3%` | `6.4%` |
| **NJ** | `295` | `108` | `2.73` | `56.9%` | `29.5%` |
| **AZ** | `294` | `111` | `2.65` | `60.5%` | `36.1%` |
| **MI** | `285` | `165` | `1.73` | `90.9%` | `7.0%` |
| **VA** | `233` | `116` | `2.01` | `75.1%` | `17.6%` |
| **OR** | `213` | `109` | `1.95` | `73.2%` | `23.0%` |
| **TN** | `203` | `108` | `1.88` | `75.9%` | `21.7%` |
| **MD** | `196` | `70` | `2.80` | `73.5%` | `16.3%` |
| **CO** | `190` | `90` | `2.11` | `68.4%` | `27.9%` |
| **SC** | `187` | `93` | `2.01` | `79.7%` | `17.1%` |
| **MA** | `186` | `82` | `2.27` | `59.1%` | `17.7%` |
| **MO** | `168` | `119` | `1.41` | `88.1%` | `10.7%` |
| **IN** | `164` | `99` | `1.66` | `76.8%` | `18.3%` |
| **AL** | `151` | `97` | `1.56` | `85.4%` | `13.9%` |
| **WI** | `147` | `94` | `1.56` | `84.4%` | `13.6%` |
| **MN** | `135` | `89` | `1.52` | `78.5%` | `15.6%` |
| **LA** | `130` | `84` | `1.55` | `86.9%` | `10.8%` |
| **OK** | `129` | `86` | `1.50` | `76.7%` | `20.9%` |
| **CT** | `128` | `53` | `2.42` | `65.6%` | `21.9%` |
| **AR** | `124` | `79` | `1.57` | `77.4%` | `21.8%` |
| **KY** | `117` | `80` | `1.46` | `78.6%` | `17.1%` |
| **HI** | `111` | `34` | `3.26` | `43.2%` | `3.6%` |
| **NM** | `106` | `58` | `1.83` | `59.4%` | `38.7%` |
| **NV** | `105` | `31` | `3.39` | `55.2%` | `35.2%` |
| **MS** | `96` | `71` | `1.35` | `86.5%` | `12.5%` |
| **KS** | `87` | `53` | `1.64` | `69.0%` | `28.7%` |
| **IA** | `79` | `55` | `1.44` | `77.2%` | `20.3%` |
| **ID** | `68` | `39` | `1.74` | `75.0%` | `23.5%` |
| **UT** | `66` | `32` | `2.06` | `53.0%` | `42.4%` |
| **NE** | `61` | `35` | `1.74` | `70.5%` | `24.6%` |
| **ME** | `52` | `41` | `1.27` | `88.5%` | `1.9%` |
| **MT** | `50` | `37` | `1.35` | `96.0%` | `4.0%` |
| **WV** | `47` | `41` | `1.15` | `97.9%` | `2.1%` |
| **DE** | `38` | `15` | `2.53` | `71.1%` | `18.4%` |
| **NH** | `35` | `24` | `1.46` | `91.4%` | `5.7%` |
| **AK** | `30` | `20` | `1.50` | `80.0%` | `10.0%` |
| **RI** | `29` | `15` | `1.93` | `55.2%` | `27.6%` |
| **WY** | `26` | `20` | `1.30` | `84.6%` | `15.4%` |
| **SD** | `25` | `19` | `1.32` | `88.0%` | `8.0%` |
| **DC** | `22` | `8` | `2.75` | `63.6%` | `9.1%` |
| **VT** | `18` | `16` | `1.12` | `94.4%` | `5.6%` |
| **ND** | `17` | `14` | `1.21` | `94.1%` | `0.0%` |

*(Note: Watchtower reports Puerto Rico and U.S. territories separately from the U.S. branch total, so this table covers the 50 U.S. states + DC.)*

---

## Methodology & Data Notes

* **Source:** Public meeting finder at `https://hub.jw.org/meetings/api/meeting-search` (note: JW.org migrated this from the old `apps.jw.org` endpoint, which now returns `404`). Language names were resolved from `https://hub.jw.org/meetings/api/languages`.
* **Collection:** Because the API caps responses at `25` physical hall locations per bounding-box query, I ran a single-threaded, rate-limit-compliant adaptive quadtree across CONUS, Alaska, and Hawaii that recursively subdivided any tile returning `>= 24` halls down to a `0.02°` (~2 km) floor, deduplicating by UUID (`hall_id` and `cong_id`). Final run completed with **`0` tile errors**.
* **Snapshot & Longitudinal Tracking:** All `5,248` U.S. halls and `11,753` congregations (with coordinates, addresses, meeting days/times, and languages) are archived in SQLite as a `Dec 2026` baseline. Re-running the same sweep in 6–12 months will show *exact* hall-by-hall closures, mergers, and language-congregation dissolutions rather than waiting for aggregate annual reports.
