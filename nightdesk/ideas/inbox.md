# Inbox: 12 cards written 2026-12-30, before any test. All handled, see scores.md

Cards ND-001 to ND-009 are the CARD text in `nightdesk/strategies/nd001.py` to `nd009.py`.

**ND-010 Leaving before the funding payment** (family funding_time)
Behavior: when funding is extreme, longs sell in the last hour before the payment. Why: they avoid the fee. Trigger: predicted funding above 0.1% one hour before settlement; short, cover at settlement. Window: 1 hour. Disproof: no dip before expensive settlements. Data: we only store the SETTLED rate, not the prediction visible an hour earlier. The typical one-hour move is about 0.4%, normal cost 0.2%.

**ND-011 Drift before Fed decisions** (family macro)
Behavior: price rises in the 24 hours before a Fed decision. Why: cautious holders sold earlier and buy back. Trigger: 24 hours before each scheduled decision; buy Bitcoin. Window: 24 hours. Disproof: the day before is an ordinary day. Data: 8 decisions a year, so about 24 in the research period. The gates require 120 trades.

**ND-012 Selling around token unlocks** (family unlock)
Behavior: price falls into large unlocks. Why: early investors receive coins and sell. Trigger: unlock above 2% of supply within 3 days; short. Window: 72 hours. Disproof: no difference from the day before. Data: MISSING. We have no verified unlock calendar with the dates on which unlocks became public.
