# Night Desk [PAPER]

A bot that looks for market behavior that repeats, tries to prove it wrong, and only then trades it with pretend money. It stands next to Trading Floor and shares only its data loader. There is no code here that can place a real order.

idea card > score (9 of 12) > 20-event napkin test > fake dates > 3 periods > one look at the hidden 25% > your approval > paper trades

## What runs where
- **Engine** (`engine/paper_engine.py`): plain Python. `once` for a scheduler, `loop` for a computer that stays on.
- **GitHub job** (`.github/workflows/nightdesk.yml`): asks for a run every hour. GitHub started the 15-minute Trading Floor job only 4 to 5 times a day, so expect gaps. A signal older than 60 minutes is logged as expired, never chased. For true 24/7, run `loop` on a small server.
- **Night research** (`NIGHT.md`): the steps Claude follows every night.

## Your buttons
GitHub > Actions > Night Desk (PAPER) > Run workflow: `approve` with an ID, `stop`, `clear-stop`. Claude is blocked from all three by `hooks/guard.py`.

## Limits (`risk/limits.json`)
0.5% per trade, 0.5% per behavior family, 1.5% for all open trades, 4 open trades, no borrowed money. New entries stop after -1% in a day or -2.5% in a week. At -5% from the peak the bot creates STOP.flag. Stops and exits always keep working. These are stricter than Trading Floor's limits and separate from them.

## Where this differs from the guide
- Fake dates for price-triggered ideas are both LATER. A fake date before a price move would already contain that move.
- An idea that cannot reach 120 trades is refused before the hidden data is opened.
- The first night had 12 ideas instead of 4 a day. More tries means more chance of a lucky pass, so every try is in `reports/trials.csv`.
- The entry window is 60 minutes; prices must still be under 60 seconds old.
- The hidden 25% (from 2025-12-22) is not completely fresh: Trading Floor tested five other rules on it. A pass there still has to prove itself on paper.
- Tests use Binance history, paper trades use Hyperliquid prices. Coins not listed on Hyperliquid are skipped.
