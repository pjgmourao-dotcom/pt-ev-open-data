# Portugal public EV charging: Fri 11 Dec 2026

**46 400 charging sessions**, about **1 261.6 MWh** delivered (modelled) and **€598 369** of operator revenue at published tariffs. Busiest hour: **13:00**, with 3 937 points charging.

![Share of charge points charging by hour](latest.svg)

| Metric | Day | vs previous day |
|---|---:|---:|
| Charge points in the registry | 19 972 | +0% |
| Points charging, day average | 13.5% | +4.2 pp |
| Sessions completed | 46 400 | +424% |
| Average session (plugged-in time) | 66 min | +231% |
| Energy per session (modelled) | 27.2 kWh | +46% |
| Energy delivered (modelled) | 1 261.6 MWh | +666% |
| Operator revenue (OPC tariff) | €598 369 | +650% |
| Out of order or inoperative | 6.2% | +0.1 pp |
| Status unknown | 7.2% | +0.1 pp |
| Data coverage | 95.8% | |

## Top 10 sites by energy

| # | Operator | City | Points (DC) | Max kW | Sessions | Avg min | kWh | € |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Tesla | Mealhada | 40 (40) | 250 | 454 | 32 | 17 566 | 8 608 |
| 2 | Tesla | Matosinhos | 20 (20) | 250 | 424 | 39 | 17 049 | 13 128 |
| 3 | Tesla | Fátima | 32 (32) | 250 | 389 | 32 | 15 291 | 11 009 |
| 4 | Galp | Azambuja | 24 (24) | 400 | 369 | 27 | 11 848 | 7 414 |
| 5 | Tesla | Almancil | 24 (24) | 250 | 281 | 35 | 11 134 | 8 128 |
| 6 | Continente | Amadora | 27 (23) | 350 | 256 | 66 | 8 962 | 3 479 |
| 7 | EDP | Estarreja | 26 (24) | 400 | 279 | 26 | 8 582 | 4 314 |
| 8 | Tesla | Alcacer do Sal | 32 (32) | 250 | 209 | 33 | 8 200 | 3 772 |
| 9 | Powerdot | Porto | 28 (20) | 200 | 232 | 45 | 7 672 | 2 919 |
| 10 | Continente | Telheiras | 12 (12) | 240 | 190 | 49 | 6 869 | 2 541 |

## Operators by sessions

| Operator | Points | Sessions | Share | Sessions per point | MWh | € |
|---|---:|---:|---:|---:|---:|---:|
| Galp | 3 288 | 7 712 | 17% | 2.35 | 185.9 | 106 799 |
| Powerdot | 2 222 | 6 438 | 14% | 2.90 | 193.6 | 88 568 |
| EDP | 3 529 | 5 632 | 12% | 1.60 | 145.9 | 64 453 |
| Continente | 938 | 4 404 | 9% | 4.70 | 133.4 | 50 134 |
| Atlante | 1 186 | 3 698 | 8% | 3.12 | 99.6 | 51 442 |
| Tesla | 192 | 2 006 | 4% | 10.45 | 78.6 | 50 149 |
| Iberdrola · BP Pulse | 769 | 1 936 | 4% | 2.52 | 63.5 | 29 371 |
| WOWPLUG | 1 593 | 1 798 | 4% | 1.13 | 31.4 | 8 457 |
| CNT | 301 | 1 313 | 3% | 4.36 | 37.7 | 14 388 |
| Prio.E Mobility Solutions | 294 | 1 293 | 3% | 4.40 | 39.2 | 12 028 |

## How to read this

- **Measured:** status of every public charge point in MOBI.E's AFIR open-data feed, sampled every 5 minutes. A session is a run of consecutive *charging* samples on one point, so times are ±5 min and very short sessions can be missed.
- **Plugged-in time, not charging time:** the feed has no separate *occupied* state, so a car left plugged in after it finished still counts.
- **Modelled:** energy comes from a charging-curve model (charger power vs what typical cars accept as they fill up). Calibration target: 22–25 kWh per session network-wide (MOBI.E public figures).
- **Revenue:** the operator's (OPC) published tariff × modelled energy and time. Excludes the retailer (CEME) charge, network fees and VAT the driver also pays.
- **Data quality:** partial feeds are skipped; a status stuck on *charging* (DC over 4 h, AC over 24 h) is excluded; at busy fast sites a DC session over 80 min is counted as back-to-back sessions of ~40 min, since a car leaving and the next plugging in within 5 minutes looks like one session. Today: 3 partial samples skipped, 149 stuck statuses excluded, 774 long sessions split (+1052 sessions).
- A session that runs past midnight is counted on the day it starts (energy up to midnight). Sessions already under way at midnight or after a gap in the data are left out of the averages.

Source: MOBI.E AFIR open data (ev-nap.mobie.pt). Method and code: [github.com/pjgmourao-dotcom/pt-ev-open-data](https://github.com/pjgmourao-dotcom/pt-ev-open-data).
