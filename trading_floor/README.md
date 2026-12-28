# Trading Floor [PAPER]

Seven roles (`.claude/agents/`), one shared thread (`floor.jsonl`, readable copy `chat.md`), limits in `limits.json`.

Flow: flag > second source > fixed rules > 90-day test > unseen year > risk sizing > ticket > your ID > paper fill > log > post-mortem

You type only: `APPROVE TF-0001`, `REJECT TF-0001`, or `RESET KILL SWITCH`.

## Setup in a chat session
    export TF_STATE=<clone of branch floor-state>  TF_DATA=<clone of branch data>
    python -m trading_floor.desk status
Pull `floor-state` before acting and push right after. If the push is rejected, pull again and redo the action.

## Choices worth knowing
- Exposure means position value, so 10% of EUR 10,000 is EUR 1,000 for all positions together. That cap usually binds before the 3% risk limit.
- Pass mark for both tests: at least 50 trades and an average of 0.15R after costs (from playbook.md). 1R is the amount lost if the stop is hit.
- Daily loss resets at 00:00 UTC. The -15% kill switch from playbook.md still applies.
- Tests on data older than 7 days are vetoed. Funding history is monthly, so funding setups only qualify early in the month.
- Paper funding costs are estimated from the rate at the close. Days without published funding charge longs the usual 0.01% per 8 hours and credit shorts nothing.
- The role checks stop mistakes, not a hostile process with write access to the repo.
- A winner that grows past the 10% cap is trimmed back at the next watch.
- Stops are checked against 1-minute candles every 15 minutes or so. A price gap can lose more than the planned risk.
- If one coin has no data, the others are still watched and the thread says so once.
- `check_key` must be wired into any future live connection before a key is used. No such connection exists now.
