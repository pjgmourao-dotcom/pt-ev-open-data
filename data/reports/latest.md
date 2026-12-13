# Portugal public EV charging: Sat 12 Dec 2026

**46 197 charging sessions**, about **1 250.7 MWh** delivered (modelled) and **€595 653** of operator revenue at published tariffs. Busiest hour: **15:00**, with 3 800 points charging.

![Share of charge points charging by hour](latest.svg)

| Metric | Day | vs previous day |
|---|---:|---:|
| Charge points in the registry | 19 983 | +0% |
| Points charging, day average | 13.0% | −0.5 pp |
| Sessions completed | 46 197 | −0% |
| Average session (plugged-in time) | 67 min | +2% |
| Energy per session (modelled) | 27.1 kWh | −0% |
| Energy delivered (modelled) | 1 250.7 MWh | −1% |
| Operator revenue (OPC tariff) | €595 653 | −0% |
| Out of order or inoperative | 6.0% | −0.2 pp |
| Status unknown | 7.3% | +0.1 pp |
| Data coverage | 95.8% | |

## Top 10 sites by energy

| # | Operator | City | Points (DC) | Max kW | Sessions | Avg min | kWh | € |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Tesla | Matosinhos | 20 (20) | 250 | 504 | 41 | 20 600 | 15 862 |
| 2 | Tesla | Fátima | 32 (32) | 250 | 388 | 32 | 15 178 | 10 928 |
| 3 | Tesla | Mealhada | 40 (40) | 250 | 390 | 31 | 14 923 | 7 312 |
| 4 | Tesla | Almancil | 24 (24) | 250 | 283 | 38 | 11 354 | 8 288 |
| 5 | Continente | Amadora | 27 (23) | 350 | 310 | 63 | 10 350 | 4 017 |
| 6 | Galp | Azambuja | 24 (24) | 400 | 317 | 25 | 10 081 | 6 275 |
| 7 | Tesla | Alcacer do Sal | 32 (32) | 250 | 205 | 31 | 7 673 | 3 530 |
| 8 | Continente | Telheiras | 12 (12) | 240 | 191 | 50 | 6 889 | 2 549 |
| 9 | EDP | Estarreja | 26 (24) | 400 | 228 | 23 | 6 830 | 3 238 |
| 10 | Powerdot | Porto | 28 (20) | 200 | 205 | 49 | 6 581 | 2 506 |

## Operators by sessions

| Operator | Points | Sessions | Share | Sessions per point | MWh | € |
|---|---:|---:|---:|---:|---:|---:|
| Galp | 3 298 | 7 682 | 17% | 2.33 | 183.6 | 105 285 |
| Powerdot | 2 222 | 6 483 | 14% | 2.92 | 195.9 | 89 949 |
| EDP | 3 528 | 5 326 | 12% | 1.51 | 136.8 | 60 297 |
| Continente | 938 | 4 618 | 10% | 4.92 | 138.5 | 52 214 |
| Atlante | 1 177 | 3 887 | 8% | 3.30 | 103.7 | 53 358 |
| Tesla | 192 | 2 025 | 4% | 10.55 | 79.4 | 51 563 |
| WOWPLUG | 1 593 | 1 966 | 4% | 1.23 | 36.5 | 11 419 |
| Iberdrola · BP Pulse | 769 | 1 869 | 4% | 2.43 | 60.8 | 28 121 |
| CNT | 301 | 1 303 | 3% | 4.33 | 36.7 | 14 051 |
| Prio.E Mobility Solutions | 294 | 1 194 | 3% | 4.06 | 36.7 | 11 239 |

## How to read this

- **Measured:** status of every public charge point in MOBI.E's AFIR open-data feed, sampled every 5 minutes. A session is a run of consecutive *charging* samples on one point, so times are ±5 min and very short sessions can be missed.
- **Plugged-in time, not charging time:** the feed has no separate *occupied* state, so a car left plugged in after it finished still counts.
- **Modelled:** energy comes from a charging-curve model (charger power vs what typical cars accept as they fill up). Calibration target: 22–25 kWh per session network-wide (MOBI.E public figures).
- **Revenue:** the operator's (OPC) published tariff × modelled energy and time. Excludes the retailer (CEME) charge, network fees and VAT the driver also pays.
- **Data quality:** partial feeds are skipped; a status stuck on *charging* (DC over 4 h, AC over 24 h) is excluded; at busy fast sites a DC session over 80 min is counted as back-to-back sessions of ~40 min, since a car leaving and the next plugging in within 5 minutes looks like one session. Today: 0 partial samples skipped, 184 stuck statuses excluded, 865 long sessions split (+1183 sessions).
- A session that runs past midnight is counted on the day it starts (energy up to midnight). Sessions already under way at midnight or after a gap in the data are left out of the averages.

Source: MOBI.E AFIR open data (ev-nap.mobie.pt). Method and code: [github.com/pjgmourao-dotcom/pt-ev-open-data](https://github.com/pjgmourao-dotcom/pt-ev-open-data).
