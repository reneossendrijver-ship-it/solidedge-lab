# SolidEdge Lab — Playbook

MODE: PAPER

## Mandate
We doen paper trading op BTC, ETH en de top-30 Binance USDT-perps. We riskeren maximaal 15% van €10.000 paper-kapitaal. We doen nooit iets met echt geld, exchange-keys of wallets.

## Setup (vastgesteld 2026-12-02)
| # | Onderwerp | Waarde |
|---|---|---|
| 1 | Lab / markten / data | SolidEdge Lab · BTC, ETH, top-30 perps · Binance public data via CCXT |
| 2 | Kapitaal en limieten | €10.000 paper · 1% risico/trade · −3% daglimiet · kill switch −15% vanaf top |
| 3 | Tijdzone / brief | Europe/Amsterdam · 07:30 |
| 4 | Kanaal | Telegram |
| 5 | Timeframes | intraday + swing, geen scalps · max 3 trades/dag |
| 6 | Setups per ochtend | max 2 |
| 7 | Hefboom / short | max 2x · short toegestaan |
| 8 | Ervaring | beginner — leg begrippen uit |

## Risk rules
- Risico per trade ≤ 1% · daglimiet −3% (geen nieuwe entries tot volgende UTC-dag) · kill switch −15% vanaf high.
- Hefboom ≤ 2x. Geen martingale, geen bijkopen in verlies, stop nooit verplaatsen of verwijderen.
- Elke positie heeft een stop vanaf de eerste seconde.
- Geen verzonnen getallen: echte data of leeg.
- Fees zonder bekende tier: 0,10%/kant spot, 0,05%/kant perps.

## Thresholds
- EV > 0,15R na kosten · ≥ 50 analogen · alle 7 gates · score ≥ 8/10 voor de brief.
- Max 50 varianten/dag getest · max 2.000 regels/nacht in search_log.csv.
- Event days (CPI 8:30 ET, FOMC 14:00 ET): geen entries 30 min voor tot 30 min na.

## Data rules (aanvulling)
- Bars met nul volume tellen niet als signaal of fill (42 symbolen hebben er >100, vooral rond delisting).
- ANTUSDT (21.674 u gat) en BNXUSDT (518 u gat) alleen testen op periodes zonder gat.

## Infra
- Repo: github.com/reneossendrijver-ship-it/solidedge-lab (openbaar). Data-download via GitHub Actions (.github/workflows/fetch-data.yml) → branch `data`. Claude's werkomgeving bereikt geen exchange-API's, wel GitHub.

## Status
- [x] Night 1: mandaat, limieten, mappen
- [x] Night 2: data 2022-12..2026-11 (279 symbolen ooit in maandelijkse top-30, 930 gescand incl. delisted), branch `data`; calendar.md
- [ ] Open beslissing: TradFi-perps (XAU, NVDA, SOXL, ...) in de top-30 — uitsluiten of meenemen?
- [ ] Night 3–7
