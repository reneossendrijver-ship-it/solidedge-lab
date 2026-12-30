# Graveyard

Nothing here comes back under a new name. Same behavior plus same trigger is a repeat.

## Inherited from Trading Floor (all failed its 90-day test, December 2026)
- breakout: 20-day high on 2x volume, buy
- breakdown: 20-day low on 2x volume, sell short
- flush_buy: one-hour drop of 8% on 4x volume, buy after a close above the candle's middle
- funding_fade: funding above 30% a year and price stretched, short on a break of the 4-hour low
- funding_squeeze: funding below -30% a year with rising lows, buy

## Night Desk
| ID | Family | Behavior and trigger | Died at | Evidence |
|---|---|---|---|---|
| ND-004 | session_open | strong first two hours after the US open, follow | scoring, 2026-12-30 | 8 of 12: weak cause for most coins |
| ND-005 | btc_lead | Bitcoin moves 2% in 4 hours, trade coins that lag | scoring, 2026-12-30 | 8 of 12: 4 hours is late, laggards may just be weak |
| ND-008 | funding_crowd | first negative funding after a crowded week, buy | scoring, 2026-12-30 | 8 of 12: one negative payment is noisy |
| ND-010 | funding_time | short in the hour before an expensive funding payment | scoring, 2026-12-30 | 4 of 12: the predicted rate is not in our data |
| ND-011 | macro | buy 24 hours before a Fed decision | scoring, 2026-12-30 | 8 of 12: about 24 events in 3 years |
| ND-012 | unlock | short before large token unlocks | scoring, 2026-12-30 | 3 of 12: no verified unlock calendar |
| ND-001 | weekend | weekend move over 1 daily range, fade from Sunday 22:00 UTC | napkin, 2026-12-30 | 10 of 20 as predicted, median -0.28% after costs |
| ND-003 | round_number | first poke through a round number that closes back, fade | napkin, 2026-12-30 | 8 of 20 as predicted, median -1.33% after costs |
| ND-009 | thin_shock | one-hour jump over half a daily range on ordinary volume, fade | napkin, 2026-12-30 | 7 of 20 as predicted, median -6.00% after costs |
| ND-002 | stop_sweep | break of the 7-day low or high that closes back on 2x volume, fade | fake dates, 2026-12-30 | loses 0.15-0.29% a trade after costs; the same trade 24 or 48 hours later does better |
| ND-007 | hype | up 30% in a day, short the first break of the 6-hour low | fake dates, 2026-12-30 | loses 0.9-1.6% a trade after costs; both fake dates do better |
