# ideas.md — Night 3 (2026-12-03)

Elk idee: wat, **wie verliest en waarom**, benodigde data. Status: alles "wacht op test" (Night 4). ✅ = data aanwezig, ⏳ = extra data nodig.

## A. Funding / carry
1. **Funding-extreem short** — short bij funding >3× eigen 30d-gemiddelde én prijs >2 ATR boven 20d-gemiddelde. Verliezer: late longs met hefboom die dure funding betalen en uitgestopt worden. ✅
2. **Funding-extreem long (squeeze)** — long bij sterk negatieve funding + prijs stopt met dalen (hogere low op 4h). Verliezer: drukke shorts die moeten afdekken. ✅
3. **Funding-carry, prijsneutraal** — long laagste-funding coin, short hoogste-funding coin (top-30), wekelijks herschikken. Verliezer: wie structureel te veel betaalt voor hefboom. ✅
4. **Funding-moment fade** — positie 1–2 uur vóór funding-afrekening tegen de betalende kant in, sluiten na afrekening. Verliezer: traders die net voor afrekening sluiten (voorspelbare flow). ✅ (kosten-gevoelig)

## B. Momentum / trend
5. **Tijdreeks-trend** — long als 20d > 50d gemiddelde, anders flat (of short). Verliezer: trage kapitaalstromen die laat instappen. ✅
6. **Cross-sectioneel momentum** — wekelijks long top-5 en short bottom-5 op 4-weeks rendement. Verliezer: wie op winnaars te laat en verliezers te vroeg reageert. ✅
7. **Breakout met volumebevestiging** — 20d-high + volume >2× normaal, stop onder breakout-candle. Verliezer: shorts op het hoogtepunt van de range. ✅
8. **BTC leidt alts** — alt long/short volgt BTC-beweging >2% in 4h met vertraging. Verliezer: trage alt-market-makers. ✅
9. **Volatiliteitscompressie → expansie** — na 10 dagen laagste range in 90 dagen, mee met de uitbraakrichting. Verliezer: optie/range-verkopers die verrast worden. ✅

## C. Mean reversion
10. **Liquidatie-flush kopen** — 1h-candle −8% met 4× volume, long bij sluiting boven helft van de candle. Verliezer: gedwongen verkopers (liquidaties) die tegen elke prijs verkopen. ✅ (proxy; echte liquidaties ⏳)
11. **Blow-off top fade** — +100% in 7d + funding >30% p.j. → short na eerste 4h lagere high. Verliezer: FOMO-kopers op de top (vgl. EVAA nu). ✅
12. **Overreactie top-30 dagverliezer** — long grootste 24h-verliezer, 2 dagen vasthouden. Verliezer: paniekverkopers. ✅
13. **RSI-extreem in range-regime** — alleen in range-regime, long RSI(2)<5, short RSI(2)>95. Verliezer: korte-termijn-overreactie. ✅

## D. Tijd / kalender
14. **Uur-van-de-dag** — systematische rendementsverschillen rond Azië-/EU-/US-opening. Verliezer: voorspelbare institutionele flows. ✅
15. **Weekend-effect** — dun weekendvolume → bewegingen die maandag terugdraaien. Verliezer: weekendtraders in een dunne markt. ✅
16. **Maandeinde / kwartaaleinde** — rebalancing-flows laatste dagen van de maand. Verliezer: verplichte rebalancers. ✅

## E. Events
17. **CPI/FOMC na-de-release-drift** — 15 min na release mee met richting bevestigd op 2 bronnen, halve size. Verliezer: traders verkeerd gepositioneerd voor de release. ✅ (calendar.md + 1h-data; 1m-data beter ⏳)
18. **Pre-FOMC drift** — rendement in de 24h vóór FOMC-besluit. Verliezer: risicomijdende verkopers vooraf. ✅

## F. Listing / structuur
19. **Nieuwe listing fade** — short nieuwe perp na eerste 72h als funding positief blijft. Verliezer: hype-kopers bij introductie, plus token-unlock-verkopers. ✅ (unlock-kalender ⏳)
20. **Delisting-aankondiging** — short na aankondiging tot delisting. Verliezer: houders die moeten verkopen. ⏳ (aankondigingsdata nodig)
21. **Open-interest-divergentie** — prijs stijgt terwijl OI daalt = zwakke rally → fade. Verliezer: shorts die afdekken zijn op. ⏳ (OI-data via data.binance.vision metrics)
22. **Spread tussen beurzen** — prijs/funding-verschil Binance vs Bybit/Hyperliquid. Verliezer: trage arbitrage. ⏳ (tweede beurs nodig)

## Volgende stap (Night 4)
Ideeën met ✅ coderen en backtesten op 4 jaar met 2× kosten, door de 7 gates. Max 50 varianten per dag, alles gelogd.
