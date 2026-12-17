# Portugal EV open data: utilisation, energy and revenue per charging site

Estimated kWh and operator revenue per day at every public charging site in Portugal, built only from the
public data that operators must publish under the EU AFIR regulation (Article 20), via the MOBI.E National
Access Point.

## Pipeline

| Step | What | When | Where |
|---|---|---|---|
| 1 Sample | Live status of every charge point (~20,000) and the operator tariff | every 5 min (a self-restarting run, plus a cron backup) | `data/samples/`, `data/tariffs/` |
| 2 Registry | Sites, charge points, connector type, AC/DC, max power, operator | daily, after 02:00 UTC | `data/registry/` |
| 3 Build | Sessions, modelled kWh and revenue per site, hourly profile (last 7 days) | daily, after 05:00 Lisbon | `data/marts/` |
| 4 Report | Yesterday in one page: sessions, energy, revenue, busiest hour, top sites, operators | daily, after 05:00 Lisbon | `data/reports/` |
| 4b Dashboard extract | Small CSVs (5-min status, hourly profile, top sites, operators, daily history) for the dashboard | daily, after 05:00 Lisbon | `data/dashboard/` |
| 4c Weekly KPIs | The fixed weekly indicators (definitions v1, below), for the Friday–Thursday week | Fridays, after the daily report | `data/weekly/` |
| 5 Health | If no sample for 20 min: restarts the sampler and fails, so GitHub emails the owner | every 30 min | Actions tab |

This repository holds the code and the method, which are open. The data the pipeline produces (sample history,
registry snapshots, sessions, modelled energy and revenue per site) is written to a separate private store and is
not published here. Run the pipeline yourself to build your own copy: the source data is public. The pipeline runs
on GitHub Actions; workflow logs show only network-wide counts.

## Method

1. **Sessions.** A session is a run of consecutive "charging" samples on one charge point. Duration is measured
   to ±5 min. MOBI.E has no separate "occupied" state, so a car left plugged in after charging still counts.
2. **Energy: charging-curve model** (`model/curves.py`). For each session it simulates, minute by minute, the
   power a mix of vehicle archetypes accepts as their battery fills (`model/fleet.json`), capped by the
   charger's power, and stops at the car's target charge. Tesla sites use a Tesla-heavy mix.
3. **Revenue.** Operator (OPC) tariff from the same feed: €/kWh × kWh + €/min × minutes + flat fee. This is
   the operator's gross price as published. It excludes the retailer (CEME) energy charge, the EGME fee and
   the taxes the driver also pays.
4. **Sites.** Charge points of the same operator within ~150 m form one site.

## What is measured and what is modelled

| Measured (public data) | Modelled (assumptions in `model/fleet.json`) |
|---|---|
| Sessions, duration, time of day, occupancy | kWh per session (vehicle mix, battery, charging curves, start/target charge) |
| Charger power, operator, location, tariff | Revenue (tariff × modelled kWh) |

**Calibration (December 2026).** MOBI.E's figures for October 2026 (about 1,042,000 sessions and over 24,000 MWh)
give about 23 kWh per session on its network. The first model gave 26.6 kWh per session on the same points, so
four assumptions were added, each with a physical reason and none fitted to the target:

| Change | kWh per session (non-Tesla points) |
|---|---:|
| First model | 26.6 |
| 3 plugged-in minutes with no energy (plugging in, authorising, unplugging) | 25.4 |
| Sub-100 kW DC units deliver 85% of nameplate (current limit at 400 V) | 24.9 |
| 15% of DC users drive older cars that take at most ~50 kW | 23.3 |
| 30% of AC users drive plug-in hybrids (3.7 kW, small battery) | 22.6 |

Measured on the sessions of 11–13 Dec 2026. Per point, sessions and energy are 4–14% above MOBI.E's
October rates, once the feed's ~20,000 points are set against the ~16,400 of the MOBI.E network. This is a
calibration, not a validation: validating it needs an operator's metered data.

## Weekly indicators (definitions v1)

A weekly series for Portugal, with definitions fixed so that one week can be compared with the next. If a
definition changes, its version goes up (v2, …) and every published figure says which version it uses.
Code: `pipeline/weekly.py`. Week = 7 Lisbon days, Friday to Thursday. Only network totals and charger classes are
computed, never per site or per point.

| Indicator | Definition (v1) | Measured or modelled |
|---|---|---|
| Charger classes | AC; DC below 150 kW; DC 150 kW and above (the point's maximum power in the registry) | — |
| Share of points charging | Share of point-samples with status *charging*, over every sample of the week, among points present in the feed. Includes plugged-in time after the car is full | Measured |
| Time in use by class | The same share, per charger class | Measured |
| Hourly profile | Share charging per Lisbon hour of the day, averaged over the week, network and per class | Measured |
| Out of service | Share of point-samples *out of order* or *inoperative*; and points in that status in every sample up to the end of the week for at least 1, 3 and 7 days | Measured |
| Status unknown | Share of point-samples with no known status | Measured |
| Sessions per day | Mean of the daily reports over the days with at least 90% coverage; days below it are listed and left out | Measured |
| Energy per day and per session | The same mean, from the charging-curve model | Modelled |
| Network | Points in the registry at the start and end of the week, by class; points added and removed (these can include identifier changes in the feed) | Measured |
| Coverage | Samples stored ÷ (7 × 288) | Measured |

**Cross-checks.** The model gives about 23.3 kWh per session; MOBI.E's MOBI.Data reports 23.9 kWh per session on its
network in November 2026. The share of points charging (about 12% in mid-December) is in line with the UVE
Observatório's 11.1% time in use for November 2026, which counts sockets rather than points over a different month.

## Known biases and how they are handled

Polling every 5 minutes (the rate MOBI.E publishes at) and a public status feed bring known errors. We handle them
openly rather than hide them; every count below is in each day's `summary.json` and report.

| Issue | Effect | Handling |
|---|---|---|
| Partial feeds: MOBI.E occasionally publishes a snapshot missing a third or more of the points | Cars plugged in for hours look like new sessions | Sampler rejects a feed with < 95% of known points; analysis skips stored ones below 95% of the median |
| Stuck status: a point reports *charging* for many hours | Inflates utilisation and sessions | DC runs > 4 h and AC runs > 24 h are excluded from sessions, energy and utilisation |
| Back-to-back sessions: at busy fast sites the next car often plugs in within 5 minutes | Two sessions read as one long one; the energy model caps it at one car's charge | At sites busy ≥ 20% of the time, a DC session ≥ 80 min on a ≥ 100 kW point counts as `floor(minutes / 40)` sessions (estimate) |
| Short sessions under 5 minutes | Missed entirely | Not corrected; a German study of 2- vs 4-minute polling found ~1.6% of sessions are this short |
| Idle time after a full battery | Counted as plugged-in time | The energy model adds no kWh once the car reaches its target charge |

The split rule's thresholds are estimates and are the main thing a validation against an operator's metered data
would test.

## Run locally

```bash
python3 pipeline/registry.py      # writes data/registry/
python3 pipeline/sample.py        # one sample into data/samples/
python3 pipeline/build.py --days 7
python3 model/curves.py           # prints kWh by session length for a few charger classes
```
Standard library only, Python 3.9+. `DATA_DIR` overrides the data folder.

## Source

MOBI.E AFIR National Access Point: `ev-nap.mobie.pt/integration/nap/evActualStatus` and `.../evChargingInfra`
(DATEX II). Reuse terms of the source data: see the MOBI.E NAP. Credit: "Fonte: MOBI.E, dados AFIR".

## Licence

- **Code and method:** [GNU AGPL v3.0](LICENSE). Anyone may use, study and change it; if you run a modified
  version as a network service, you must offer its source to its users.
- **Data produced by the pipeline:** not in this repository; all rights reserved.
- **Figures and charts the author publishes:** CC BY-NC 4.0, crediting "Paulo Mourão / pt-ev-open-data, a partir
  de dados MOBI.E".

See [NOTICE](NOTICE). For other licensing terms, contact the author on GitHub.
