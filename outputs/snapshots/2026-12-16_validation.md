# U.S. JW Congregation Snapshot Validation — `2026-12-16`

- **Recorded (UTC):** `2026-12-16T18:28:00Z`
- **Scrape Complete:** `True` (`pending_tiles = 0`)
- **Diagnostic Flag:** `WATCH: closure rate <= 0.75%/yr (favors LB-1 / falsifies rapid stress)`

| Metric | Observed (`2026-12-16`) | Notes |
| :--- | :---: | :--- |
| U.S. Congregations (`C`) | `11,753` | EN `7,560` / ES `3,326` / Other `867` |
| U.S. Physical Halls (`H`) | `5,247` | `2.2399` congregations per hall |
| U.S. Language Groups | `340` | Excluded from `C` |
| Model `LB-1` Interpolated `C` | `11,510.1` | Gap: `+242.9` |
| Model `LB-2` Interpolated `C` | `11,490.5` | Gap: `+262.5` |

### Operational-Failure Risk Tranches (`T1`–`T7`)
| Tranche | Description | Congs (% U.S.) | Halls | Rust/Midwest | Net Δ vs. Prev |
| :---: | :--- | :---: | :---: | :---: | :---: |
| **`T1`** | English Rural Standalone (>=10mi, 1/hall) | `1,398` (`11.9%`) | `1,398` | `594` | *(baseline)* |
| **`T2`** | English Suburban Standalone (<10mi, 1/hall) | `385` (`3.3%`) | `385` | `148` | *(baseline)* |
| **`T3`** | English Rural Shared (>=10mi, 2+/hall) | `1,054` (`9.0%`) | `687` | `222` | *(baseline)* |
| **`T4`** | English Metro/Suburban Shared (<10mi, 2+/hall) | `4,723` (`40.2%`) | `2,533` | `757` | *(baseline)* |
| **`T5`** | Spanish Rural or Standalone | `606` (`5.2%`) | `551` | `77` | *(baseline)* |
| **`T6`** | Spanish Metro/Suburban Shared | `2,720` (`23.1%`) | `1,768` | `172` | *(baseline)* |
| **`T7`** | Other 57 Languages (Niche/Foreign) | `867` (`7.4%`) | `678` | `85` | *(baseline)* |

### Diff vs. Previous Snapshot (`2026-12-15`)
- Added: `0` | Closed: `0` | Net Δ: `+0` (`+0.00%/yr`) | Physical Halls Closed: `1`
