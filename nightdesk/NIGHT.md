# Night shift (PAPER only)

Setup: clone `main`, branch `data` and branch `nightdesk-state` (each `--depth 1`). `export TF_DATA=<data clone> ND_STATE=<state clone>`. Copy `nightdesk/reports/trials.csv`, `holdout_ledger.json` and `winners.csv` into the state's `reports/` if missing there. If `STOP.flag` exists: no research, only report it.

Every night
1. `python -m nightdesk.engine.paper_engine status`, then read new rows in `reports/paper_trades.csv`, `skipped.csv` and `risk.log`.
2. `python -m nightdesk.data.scan`.

Only in the run that starts on a Sunday, Dutch time
3. As `.claude/agents/nd-researcher.md`: exactly 3 new cards, each citing a graveyard or log entry. Fix the rules in `strategies/ndNNN.py` before any test. At most 3 settings.
4. As `.claude/agents/nd-redteam.md`, in a fresh context: score blind. Lower total counts, below 9 dies.
5. `python -m nightdesk.backtest.backtest napkin ID`, then `twins`, then `gates`. The program refuses skipped steps. Never change a rule after a result. Failures go to `ideas/graveyard.md` with the numbers.
6. Too rare but otherwise good: `ideas/watch.json`.

Always
7. Overwrite `reports/brief.md`: what happened, what died and why, at most 3 decisions for Rene. Numbers only from files. Then run the tests and save both branches.
Never approve, never touch `risk/`, `hooks/` or STOP.flag, never use real money.
