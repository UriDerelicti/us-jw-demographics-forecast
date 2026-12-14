#!/usr/bin/env python3
"""
make_two_branches_graphic.py

Generates a publication-grade 1600x1040 infographic (SVG + crisp PNG via rsvg-convert)
highlighting the U.S. JW English vs. Spanish demographic & real-estate disparity.
"""

import subprocess
from pathlib import Path

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
OUT_SVG = ROOT / "outputs" / "us_two_branches_disparity.svg"
OUT_PNG = ROOT / "outputs" / "us_two_branches_disparity.png"

SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1060" viewBox="0 0 1600 1060">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#111827"/>
    </linearGradient>
    <linearGradient id="headerGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#1e293b"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <filter id="shadow" x="-2%" y="-2%" width="104%" height="104%">
      <feDropShadow dx="0" dy="4" stdDeviation="6" flood-color="#000000" flood-opacity="0.35"/>
    </filter>
    <style>
      .font { font-family: 'DejaVu Sans', 'Liberation Sans', 'Noto Sans', Arial, sans-serif; }
      .title { font-size: 38px; font-weight: 800; fill: #f8fafc; letter-spacing: 0.5px; }
      .subtitle { font-size: 19px; font-weight: 400; fill: #94a3b8; }
      .panel-title { font-size: 21px; font-weight: 700; fill: #f1f5f9; }
      .panel-sub { font-size: 13.5px; fill: #94a3b8; }
      .label { font-size: 15.5px; font-weight: 600; fill: #e2e8f0; }
      .sublabel { font-size: 13px; fill: #94a3b8; }
      .val-lg { font-size: 17px; font-weight: 800; fill: #ffffff; }
      .val-coral { font-size: 17px; font-weight: 800; fill: #fb7185; }
      .val-teal { font-size: 17px; font-weight: 800; fill: #2dd4bf; }
      .val-amber { font-size: 16px; font-weight: 700; fill: #fbbf24; }
      .callout { font-size: 13.5px; font-weight: 600; fill: #fde68a; }
      .footer { font-size: 12.5px; fill: #64748b; }
      .badge-txt { font-size: 12.5px; font-weight: 700; fill: #0f172a; }
    </style>
  </defs>

  <!-- Background -->
  <rect width="1600" height="1060" fill="url(#bgGrad)"/>

  <!-- Header Banner -->
  <rect x="0" y="0" width="1600" height="122" fill="url(#headerGrad)"/>
  <rect x="0" y="120" width="1600" height="3" fill="#334155"/>
  <rect x="44" y="28" width="8" height="66" rx="4" fill="#fb7185"/>
  <text x="68" y="64" class="font title">TWO BRANCHES UNDER ONE ROOF</text>
  <text x="68" y="96" class="font subtitle">How Younger Spanish Demographics Mask the Rapid Aging &amp; Rural Hollowing-Out of U.S. English Congregations</text>

  <!-- Legend Pill Top Right -->
  <rect x="1150" y="34" width="406" height="54" rx="10" fill="#1e293b" stroke="#334155" stroke-width="1.5"/>
  <rect x="1172" y="53" width="16" height="16" rx="3" fill="#fb7185"/>
  <text x="1196" y="66" class="font label" style="font-size:14px;">Non-Hispanic / English</text>
  <rect x="1386" y="53" width="16" height="16" rx="3" fill="#2dd4bf"/>
  <text x="1410" y="66" class="font label" style="font-size:14px;">Hispanic / Spanish</text>

  <!-- ================= PANEL 1 (TOP LEFT): AGE CLIFF & RETENTION ================= -->
  <g filter="url(#shadow)">
    <rect x="44" y="148" width="744" height="430" rx="14" fill="#1e293b" stroke="#334155" stroke-width="1.5"/>
  </g>
  <text x="72" y="186" class="font panel-title">1. The Demographic Split (Pew 2023–24 RLS-III)</text>
  <text x="72" y="208" class="font panel-sub">Non-Hispanic JWs (65.6% of U.S., n=86) vs. Hispanic JWs (34.4%, n=27) — directional PUF split</text>
  <line x1="72" y1="222" x2="760" y2="222" stroke="#334155" stroke-width="1"/>

  <!-- Metric A: Age 64+ -->
  <text x="72" y="256" class="font label">Age 64+ (Born 1950s or Earlier)</text>
  <text x="760" y="256" text-anchor="end" class="font callout">2.8× older in Non-Hispanic</text>
  <!-- Non-Hisp 45.0% (scale: 100% = 560px -> 45% = 252px) -->
  <rect x="210" y="268" width="520" height="24" rx="4" fill="#0f172a"/>
  <rect x="210" y="268" width="234" height="24" rx="4" fill="#fb7185"/>
  <text x="72" y="285" class="font sublabel">Non-Hispanic</text>
  <text x="454" y="286" class="font val-coral">45.0%</text>
  <!-- Hisp 16.0% (16% * 5.2 = 83px) -->
  <rect x="210" y="298" width="520" height="24" rx="4" fill="#0f172a"/>
  <rect x="210" y="298" width="83" height="24" rx="4" fill="#2dd4bf"/>
  <text x="72" y="315" class="font sublabel">Hispanic</text>
  <text x="303" y="316" class="font val-teal">16.0%</text>

  <!-- Metric B: Under 44 -->
  <text x="72" y="358" class="font label">Under Age 44 (Born 1980s–2000s)</text>
  <text x="760" y="358" text-anchor="end" class="font callout">2.3× younger in Hispanic</text>
  <!-- Non-Hisp 26.2% (26.2 * 5.2 = 136px) -->
  <rect x="210" y="370" width="520" height="24" rx="4" fill="#0f172a"/>
  <rect x="210" y="370" width="136" height="24" rx="4" fill="#fb7185"/>
  <text x="72" y="387" class="font sublabel">Non-Hispanic</text>
  <text x="356" y="388" class="font val-coral">26.2%</text>
  <!-- Hisp 61.4% (61.4 * 5.2 = 319px) -->
  <rect x="210" y="400" width="520" height="24" rx="4" fill="#0f172a"/>
  <rect x="210" y="400" width="319" height="24" rx="4" fill="#2dd4bf"/>
  <text x="72" y="417" class="font sublabel">Hispanic</text>
  <text x="539" y="418" class="font val-teal">61.4%</text>

  <!-- Metric C: Raised-in Retention -->
  <text x="72" y="460" class="font label">Raised-In Retention Rate (Adults Still JW)</text>
  <text x="760" y="460" text-anchor="end" class="font callout">Same ~2/3 exit rate in both!</text>
  <!-- Non-Hisp 35.3% (184px) -->
  <rect x="210" y="472" width="520" height="24" rx="4" fill="#0f172a"/>
  <rect x="210" y="472" width="184" height="24" rx="4" fill="#fb7185"/>
  <text x="72" y="489" class="font sublabel">Non-Hispanic</text>
  <text x="404" y="490" class="font val-coral">35.3%</text>
  <!-- Hisp 33.2% (173px) -->
  <rect x="210" y="502" width="520" height="24" rx="4" fill="#0f172a"/>
  <rect x="210" y="502" width="173" height="24" rx="4" fill="#2dd4bf"/>
  <text x="72" y="519" class="font sublabel">Hispanic</text>
  <text x="393" y="520" class="font val-teal">33.2%</text>

  <!-- Panel 1 Key Takeaway Box -->
  <rect x="72" y="538" width="688" height="28" rx="6" fill="#0f172a"/>
  <text x="86" y="557" class="font sublabel" style="fill:#cbd5e1;">Takeaway: Hispanic JWs cushion the U.S. age curve via younger baseline &amp; immigration — not higher retention.</text>

  <!-- ================= PANEL 2 (TOP RIGHT): HALL UTILIZATION ================= -->
  <g filter="url(#shadow)">
    <rect x="812" y="148" width="744" height="430" rx="14" fill="#1e293b" stroke="#334155" stroke-width="1.5"/>
  </g>
  <text x="840" y="186" class="font panel-title">2. Kingdom Hall Utilization (Dec 2026, n = 5,248 Halls)</text>
  <text x="840" y="208" class="font panel-sub">Average congregations per physical hall — shared EN+ES buildings carry the national average (2.24)</text>
  <line x1="840" y1="222" x2="1528" y2="222" stroke="#334155" stroke-width="1"/>

  <!-- Scale: max 3.5 -> 560px (1.0 = 160px) -->
  <!-- Shared EN+ES: 3.12 -> 499px -->
  <text x="840" y="260" class="font label">Shared English + Spanish Halls</text>
  <text x="1528" y="260" text-anchor="end" class="font sublabel">2,104 halls (40.1% of U.S.)</text>
  <rect x="840" y="272" width="560" height="36" rx="6" fill="#0f172a"/>
  <rect x="840" y="272" width="499" height="36" rx="6" fill="#38bdf8"/>
  <text x="1414" y="297" class="font val-lg" style="fill:#38bdf8;">3.12 / hall</text>

  <!-- Spanish-only: 2.44 -> 390px -->
  <text x="840" y="342" class="font label">Spanish-Only Halls</text>
  <text x="1528" y="342" text-anchor="end" class="font sublabel">177 halls (3.4% of U.S.)</text>
  <rect x="840" y="354" width="560" height="36" rx="6" fill="#0f172a"/>
  <rect x="840" y="354" width="390" height="36" rx="6" fill="#2dd4bf"/>
  <text x="1414" y="379" class="font val-teal">2.44 / hall</text>

  <!-- English-only: 1.42 -> 227px -->
  <text x="840" y="424" class="font label">English-Only Halls</text>
  <text x="1528" y="424" text-anchor="end" class="font sublabel">2,616 halls (49.8% of U.S.)</text>
  <rect x="840" y="436" width="560" height="36" rx="6" fill="#0f172a"/>
  <rect x="840" y="436" width="227" height="36" rx="6" fill="#fb7185"/>
  <text x="1414" y="461" class="font val-coral">1.42 / hall</text>

  <!-- Reference Benchmark Line for Brazil 1.53 (245px) -->
  <line x1="1085" y1="266" x2="1085" y2="484" stroke="#fbbf24" stroke-width="2" stroke-dasharray="6,4"/>
  <rect x="1093" y="478" width="350" height="24" rx="4" fill="#422006" stroke="#fbbf24" stroke-width="1"/>
  <text x="1103" y="495" class="font callout" style="font-size:12.5px;">Brazil benchmark: 1.53 congs/hall (8,226 halls)</text>

  <!-- Panel 2 Takeaway Box -->
  <rect x="840" y="518" width="688" height="48" rx="6" fill="#0f172a"/>
  <text x="854" y="538" class="font sublabel" style="fill:#cbd5e1;">Half of all U.S. Kingdom Halls are English-only — and they average just 1.42 congs/hall,</text>
  <text x="854" y="556" class="font sublabel" style="fill:#cbd5e1;">lower than Brazil (1.53). Without shared EN+ES buildings, U.S. hall utilization collapses.</text>

  <!-- ================= PANEL 3 (BOTTOM LEFT): METRO vs RURAL HOLLOWING ================= -->
  <g filter="url(#shadow)">
    <rect x="44" y="604" width="744" height="390" rx="14" fill="#1e293b" stroke="#334155" stroke-width="1.5"/>
  </g>
  <text x="72" y="642" class="font panel-title">3. Where Collapse Hits First: Rural English Halls</text>
  <text x="72" y="664" class="font panel-sub">% of physical Kingdom Halls down to a single congregation (NY &amp; PA metro vs. rural split)</text>
  <line x1="72" y1="678" x2="760" y2="678" stroke="#334155" stroke-width="1"/>

  <!-- Scale: 100% = 420px -->
  <!-- NYC 5 Boroughs: 9.8% (41px) -->
  <text x="72" y="714" class="font label">NYC 5 Boroughs</text>
  <text x="72" y="732" class="font sublabel">2.82 congs/hall · 49% EN</text>
  <rect x="260" y="700" width="420" height="30" rx="5" fill="#0f172a"/>
  <rect x="260" y="700" width="41" height="30" rx="5" fill="#38bdf8"/>
  <text x="692" y="721" class="font val-lg" style="fill:#38bdf8;">9.8%</text>

  <!-- Upstate / Rural NY: 50.4% (212px) -->
  <text x="72" y="772" class="font label">Upstate / Rural NY</text>
  <text x="72" y="790" class="font sublabel">1.73 congs/hall · 86% EN</text>
  <rect x="260" y="758" width="420" height="30" rx="5" fill="#0f172a"/>
  <rect x="260" y="758" width="212" height="30" rx="5" fill="#fb7185"/>
  <text x="692" y="779" class="font val-coral">50.4%</text>

  <line x1="72" y1="808" x2="760" y2="808" stroke="#334155" stroke-width="1" stroke-dasharray="4,4"/>

  <!-- Philly Metro: 8.3% (35px) -->
  <text x="72" y="842" class="font label">Philadelphia Metro</text>
  <text x="72" y="860" class="font sublabel">2.78 congs/hall · 76% EN</text>
  <rect x="260" y="828" width="420" height="30" rx="5" fill="#0f172a"/>
  <rect x="260" y="828" width="35" height="30" rx="5" fill="#38bdf8"/>
  <text x="692" y="849" class="font val-lg" style="fill:#38bdf8;">8.3%</text>

  <!-- Rural N/W PA: 70.8% (297px) -->
  <text x="72" y="900" class="font label">Rural N / W PA</text>
  <text x="72" y="918" class="font sublabel">1.42 congs/hall · 90% EN</text>
  <rect x="260" y="886" width="420" height="30" rx="5" fill="#0f172a"/>
  <rect x="260" y="886" width="297" height="30" rx="5" fill="#fb7185"/>
  <text x="692" y="907" class="font val-coral">70.8%</text>

  <rect x="72" y="938" width="688" height="40" rx="6" fill="#0f172a"/>
  <text x="86" y="955" class="font sublabel" style="fill:#cbd5e1;">Today's slow closures (-50 in 2026) aren't profitable flips — they're isolated, aging rural English</text>
  <text x="86" y="972" class="font sublabel" style="fill:#cbd5e1;">congregations shrinking past operational collapse where a Spanish circuit 50 mi away can't help.</text>

  <!-- ================= PANEL 4 (BOTTOM RIGHT): FOOTPRINT & 2027 CONVENTIONS ================= -->
  <g filter="url(#shadow)">
    <rect x="812" y="604" width="744" height="390" rx="14" fill="#1e293b" stroke="#334155" stroke-width="1.5"/>
  </g>
  <text x="840" y="642" class="font panel-title">4. Two Sub-Branches + Niche Projects (2026–2027)</text>
  <text x="840" y="664" class="font panel-sub">U.S. congregations (11,753) vs. 2027 Regional Conventions (506) &amp; JW Assembly Hall share</text>
  <line x1="840" y1="678" x2="1528" y2="678" stroke="#334155" stroke-width="1"/>

  <!-- Card 1: English -->
  <rect x="840" y="696" width="688" height="78" rx="8" fill="#0f172a" stroke="#fb7185" stroke-width="1.5"/>
  <text x="860" y="724" class="font val-coral">ENGLISH SUB-BRANCH</text>
  <text x="1508" y="724" text-anchor="end" class="font val-lg">7,560 congs (64.3%)</text>
  <text x="860" y="750" class="font sublabel" style="fill:#cbd5e1;">281 conventions (55.5% of U.S.) · 26.9 congs/conv · 53.4% in JW Assembly Halls</text>
  <text x="860" y="766" class="font sublabel">Spread thinly nationwide (only 36.3% in top 5 states); oldest age curve (45% aged 64+)</text>

  <!-- Card 2: Spanish -->
  <rect x="840" y="790" width="688" height="78" rx="8" fill="#0f172a" stroke="#2dd4bf" stroke-width="1.5"/>
  <text x="860" y="818" class="font val-teal">SPANISH SUB-BRANCH</text>
  <text x="1508" y="818" text-anchor="end" class="font val-lg">3,326 congs (28.3%)</text>
  <text x="860" y="844" class="font sublabel" style="fill:#cbd5e1;">160 conventions (31.6% of U.S.) · 20.8 congs/conv · 68.8% in JW Assembly Halls</text>
  <text x="860" y="860" class="font sublabel">61.6% in CA, TX, FL, NY, IL (outnumbers English in TX: 49% vs 47%); 61% under age 44</text>

  <!-- Card 3: Other 57 Languages -->
  <rect x="840" y="884" width="688" height="78" rx="8" fill="#0f172a" stroke="#64748b" stroke-width="1.5"/>
  <text x="860" y="912" class="font val-amber">OTHER 57 LANGUAGES (Niche Projects)</text>
  <text x="1508" y="912" text-anchor="end" class="font val-lg">867 congs (7.4%)</text>
  <text x="860" y="938" class="font sublabel" style="fill:#cbd5e1;">+ 340 language groups · 65 conventions (12.8%) · 98.5% held in JW Assembly Halls (64 of 65)</text>
  <text x="860" y="954" class="font sublabel">Largely staffed from English congregations outside major metro immigrant hubs</text>

  <!-- Footer -->
  <text x="44" y="1028" class="font footer">Sources: hub.jw.org API (Dec 2026: 11,753 U.S. congs, 5,248 halls; 506 scheduled 2027 convs) &amp; Pew 2023–24 RLS-III PUF (N=36,908).</text>
  <text x="1556" y="1028" text-anchor="end" class="font footer" style="fill:#94a3b8;">github.com/UriDerelicti/us-jw-demographics-forecast</text>
</svg>
"""

OUT_SVG.write_text(SVG.strip() + "\n", encoding="utf-8")
subprocess.run(["rsvg-convert", "-w", "1600", str(OUT_SVG), "-o", str(OUT_PNG)], check=True)
print(f"[OK] Wrote {OUT_SVG} and {OUT_PNG} ({OUT_PNG.stat().st_size:,} bytes)")
