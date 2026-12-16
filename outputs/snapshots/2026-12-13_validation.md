# U.S. JW Congregation Snapshot Validation — `2026-12-13`

- **Recorded (UTC):** `2026-12-16T13:48:26Z`
- **Scrape Complete:** `True` (`pending_tiles = 0`)
- **Diagnostic Flag:** `BASELINE_RECORDED`

| Metric | Observed (`2026-12-13`) | Notes |
| :--- | :---: | :--- |
| U.S. Congregations (`C`) | `11,753` | EN `7,560` / ES `3,326` / Other `867` |
| U.S. Physical Halls (`H`) | `5,247` | `2.2399` congregations per hall |
| U.S. Language Groups | `334` | Excluded from `C` |
| Model `LB-1` Interpolated `C` | `11,443.4` | Gap: `+309.6` |
| Model `LB-2` Interpolated `C` | `11,418.7` | Gap: `+334.3` |

### Operational-Failure Risk Tranches (`T1`–`T7`)
| Tranche | Description | Congs (% U.S.) | Halls | Rust/Midwest | Net Δ vs. Prev |
| :---: | :--- | :---: | :---: | :---: | :---: |
| **`T1`** | English Rural Standalone (>=10mi, 1/hall) | `1,400` (`11.9%`) | `1,400` | `596` | *(baseline)* |
| **`T2`** | English Suburban Standalone (<10mi, 1/hall) | `385` (`3.3%`) | `385` | `148` | *(baseline)* |
| **`T3`** | English Rural Shared (>=10mi, 2+/hall) | `1,051` (`8.9%`) | `685` | `219` | *(baseline)* |
| **`T4`** | English Metro/Suburban Shared (<10mi, 2+/hall) | `4,724` (`40.2%`) | `2,533` | `758` | *(baseline)* |
| **`T5`** | Spanish Rural or Standalone | `606` (`5.2%`) | `551` | `77` | *(baseline)* |
| **`T6`** | Spanish Metro/Suburban Shared | `2,720` (`23.1%`) | `1,767` | `172` | *(baseline)* |
| **`T7`** | Other 57 Languages (Niche/Foreign) | `867` (`7.4%`) | `678` | `85` | *(baseline)* |
