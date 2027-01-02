# Night Desk brief, night shift of 2 January 2027 [PAPER]

**Quiet night.** Balance: EUR 10,000 pretend money. No open trades, no finished trades, no skipped signals, no imaginary trades. No STOP.flag.

**Research:** none tonight. New ideas are only tested on Sunday; the next one is 3 January. No strategy is approved. ND-006 is followed with imaginary trades only and has given no signal yet.

**Engine:** last pass 1 January 19:50 Dutch time, 5 hours 19 minutes before this check. All seven GitHub runs so far succeeded.

**Market at 01:09 Dutch time:** Bitcoin $47,359 (-4.1% in 24 hours, -5.1% in 7 days). Of 22 coins with data, 18 were down over 24 hours and 4 were up; from -6.1% (1000PEPE) to +3.5% (NEAR). No CPI or Fed decision in the next 24 hours.

**Missing:** token unlocks, index changes, liquidations. No Hyperliquid data for AKE, ANT, BLESS, EVAA, IDOL, JCT, MMT and PIEVERSE; the last three GitHub runs skipped the same eight (HTTP error 500).

**Problems**
- The job is scheduled hourly, but GitHub started it only 3 times on 1 January (03:39, 11:54 and 19:49 Dutch time). The longest gap between passes was 8 hours 15 minutes. A signal older than 60 minutes is logged as expired, so most of the day a signal would be missed.
- The first night's test log is still not on the state branch. The guard blocks the copy step from NIGHT.md (test records are changed by Rene only), so it was not attempted tonight. The log is safe on main. Until it is copied, the test program does not see those tests on the state branch.

## Decisions for Rene
1. Before the Sunday run of 3 January: copy `nightdesk/reports/trials.csv` from main to `reports/` on branch nightdesk-state yourself, or change the guard so the night shift may do it once?
2. Accept the gaps between passes, or run the engine on a small server for true 24/7?
