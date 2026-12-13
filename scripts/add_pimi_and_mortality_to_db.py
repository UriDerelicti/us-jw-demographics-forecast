#!/usr/bin/env python3
"""
add_pimi_and_mortality_to_db.py (Standard-Library Only)

Populates four additive tables in `data/us_watchtower_panel_1950_2025.sqlite`
using the verified calculations and NVSR 75-05 cohort mortality model from PIMI.md:
  1. pimi_quadrant_estimates   - Survey-anchored & composite PIMI/PIMO/POMI/POMO estimates
  2. weighted_mortality_curve  - Annual age/sex-weighted congregation mortality & implied deaths (2007-2036)
  3. mortality_survey_snapshots - Static survey cross-sections (2007, 2014, 2020, 2023, US baseline)
  4. nvsr_2024_hazard_schedule - Single-year NVSR 75-05 hazard rates (ages 10-100) + 2014 age weights

Safe & idempotent: does not modify `watchtower_panel` or `watchtower_panel_wide`.
"""

import math
import sqlite3
from pathlib import Path

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"


def pchip_eval(xs, ys, x_eval):
    """Exact SciPy PchipInterpolator (Fritsch-Carlson weighted harmonic mean slopes)."""
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    mk = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    d = [0.0] * n
    for k in range(1, n - 1):
        if mk[k - 1] * mk[k] <= 0.0:
            d[k] = 0.0
        else:
            w1 = 2.0 * h[k] + h[k - 1]
            w2 = h[k] + 2.0 * h[k - 1]
            d[k] = (w1 + w2) / (w1 / mk[k - 1] + w2 / mk[k])

    def edge(h0, h1, m0, m1):
        val = ((2.0 * h0 + h1) * m0 - h0 * m1) / (h0 + h1)
        if math.copysign(1.0, val) != math.copysign(1.0, m0):
            val = 0.0
        elif (math.copysign(1.0, m0) != math.copysign(1.0, m1)) and (abs(val) > abs(3.0 * m0)):
            val = 3.0 * m0
        return val

    d[0] = edge(h[0], h[1], mk[0], mk[1])
    d[-1] = edge(h[-1], h[-2], mk[-1], mk[-2])

    out = []
    for x in x_eval:
        idx = 0
        for i in range(n - 1):
            if xs[i] <= x <= xs[i + 1]:
                idx = i
                break
        t = (x - xs[idx]) / h[idx]
        t2 = t * t
        t3 = t2 * t
        h00 = 2 * t3 - 3 * t2 + 1
        h10 = t3 - 2 * t2 + t
        h01 = -2 * t3 + 3 * t2
        h11 = t3 - t2
        out.append(h00 * ys[idx] + h10 * h[idx] * d[idx] + h01 * ys[idx + 1] + h11 * h[idx] * d[idx + 1])
    return out


def build_nvsr_and_mortality():
    """Exact published CDC/NCHS 2024 Period Life Tables (NVSR 75-05, Tables 2-3, ages 0-99 + open 100+ hazard)."""
    # Exact published single-year q_x (0..99) from CDC/NCHS NVSR 75-05 Tables 2 & 3;
    # open 100+ terminal bin uses smooth continuation (0.3662 M / 0.3238 F) for P0 open-bin dynamics.
    qx_m = [
        0.005886,0.000444,0.000289,0.000239,0.000177,0.000161,0.000149,0.000137,0.000122,0.000104,
        0.000092,0.000100,0.000146,0.000237,0.000358,0.000488,0.000612,0.000727,0.000831,0.000926,
        0.001028,0.001131,0.001217,0.001278,0.001322,0.001360,0.001407,0.001470,0.001556,0.001657,
        0.001759,0.001856,0.001949,0.002040,0.002133,0.002229,0.002334,0.002448,0.002574,0.002706,
        0.002855,0.003010,0.003152,0.003275,0.003395,0.003529,0.003703,0.003928,0.004209,0.004533,
        0.004894,0.005279,0.005680,0.006100,0.006559,0.007039,0.007582,0.008254,0.009068,0.009968,
        0.010888,0.011794,0.012706,0.013641,0.014627,0.015689,0.016983,0.018174,0.019493,0.020850,
        0.022217,0.023870,0.025771,0.027815,0.030162,0.032905,0.035853,0.038564,0.043719,0.048014,
        0.053909,0.059306,0.066965,0.073424,0.082267,0.090583,0.100272,0.112582,0.126066,0.140756,
        0.156662,0.173770,0.192044,0.211415,0.231786,0.253029,0.274988,0.297481,0.320310,0.343262,
        0.366200,
    ]
    qx_f = [
        0.005161,0.000356,0.000229,0.000170,0.000155,0.000134,0.000122,0.000113,0.000107,0.000104,
        0.000104,0.000111,0.000127,0.000153,0.000186,0.000223,0.000259,0.000293,0.000323,0.000352,
        0.000384,0.000418,0.000448,0.000471,0.000491,0.000510,0.000535,0.000574,0.000629,0.000696,
        0.000767,0.000834,0.000899,0.000960,0.001021,0.001087,0.001159,0.001238,0.001323,0.001413,
        0.001512,0.001617,0.001719,0.001818,0.001922,0.002041,0.002182,0.002341,0.002514,0.002702,
        0.002909,0.003139,0.003387,0.003658,0.003962,0.004287,0.004653,0.005094,0.005611,0.006175,
        0.006751,0.007328,0.007922,0.008548,0.009222,0.009963,0.010839,0.011666,0.012552,0.013498,
        0.014470,0.015649,0.017112,0.018741,0.020826,0.023080,0.025764,0.028037,0.032269,0.035463,
        0.040007,0.044761,0.050473,0.056333,0.062861,0.070216,0.079436,0.089684,0.101026,0.113521,
        0.127213,0.142133,0.158288,0.175666,0.194222,0.213884,0.234549,0.256081,0.278317,0.301068,
        0.323800,
    ]

    lx_m = [0.0] * 101
    lx_f = [0.0] * 101
    lx_m[10] = 99200.0
    lx_f[10] = 99400.0
    for a in range(10, 100):
        lx_m[a + 1] = lx_m[a] * (1.0 - qx_m[a])
        lx_f[a + 1] = lx_f[a] * (1.0 - qx_f[a])
    Lx_jw = [0.65 * lx_f[a] + 0.35 * lx_m[a] for a in range(101)]

    w_ad = [0.0] * 101
    for lo, hi, share in [(18, 29, 0.14), (30, 49, 0.34), (50, 64, 0.29), (65, 100, 0.23)]:
        s = sum(Lx_jw[lo:hi + 1])
        for a in range(lo, hi + 1):
            w_ad[a] = share * (Lx_jw[a] / s)

    bap_hist = {
        2015: 28358, 2016: 28588, 2017: 27674, 2018: 26618, 2019: 28611,
        2020: 24462, 2021: 19627, 2022: 16200, 2023: 23029, 2024: 23367, 2025: 23848,
    }

    def get_bap_base(y):
        return float(bap_hist[y]) if y in bap_hist else 23415.0 * math.exp(-0.0405 * (y - 2025))

    entry_w = [0.0] * 101
    for a in range(12, 70):
        if a <= 22:
            entry_w[a] = 2.6 * math.exp(-0.5 * ((a - 16.5) / 3.2) ** 2)
        else:
            entry_w[a] = 0.85 * math.exp(-0.5 * ((a - 34.0) / 13.0) ** 2)
    es = sum(entry_w)
    entry_w = [v / es for v in entry_w]

    exit_shape = [0.0] * 101
    for a in range(14, 95):
        exit_shape[a] = 0.25 + 2.8 * math.exp(-0.5 * ((a - 23.0) / 8.5) ** 2)

    def run_cohort(exit_rate):
        pop_m = [0.0] * 101
        pop_f = [0.0] * 101
        tot_ad = 0.92 * 1_186_598.0
        tot_mn = 0.08 * 1_186_598.0
        for a in range(18, 101):
            pop_f[a] = 0.65 * tot_ad * w_ad[a]
            pop_m[a] = 0.35 * tot_ad * w_ad[a]
        for a in range(10, 18):
            pop_f[a] = 0.50 * tot_mn / 8.0
            pop_m[a] = 0.50 * tot_mn / 8.0

        out = {}
        for y in range(2014, 2037):
            P_all = sum(pop_m) + sum(pop_f)
            P_ad = sum(pop_m[18:]) + sum(pop_f[18:])
            Dm = [pop_m[a] * qx_m[a] for a in range(101)]
            Df = [pop_f[a] * qx_f[a] for a in range(101)]
            D_all = sum(Dm) + sum(Df)
            D_ad = sum(Dm[18:]) + sum(Df[18:])
            ad_tot = [pop_m[a] + pop_f[a] for a in range(18, 101)]
            cum = 0.0
            med_age = 50.0
            for idx, val in enumerate(ad_tot):
                prev = cum
                cum += val / P_ad
                if cum >= 0.5:
                    # Age-bracket lower edge is 18+idx; align to PIMI.md median definition
                    med_age = 17.0 + idx + (0.5 - prev) / (val / P_ad)
                    break
            sh65 = sum(ad_tot[65 - 18:]) / P_ad * 100.0
            sh75 = sum(ad_tot[75 - 18:]) / P_ad * 100.0
            out[y] = {
                "p_demo": P_all,
                "deaths_demo": D_all,
                "q_all_pub_pct": D_all / P_all * 100.0,
                "q_adult_pct": D_ad / P_ad * 100.0,
                "adult_median_age": med_age,
                "share_65plus_pct": sh65,
                "share_75plus_pct": sh75,
            }
            sm = [pop_m[a] - Dm[a] for a in range(101)]
            sf = [pop_f[a] - Df[a] for a in range(101)]
            if exit_rate > 0.0:
                tot_s = sum(sm) + sum(sf)
                denom = sum((sm[a] + sf[a]) * exit_shape[a] for a in range(101))
                sc = (exit_rate * tot_s) / denom
                for a in range(101):
                    ex_r = min(0.15, sc * exit_shape[a])
                    sm[a] *= (1.0 - ex_r)
                    sf[a] *= (1.0 - ex_r)
            nm = [0.0] * 101
            nf = [0.0] * 101
            for a in range(10, 99):
                nm[a + 1] = sm[a]
                nf[a + 1] = sf[a]
            nm[100] = sm[99] + sm[100]
            nf[100] = sf[99] + sf[100]
            Bn = get_bap_base(y + 1)
            for a in range(101):
                nf[a] += 0.60 * Bn * entry_w[a]
                nm[a] += 0.40 * Bn * entry_w[a]
            child_in = 0.018 * sum(pop_f[25:45])
            nf[10] += 0.50 * child_in
            nm[10] += 0.50 * child_in
            pop_m, pop_f = nm, nf
        return out

    hazard_rows = []
    for a in range(0, 101):
        q_jw = 0.65 * qx_f[a] + 0.35 * qx_m[a]
        q_5050 = 0.50 * qx_f[a] + 0.50 * qx_m[a]
        hazard_rows.append((
            a,
            round(qx_m[a] * 1000.0, 6),
            round(qx_f[a] * 1000.0, 6),
            round(q_jw * 1000.0, 6),
            round(q_5050 * 1000.0, 6),
            round(w_ad[a], 8) if a >= 18 else 0.0,
        ))

    return hazard_rows, run_cohort(0.012), run_cohort(0.0), run_cohort(0.020)


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Read actual avg_publishers from existing watchtower_panel_wide
    actual_pubs = {}
    for yr, avg_p in cur.execute("SELECT year, avg_publishers FROM watchtower_panel_wide"):
        if avg_p is not None:
            actual_pubs[int(yr)] = float(avg_p)

    # 1. Create and populate pimi_quadrant_estimates
    cur.execute("DROP TABLE IF EXISTS pimi_quadrant_estimates")
    cur.execute("""
        CREATE TABLE pimi_quadrant_estimates (
            year INTEGER NOT NULL,
            wave_id TEXT NOT NULL,
            record_type TEXT NOT NULL,
            survey_source TEXT NOT NULL,
            doctrinal_indicator TEXT,
            p_jw_pct REAL,
            p_us_pct REAL,
            self_id_adults REAL,
            avg_publishers REAL,
            s_to_p_ratio REAL,
            pimi_pct_p_obs REAL,
            pimi_pct_p_2to1 REAL,
            pimi_count REAL,
            pimo_pct_s REAL,
            pimo_pct_p_obs REAL,
            pimo_pct_p_2to1 REAL,
            pimo_count REAL,
            pomi_pct_s REAL,
            pomi_count REAL,
            pomo_raised_in_left_pct REAL,
            pomo_cum_baptized_leavers REAL,
            notes TEXT,
            PRIMARY KEY (year, wave_id)
        )
    """)

    def mk_quad(year, wave_id, rtype, src, ind, p_jw, p_us, S, P,
                pimo_p_obs=None, pimo_p_2to1=None, pimo_s=None,
                pomo_left_pct=None, pomo_cum=None, notes=""):
        sp = round(S / P, 4) if (S and P) else None
        pomi_n = round(S - P, 1) if (S and P) else None
        pomi_s = round((S - P) / S * 100.0, 2) if (S and P) else None
        if pimo_s is None and (p_jw is not None and p_us):
            pimo_s = round(p_jw / p_us * 100.0, 2)
        if pimo_p_obs is None and (pimo_s is not None and sp is not None):
            pimo_p_obs = round(pimo_s * sp, 2)
        if pimo_p_2to1 is None and pimo_s is not None:
            pimo_p_2to1 = round(pimo_s * 2.0, 2)
        pimi_p_obs = round(100.0 - pimo_p_obs, 2) if pimo_p_obs is not None else None
        pimi_p_2to1 = round(100.0 - pimo_p_2to1, 2) if pimo_p_2to1 is not None else None
        pimo_n = round((pimo_p_obs / 100.0) * P, 1) if (pimo_p_obs is not None and P) else None
        pimi_n = round((pimi_p_obs / 100.0) * P, 1) if (pimi_p_obs is not None and P) else None
        return (
            year, wave_id, rtype, src, ind, p_jw, p_us, S, P, sp,
            pimi_p_obs, pimi_p_2to1, pimi_n,
            pimo_s, pimo_p_obs, pimo_p_2to1, pimo_n,
            pomi_s, pomi_n, pomo_left_pct, pomo_cum, notes,
        )

    quad_rows = [
        # Earlier ARIS Self-ID / POMI anchors (PIMI.md L122)
        mk_quad(1990, "aris_1990", "self_id_only", "ARIS 1990", None, None, None,
                1_381_000, actual_pubs.get(1990, 816_417),
                notes="0.8% of 175.4M US adults; Self-ID vs Active Publishers (POMI only, no PIMO split)"),
        mk_quad(2001, "aris_2001", "self_id_only", "ARIS 2001", None, None, None,
                1_331_000, actual_pubs.get(2001, 945_689),
                notes="0.6% of 208.0M US adults; Self-ID vs Active Publishers (POMI only, no PIMO split)"),
        mk_quad(2008, "aris_2008", "self_id_only", "ARIS 2008", None, None, None,
                1_914_000, actual_pubs.get(2008, 1_059_253),
                notes="0.8% of 228.2M US adults; Self-ID vs Active Publishers (POMI only, no PIMO split)"),

        # 2007 Pew RLS (PIMI.md L82, L108, L123, L131, L270, L351)
        mk_quad(2007, "pew_2007_composite", "composite_wave", "Pew 2007 RLS (N=35,556)",
                "Avg of Voter Reg (27.4%) & Exclusivity (32.7%)", None, None,
                1_596_000, 1_050_431,
                pimo_p_obs=30.05, pimo_s=19.77,
                pomo_left_pct=63.0, pomo_cum=580_000,
                notes="PIMI.md L270 & L351 pre-break baseline; 2007 exclusivity band 30.4%-35.0% PIMO/P"),

        # 2014 Pew RLS & PRRI AVA (PIMI.md L83-84, L108, L271, L352)
        mk_quad(2014, "pew_2014_pid", "observed_wave", "Pew 2014 RLS (N=35,071)",
                "Party ID (Dem/Rep + leaners)", 25.0, 87.0,
                1_960_000, 1_186_598,
                pomo_left_pct=66.0, pomo_cum=660_000,
                notes="0.8% US adults (~1.96M); observed S/P=1.65x"),
        mk_quad(2014, "prri_2014_ssm", "observed_wave", "PRRI 2014 AVA",
                "Same-Sex Marriage Support", 12.0, 54.0,
                2_450_000, 1_186_598,
                pomo_left_pct=66.0, pomo_cum=660_000,
                notes="1% US adults (~2.45M); observed S/P=2.06x"),
        mk_quad(2014, "2014_composite", "composite_wave", "Pew 2014 RLS + PRRI 2014 AVA (avg)",
                "Composite avg of 2014 Pew PID (47.5%) & PRRI SSM (45.9%)", None, None,
                2_205_000, 1_186_598,
                pimo_p_obs=46.67, pimo_s=25.11,
                pomo_left_pct=66.0, pomo_cum=660_000,
                notes="PIMI.md L352 & L407 midpoint anchor (PIMI=632,813)"),

        # 2023 PRRI Census (PIMI.md L85-86, L108, L272, L353)
        mk_quad(2023, "prri_2023_pid_30", "observed_wave", "PRRI 2023 Census of American Religion",
                "Party ID (Dem+Rep+Ind=30%)", 30.0, 94.0,
                2_620_000, 1_220_070,
                pomo_cum=775_000,
                notes="Pre-checkbox wave; 1% US adults (~2.62M); POMO 750k-800k living baptized leavers"),
        mk_quad(2023, "prri_2023_pid_31", "observed_wave", "PRRI 2023 Census of American Religion",
                "Party ID Complement (100%-69%=31%)", 31.0, 94.0,
                2_620_000, 1_220_070,
                pomo_cum=775_000,
                notes="Pre-checkbox wave; complement of 69% Other/DK"),
        mk_quad(2023, "2023_composite", "composite_wave", "PRRI 2023 Census (midpoint 30.5%/94%)",
                "Party ID midpoint (30%-31% vs 94%)", 30.5, 94.0,
                2_620_000, 1_220_070,
                pimo_p_obs=69.68, pimo_p_2to1=64.89,
                pomo_cum=775_000,
                notes="PIMI.md L353 & L407 pre-break anchor (PIMI=369,925)"),

        # 2024 & 2025 Pew RLS-III & PRRI AVA (post-checkbox waves, PIMI.md L87-88, L274-275, L354-355)
        mk_quad(2024, "pew_2024_rls3_pid", "observed_wave", "Pew 2023-24 RLS-III PUF (N=36,908, n=113)",
                "Party ID (Dem/Rep + leaners, weighted)", 46.46, 92.44,
                1_071_097, actual_pubs.get(2024, 1_236_274),
                pomo_left_pct=65.57, pomo_cum=1_090_587,
                notes="0.416% US adults (1,071,097; n=113, SE=6.56 pp); raised-in retention=34.43% (n=158); raised-in ex-JWs=1,090,587; S/P=0.87x"),
        mk_quad(2024, "pew_2024_rls3_ssm", "observed_wave", "Pew 2023-24 RLS-III PUF (N=36,908, n=113)",
                "Same-Sex Marriage Favor (weighted)", 15.73, 66.59,
                1_071_097, actual_pubs.get(2024, 1_236_274),
                pomo_left_pct=65.57, pomo_cum=1_090_587,
                notes="Matches PRRI 2024 AVA (16% vs 67%); weekly in-person=74.8%, weekly online=42.5%, age 64+=35.0%, born 2000s=0.22%"),
        mk_quad(2024, "prri_2024_ssm", "observed_wave", "PRRI 2024 AVA",
                "Same-Sex Marriage Support", 16.0, 67.0,
                2_640_000, 1_236_274,
                pimo_p_obs=51.00, pimo_p_2to1=47.76,
                notes="First post-checkbox wave (SY2024); 1% US adults (~2.64M)"),
        mk_quad(2025, "prri_2025_ssm", "observed_wave", "PRRI 2025 AVA",
                "Same-Sex Marriage Support", 19.0, 65.0,
                2_660_000, 1_249_518,
                pimo_p_obs=62.23, pimo_p_2to1=58.46,
                pomo_cum=775_000,
                notes="Second post-checkbox wave (SY2025); PIMI=471,980, PIMO=777,538, POMI=1,410,482"),

        # Linear trend extrapolations from PIMI.md L136-137 (2:1 standardized basis)
        mk_quad(2031, "extrap_2031_ssm", "extrapolation", "PIMI.md Linear Extrapolation (SSM 2:1)",
                "Same-Sex Marriage +1.27 pp/yr", None, None, None, None,
                pimo_p_2to1=66.1, notes="PIMI.md L96 & L136 linear extrapolation (2:1 basis)"),
        mk_quad(2031, "extrap_2031_pid", "extrapolation", "PIMI.md Linear Extrapolation (PID 2:1)",
                "Party ID +0.71 pp/yr", None, None, None, None,
                pimo_p_2to1=69.5, notes="PIMI.md L97 & L136 linear extrapolation (2:1 basis)"),
        mk_quad(2036, "extrap_2036_ssm", "extrapolation", "PIMI.md Linear Extrapolation (SSM 2:1)",
                "Same-Sex Marriage +1.27 pp/yr", None, None, None, None,
                pimo_p_2to1=72.5, notes="PIMI.md L96 & L137 linear extrapolation (2:1 basis)"),
        mk_quad(2036, "extrap_2036_pid", "extrapolation", "PIMI.md Linear Extrapolation (PID 2:1)",
                "Party ID +0.71 pp/yr", None, None, None, None,
                pimo_p_2to1=73.0, notes="PIMI.md L97 & L137 linear extrapolation (2:1 basis)"),
    ]

    cur.executemany(
        "INSERT INTO pimi_quadrant_estimates VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        quad_rows,
    )

    # 2. Build NVSR 75-05 hazard schedule and weighted mortality curve
    hazard_rows, r12, r00, r20 = build_nvsr_and_mortality()

    cur.execute("DROP TABLE IF EXISTS nvsr_2024_hazard_schedule")
    cur.execute("""
        CREATE TABLE nvsr_2024_hazard_schedule (
            age INTEGER PRIMARY KEY,
            qx_male_per_1000 REAL NOT NULL,
            qx_female_per_1000 REAL NOT NULL,
            qx_jw_65f35m_per_1000 REAL NOT NULL,
            qx_us_5050_per_1000 REAL NOT NULL,
            w_adult_2014_pew REAL NOT NULL
        )
    """)
    cur.executemany(
        "INSERT INTO nvsr_2024_hazard_schedule VALUES (?,?,?,?,?,?)",
        hazard_rows,
    )

    # 3. Create and populate weighted_mortality_curve (2007-2036)
    cur.execute("DROP TABLE IF EXISTS weighted_mortality_curve")
    cur.execute("""
        CREATE TABLE weighted_mortality_curve (
            year INTEGER PRIMARY KEY,
            source_type TEXT NOT NULL,
            adult_median_age REAL,
            share_65plus_pct REAL,
            share_75plus_pct REAL,
            q_adult_pct REAL NOT NULL,
            q_all_pub_pct REAL NOT NULL,
            q_all_pub_0pct_exits REAL,
            q_all_pub_2pct_exits REAL,
            p_demo REAL,
            deaths_demo REAL,
            actual_avg_publishers REAL,
            deaths_on_actual_pubs REAL,
            notes TEXT
        )
    """)

    mort_rows = []
    # 2007 static Pew RLS baseline (PIMI.md L788)
    p07_act = actual_pubs.get(2007)
    mort_rows.append((
        2007, "static_survey_2007", 43.5, 14.1, 7.7, 0.96, 0.89, None, None,
        None, None, p07_act, round(p07_act * 0.0089, 1) if p07_act else None,
        "2007 Pew RLS (RLS-I) weighted on NVSR 75-05 (65% F / 35% M, 8% minors 10-17)",
    ))

    # 2008-2013 linear bridge between 2007 Pew RLS (0.89%) and 2014 Pew RLS (1.30%)
    q14_ad = r12[2014]["q_adult_pct"]
    q14_all = r12[2014]["q_all_pub_pct"]
    m14 = r12[2014]["adult_median_age"]
    s65_14 = r12[2014]["share_65plus_pct"]
    s75_14 = r12[2014]["share_75plus_pct"]
    for y in range(2008, 2014):
        f = (y - 2007) / 7.0
        q_ad = round(0.96 + f * (q14_ad - 0.96), 4)
        q_all = round(0.89 + f * (q14_all - 0.89), 4)
        med = round(43.5 + f * (m14 - 43.5), 2)
        s65 = round(14.1 + f * (s65_14 - 14.1), 2)
        s75 = round(7.7 + f * (s75_14 - 7.7), 2)
        p_act = actual_pubs.get(y)
        mort_rows.append((
            y, "interpolated_2007_2014", med, s65, s75, q_ad, q_all, None, None,
            None, None, p_act, round(p_act * q_all / 100.0, 1) if p_act else None,
            "Linear interpolation between 2007 Pew RLS and 2014 Pew RLS baselines",
        ))

    # 2014-2036 exact NVSR 75-05 cohort-aged trajectory (PIMI.md L796-810 & L1341-1411)
    for y in range(2014, 2037):
        rec = r12[y]
        p_act = actual_pubs.get(y)
        d_act = round(p_act * rec["q_all_pub_pct"] / 100.0, 1) if p_act else None
        note = "NVSR 75-05 cohort model (65% F / 35% M, 1.2%/yr youth-skewed living exits)"
        if y > 2025:
            note += "; projected baptisms -4.05%/yr"
        mort_rows.append((
            y, "cohort_model_nvsr7505",
            round(rec["adult_median_age"], 2),
            round(rec["share_65plus_pct"], 2),
            round(rec["share_75plus_pct"], 2),
            round(rec["q_adult_pct"], 4),
            round(rec["q_all_pub_pct"], 4),
            round(r00[y]["q_all_pub_pct"], 4),
            round(r20[y]["q_all_pub_pct"], 4),
            round(rec["p_demo"], 1),
            round(rec["deaths_demo"], 1),
            p_act,
            d_act,
            note,
        ))

    cur.executemany(
        "INSERT INTO weighted_mortality_curve VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        mort_rows,
    )

    # 4. Static survey cross-section snapshots (PIMI.md L786-792)
    cur.execute("DROP TABLE IF EXISTS mortality_survey_snapshots")
    cur.execute("""
        CREATE TABLE mortality_survey_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            year INTEGER,
            source_label TEXT NOT NULL,
            adult_median_age REAL,
            share_65plus_pct REAL,
            share_75plus_pct REAL,
            q_adult_65f35m_pct REAL NOT NULL,
            q_adult_5050_pct REAL NOT NULL,
            q_all_pub_pct REAL NOT NULL,
            notes TEXT
        )
    """)
    snap_rows = [
        ("pew_2007_rls", 2007, "2007 Pew RLS (RLS-I)", 43.5, 14.1, 7.7, 0.96, 1.01, 0.89,
         "21% 18-29, 39% 30-49, 25% 50-64, 14% 65+"),
        ("pew_2014_rls", 2014, "2014 Pew RLS (RLS-II)", 50.0, 23.0, 12.4, 1.41, 1.48, 1.30,
         "14% 18-29, 34% 30-49, 52% 50+ (modeled 29%/23%); range 1.37-1.46% adult"),
        ("prri_2020_census", 2020, "2020 PRRI Census (Self-ID Pool S)", 49.0, 27.6, 14.8, 1.58, 1.65, 1.45,
         "Broader self-identified adult pool S"),
        ("prri_2023_census", 2023, "2023 PRRI Census (Self-ID Pool S)", 45.0, 22.4, 11.4, 1.26, 1.32, 1.16,
         "38% Hispanic, 32% White, 23% Black; broader self-ID pool S"),
        ("us_general_2024", 2024, "U.S. Adult General Baseline", 48.0, 26.3, 13.9, 1.49, 1.56, 1.38,
         "U.S. general adult population weighted on NVSR 75-05"),
    ]
    cur.executemany(
        "INSERT INTO mortality_survey_snapshots VALUES (?,?,?,?,?,?,?,?,?,?)",
        snap_rows,
    )

    conn.commit()
    conn.close()

    print(f"Successfully updated {DB_PATH}:")
    print(f"  - pimi_quadrant_estimates   : {len(quad_rows)} rows")
    print(f"  - weighted_mortality_curve  : {len(mort_rows)} rows (2007-2036)")
    print(f"  - mortality_survey_snapshots: {len(snap_rows)} rows")
    print(f"  - nvsr_2024_hazard_schedule : {len(hazard_rows)} rows (ages 10-100)")


if __name__ == "__main__":
    main()
