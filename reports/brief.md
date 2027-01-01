# Night Desk brief, night shift of 1 January 2027 [PAPER]

**Quiet night.** Balance: EUR 10,000 pretend money. No open trades, no finished trades, no skipped signals, no imaginary trades. No STOP.flag.

**Research:** none tonight. New ideas are only tested on Sunday; the next one is 3 January. No strategy is approved. ND-006 is followed with imaginary trades only and has given no signal yet.

**Engine:** last pass 31 December 22:21 Dutch time, 2 hours 48 minutes before this check. All four GitHub runs so far succeeded.

**Market at 01:09 Dutch time:** Bitcoin $49,372 (-1.2% in 24 hours, +0.4% in 7 days). Of 22 coins with data, 17 were down over 24 hours, 4 were up and BNB was flat; from -13.1% (WLD) to +5.7% (HYPE). No CPI or Fed decision in the next 24 hours.

**Missing:** token unlocks, index changes, liquidations. No Hyperliquid data for AKE, ANT, BLESS, EVAA, IDOL, JCT, MMT and PIEVERSE; the last GitHub run skipped the same eight (HTTP error 500).

**Problems**
- The job is scheduled hourly, but GitHub started it only 3 times on 31 December (07:02, 15:20 and 22:19 Dutch time). The longest gap between passes was 8 hours 19 minutes. A signal older than 60 minutes is logged as expired, so most of the day a signal would be missed.
- The first night's test log is still not on the state branch. The guard refused the copy step from NIGHT.md again, so it was not done. The log is safe on main. Until it is copied, the test program does not see those tests on the state branch.

## Decisions for Rene
1. Before Sunday 3 January: copy `nightdesk/reports/trials.csv` from main to `reports/` on branch nightdesk-state yourself, or change the guard so the night shift may do it once?
2. Accept the gaps between passes, or run the engine on a small server for true 24/7?
