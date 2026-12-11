# Portugal public EV charging: Thu 10 Dec 2026

> ⚠️ Partial day: 10 of 288 samples (3.5% coverage). Daily totals are scaled up from the hours sampled, so read them as indicative.

Not enough of the day was sampled for reliable daily totals; the status mix below is measured.

![Share of charge points charging by hour](latest.svg)

| Metric | Day | vs previous day |
|---|---:|---:|
| Charge points in the registry | 19 972 |  |
| Points charging, day average | 9.3% |  |
| Sessions completed | 8 863 |  |
| Average session (plugged-in time) | 20 min |  |
| Energy per session (modelled) | 18.6 kWh |  |
| Energy delivered (modelled) | 164.6 MWh |  |
| Operator revenue (OPC tariff) | €79 807 |  |
| Out of order or inoperative | 6.1% |  |
| Status unknown | 7.1% |  |
| Data coverage | 3.5% | |

## Top 10 sites by energy

| # | Operator | City | Points (DC) | Max kW | Sessions | Avg min | kWh | € |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Tesla | Fátima | 32 (32) | 250 | 205 | 18 | 6 928 | 4 988 |
| 2 | Tesla | Mealhada | 40 (40) | 250 | 115 | 18 | 3 581 | 1 755 |
| 3 | Galp | Azambuja | 24 (24) | 400 | 115 | 17 | 3 380 | 2 157 |
| 4 | Continente | Amadora | 27 (23) | 350 | 102 | 22 | 2 233 | 850 |
| 5 | Tesla | Matosinhos | 20 (20) | 250 | 64 | 18 | 1 968 | 1 516 |
| 6 | EDP | Estarreja | 26 (24) | 400 | 64 | 15 | 1 804 | 828 |
| 7 | Tesla | Alcacer do Sal | 32 (32) | 250 | 64 | 15 | 1 665 | 766 |
| 8 | Galp | Pombal | 14 (14) | 400 | 64 | 12 | 1 499 | 975 |
| 9 | Powerdot | Almada | 17 (14) | 150 | 38 | 32 | 1 444 | 794 |
| 10 | Powerdot | Sintra | 5 (4) | 150 | 38 | 27 | 1 392 | 515 |

## Operators by sessions

| Operator | Points | Sessions | Share | Sessions per point | MWh | € |
|---|---:|---:|---:|---:|---:|---:|
| Galp | 3 288 | 1 588 | 18% | 0.48 | 26.9 | 16 103 |
| EDP | 3 529 | 1 204 | 14% | 0.34 | 18.9 | 7 184 |
| Powerdot | 2 222 | 1 191 | 13% | 0.54 | 26.2 | 12 217 |
| WOWPLUG | 1 593 | 653 | 7% | 0.41 | 2.5 | 587 |
| Atlante | 1 186 | 615 | 7% | 0.52 | 12.4 | 6 665 |
| Tesla | 192 | 487 | 5% | 2.53 | 15.3 | 9 775 |
| Continente | 938 | 474 | 5% | 0.51 | 9.2 | 3 432 |
| Iberdrola · BP Pulse | 769 | 384 | 4% | 0.50 | 9.8 | 4 243 |
| Galpgeste | 298 | 320 | 4% | 1.07 | 6.9 | 4 189 |
| Repsol | 592 | 256 | 3% | 0.43 | 3.5 | 1 006 |

## How to read this

- **Measured:** status of every public charge point in MOBI.E's AFIR open-data feed, sampled every 5 minutes. A session is a run of consecutive *charging* samples on one point, so times are ±5 min and very short sessions can be missed.
- **Plugged-in time, not charging time:** the feed has no separate *occupied* state, so a car left plugged in after it finished still counts.
- **Modelled:** energy comes from a charging-curve model (charger power vs what typical cars accept as they fill up). Calibration target: 22–25 kWh per session network-wide (MOBI.E public figures).
- **Revenue:** the operator's (OPC) published tariff × modelled energy and time. Excludes the retailer (CEME) charge, network fees and VAT the driver also pays.
- **Data quality:** partial feeds are skipped; a status stuck on *charging* (DC over 4 h, AC over 24 h) is excluded; at busy fast sites a DC session over 80 min is counted as back-to-back sessions of ~40 min, since a car leaving and the next plugging in within 5 minutes looks like one session. Today: 0 partial samples skipped, 0 stuck statuses excluded, 0 long sessions split (+0 sessions).
- A session that runs past midnight is counted on the day it starts (energy up to midnight). Sessions already under way at midnight or after a gap in the data are left out of the averages.

Source: MOBI.E AFIR open data (ev-nap.mobie.pt). Method and code: [github.com/pjgmourao-dotcom/pt-ev-open-data](https://github.com/pjgmourao-dotcom/pt-ev-open-data).
