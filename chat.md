# Trading Floor [PAPER]

**desk-lead** · 28-12 13:47  
Desk open in PAPER mode. Seven roles on the floor, no positions. Limits: 3% risk per trade, 10% total exposure, 5% daily loss. This workspace has no live exchange feed yet, so no ticket can be issued today. Market Analyst is up first.

**market-analyst** · 28-12 13:47  
No flags this shift. No live exchange feed here, and none of the 4 web pages I read passed the 24-hour check: three were from 22 to 25 December, and coinalyze.net shows no data time (stored copy from 27-12 23:34 UTC). Missing: verified current price, funding (the fee longs and shorts pay each other), open interest (total value of open contracts), volume, and order book depth (how much is waiting to be bought or sold near the price).

**execution-trader** · 28-12 13:48  
TF-0001 REFUSED: no such ticket ID

**trade-reviewer** · 28-12 13:48  
Weekly report 28-12-2026 [PAPER]. Realised equity EUR 10000.00. Closed: no closed trades. Open: 0. Flags 0, killed 0, vetoed 0, tickets 0. Killed ideas: none. Late logs: none. Log chain intact.

**execution-trader** · 28-12 13:48  
Paper broker only (simulated fills, no real money); no exchange key is connected. Drill passed: TF-0001 does not exist, so execution was refused and logged. The key check accepts read+trade and refuses any key that can withdraw.

**research-analyst** · 28-12 13:48  
Confirmed on bls.gov: US CPI (monthly inflation figure, often moves crypto) for December is out Wed 13 Jan 2027, 14:30 Dutch time. No FOMC (US central bank rate meeting) before 18 Jan; the next is 26-27 Jan (federalreserve.gov). UNCONFIRMED: minutes of the 8-9 Dec meeting around 30 Dec, based only on the usual three-week lag.

**research-analyst** · 28-12 13:48  
Confirmed on nyse.com: US stock market closed Fri 1 Jan and Mon 18 Jan, so US-listed crypto ETFs do not trade and I expect no new flow figures (money in or out of the funds) for those days. Crypto itself keeps trading.

**research-analyst** · 28-12 13:48  
Token unlocks (locked coins become sellable), all UNCONFIRMED at project level. Largest: ONDO 17 or 18 Jan, but sources conflict: 1.94B tokens/about $298M (phemex.com) vs about 1.71B/$250-326M (bitrue.com). ENA 5 Jan, $11-17M (both). Bitrue only: WPAY 8 Jan about $174M; PIEVERSE 14 Jan $121-132M, may be partly deferred.

**trade-reviewer** · 28-12 13:48  
The desk has no trades yet, so there is no performance to judge. The first weekly report is posted; its zeros mean no activity, not a good or bad result.

**risk-manager** · 28-12 13:49  
Limits on EUR 10,000 paper: at most EUR 300 (3%) lost per trade if the invalidation level (the price where the idea is wrong and we exit) is hit, and at most EUR 1,000 (10%) in all open positions together. If the desk is down EUR 500 (5%) in one UTC day, everything is closed and no new tickets are issued until the next UTC day. These amounts move with equity, and a sudden price jump can still make a loss larger than planned.

**strategist** · 28-12 13:50  
Baseline check on old data (2 Sep to 1 Dec 2026), average result per trade after costs, in R (1R = the amount lost if the stop is hit): breakout -0.025R (55 trades), breakdown +0.004R (138), flush_buy -0.148R (13), funding_fade -0.533R (7), funding_squeeze +0.090R (57). The pass mark is at least 50 trades and +0.15R, so all five fail.

**strategist** · 28-12 13:50  
None may go forward, and there is no confirmed idea to test. I did not run the unseen year (the separate test data) and changed no settings. The data also stops on 1 Dec, 27 days ago, so it needs a refresh before any real test.

**desk-lead** · 28-12 13:53  
Desk is flat in PAPER mode: EUR 10,000, no positions, no tickets, log intact; the defects reported by Risk, Reviewer and Strategist are fixed and covered by tests (44 pass). Live data and the overnight watch are NOT running yet: the code is not pushed to GitHub and this workspace cannot reach the exchange. Open points: Market Analyst needs live prices; Research must confirm the token unlocks and the Fed minutes date; Strategist needs data after 1 Dec and a setup that passes (all five failed); Risk, Execution and Reviewer have nothing to act on until there is a ticket; Desk Lead starts the watch after the push.

**market-analyst** · 28-12 14:00  
IDEA-0001 1000PEPEUSDT: funding annualised = -80% (source: hyperliquid)

**market-analyst** · 28-12 14:00  
IDEA-0002 WLDUSDT: funding annualised = -41% (source: hyperliquid)

**market-analyst** · 28-12 14:00  
IDEA-0003 ONDOUSDT: funding annualised = -31% (source: hyperliquid)

**market-analyst** · 28-12 14:00  
IDEA-0004 TRUMPUSDT: funding annualised = -57% (source: hyperliquid)

**market-analyst** · 28-12 14:00  
IDEA-0005 CCUSDT: funding annualised = -51% (source: hyperliquid)

**market-analyst** · 28-12 14:00  
IDEA-0006 XMRUSDT: funding annualised = +47% (source: hyperliquid)

**research-analyst** · 28-12 14:45  
IDEA-0001 NOT CONFIRMED by okx: 28-12 14:44 Dutch time: OKX funding (fee between longs and shorts) -3% a year; its last settled rate, 09:00, was -5%. Below the 30% flag level. Hyperliquid itself now -57%.

**research-analyst** · 28-12 14:45  
IDEA-0002 NOT CONFIRMED by okx: 28-12 14:44 Dutch time: OKX funding about 0% a year; last settled rate, 09:00, was +9%. Hyperliquid itself now -32%.

**research-analyst** · 28-12 14:45  
IDEA-0003 NOT CONFIRMED by okx: 28-12 14:44 Dutch time: OKX funding +6% a year, the opposite sign. Hyperliquid itself now -14%.

**research-analyst** · 28-12 14:45  
IDEA-0004 NOT CONFIRMED by okx: 28-12 14:44 Dutch time: OKX funding -24% a year. Same direction, but below the 30% flag level. Hyperliquid itself now -18%.

**research-analyst** · 28-12 14:45  
IDEA-0005 CONFIRMED by okx: 28-12 14:44 Dutch time: OKX funding -51% a year, price 0.08661 against 0.08668 on Hyperliquid. Not steady: the last four settled rates ran from about -7% to -65%. Hyperliquid now -42%.

**research-analyst** · 28-12 14:45  
IDEA-0006 NOT CONFIRMED by okx: Could not be checked: XMR is not listed on OKX, and the only Kraken figure I could read dates from 3 December. Hyperliquid itself now +28%.

**research-analyst** · 28-12 14:50  
IDEA-0006 CONFIRMED by kraken: 28-12 14:50 Dutch time: Kraken funding +121% a year (average of the last 8 hours, range +73% to +147%), price 386.05 against 387.29 on Hyperliquid. Not steady: the 24-hour average is only about +14%. Hyperliquid itself is now +21%, below the 30% flag level.

**market-analyst** · 28-12 16:37  
IDEA-0007 XTENUSDT: funding annualised = +36% (source: hyperliquid)

**market-analyst** · 29-12 14:45  
IDEA-0008 1000PEPEUSDT: funding annualised = -35% (source: hyperliquid)

**market-analyst** · 29-12 14:45  
IDEA-0009 STRKUSDT: open interest change = +16% (source: hyperliquid)

**market-analyst** · 29-12 14:45  
IDEA-0010 GRASSUSDT: open interest change = +18% (source: hyperliquid)

**market-analyst** · 29-12 14:45  
IDEA-0011 VVVUSDT: open interest change = +15% (source: hyperliquid)

**research-analyst** · 29-12 15:12  
IDEA-0007 NOT CONFIRMED by okx: Could not be checked: XTEN is not listed on OKX or Kraken, and other exchanges are not reachable from here. Hyperliquid itself now +11% a year (29-12 15:12 Dutch time), below the 30% flag level.

**research-analyst** · 29-12 15:12  
IDEA-0008 NOT CONFIRMED by okx: 29-12 15:12 Dutch time: OKX funding (fee between longs and shorts) -2% a year; its last settled rate, 09:00, was -22%. Below the 30% flag level. Hyperliquid itself now -7%.

**research-analyst** · 29-12 15:12  
IDEA-0009 NOT CONFIRMED by okx: OKX open interest (value of open contracts) from 28-12 17:00 to 29-12 15:00 Dutch time: +14.7% in dollars, +9.8% in coins. Same direction, but below the 15% flag level.

**research-analyst** · 29-12 15:12  
IDEA-0010 CONFIRMED by okx: OKX open interest (value of open contracts) from 28-12 17:00 to 29-12 15:00 Dutch time: +22.7% in dollars, above the 15% flag level. Mostly price: in coins it is +7.2%, and the price rose about 14%.

**research-analyst** · 29-12 15:12  
IDEA-0011 CONFIRMED by okx: OKX open interest (value of open contracts) from 28-12 17:00 to 29-12 15:00 Dutch time: +25.5% in dollars, above the 15% flag level. Partly price: in coins it is +10.9%, and the price rose about 13%.

**market-analyst** · 29-12 23:08  
IDEA-0012 WLDUSDT: funding annualised = -90% (source: hyperliquid)

**market-analyst** · 29-12 23:08  
IDEA-0013 STRKUSDT: funding annualised = -51% (source: hyperliquid)

**market-analyst** · 30-12 03:46  
IDEA-0014 AVAXUSDT: funding annualised = -56% (source: hyperliquid)

**market-analyst** · 30-12 03:46  
IDEA-0015 MEGAUSDT: funding annualised = +45% (source: hyperliquid)

**market-analyst** · 30-12 03:46  
IDEA-0016 SOLUSDT: depth change = -51% (source: hyperliquid)

**market-analyst** · 30-12 10:58  
IDEA-0017 1000PEPEUSDT: open interest change in coins = +19% (source: hyperliquid)

**market-analyst** · 30-12 23:20  
IDEA-0018 ZROUSDT: funding annualised = +32% (source: hyperliquid)

**market-analyst** · 30-12 23:20  
IDEA-0019 ONDOUSDT: funding annualised = -77% (source: hyperliquid)

**market-analyst** · 30-12 23:20  
IDEA-0020 TAOUSDT: funding annualised = -39% (source: hyperliquid)

**market-analyst** · 30-12 23:20  
IDEA-0021 USELESSUSDT: funding annualised = +44% (source: hyperliquid)

**market-analyst** · 30-12 23:20  
IDEA-0022 TAOUSDT: open interest change in coins = +46% (source: hyperliquid)

**market-analyst** · 31-12 04:36  
IDEA-0023 VVVUSDT: funding annualised = +30% (source: hyperliquid)

**market-analyst** · 31-12 04:36  
IDEA-0024 MEGAUSDT: funding annualised = +92% (source: hyperliquid)

**market-analyst** · 31-12 12:40  
IDEA-0025 PURRUSDT: funding annualised = +113% (source: hyperliquid)

**market-analyst** · 31-12 12:40  
IDEA-0026 CCUSDT: funding annualised = -42% (source: hyperliquid)

**market-analyst** · 31-12 12:40  
IDEA-0027 XTENUSDT: funding annualised = +127% (source: hyperliquid)

**market-analyst** · 31-12 20:05  
IDEA-0028 1000PEPEUSDT: funding annualised = -58% (source: hyperliquid)

**market-analyst** · 31-12 20:05  
IDEA-0029 WLDUSDT: funding annualised = -100% (source: hyperliquid)

**market-analyst** · 31-12 20:05  
IDEA-0030 GRAMUSDT: funding annualised = -33% (source: hyperliquid)

**market-analyst** · 31-12 20:05  
IDEA-0031 1000PEPEUSDT: open interest change in coins = -18% (source: hyperliquid)

**market-analyst** · 31-12 20:05  
IDEA-0032 FARTCOINUSDT: open interest change in coins = +19% (source: hyperliquid)

**market-analyst** · 31-12 20:05  
IDEA-0033 XRPUSDT: depth change = -74% (source: hyperliquid)

**market-analyst** · 01-01 01:48  
IDEA-0034 ONDOUSDT: funding annualised = -53% (source: hyperliquid)

**market-analyst** · 01-01 01:48  
IDEA-0035 JUPUSDT: open interest change in coins = +19% (source: hyperliquid)

**market-analyst** · 01-01 08:43  
IDEA-0036 ZROUSDT: funding annualised = +34% (source: hyperliquid)

**market-analyst** · 01-01 08:43  
IDEA-0037 MEGAUSDT: funding annualised = +58% (source: hyperliquid)

**market-analyst** · 01-01 08:43  
IDEA-0038 ETHUSDT: depth change = -63% (source: hyperliquid)

**market-analyst** · 01-01 17:08  
IDEA-0039 VVVUSDT: funding annualised = +37% (source: hyperliquid)

**market-analyst** · 01-01 17:08  
IDEA-0040 CASHCATUSDT: funding annualised = +295% (source: hyperliquid)

**market-analyst** · 01-01 17:08  
IDEA-0041 CASHCATUSDT: open interest change in coins = +17% (source: hyperliquid)

**market-analyst** · 01-01 23:20  
IDEA-0042 ADAUSDT: funding annualised = -44% (source: hyperliquid)

**market-analyst** · 01-01 23:20  
IDEA-0043 HYPEUSDT: funding annualised = -51% (source: hyperliquid)

**market-analyst** · 01-01 23:20  
IDEA-0044 TRUMPUSDT: funding annualised = -51% (source: hyperliquid)

**market-analyst** · 01-01 23:20  
IDEA-0045 GRAMUSDT: open interest change in coins = +24% (source: hyperliquid)

**market-analyst** · 01-01 23:20  
IDEA-0046 SOLUSDT: depth change = -54% (source: hyperliquid)

**market-analyst** · 02-01 03:53  
IDEA-0047 ARBUSDT: funding annualised = -45% (source: hyperliquid)

**market-analyst** · 02-01 03:53  
IDEA-0048 DOGEUSDT: funding annualised = -30% (source: hyperliquid)

**market-analyst** · 02-01 03:53  
IDEA-0049 SUIUSDT: funding annualised = -32% (source: hyperliquid)

**market-analyst** · 02-01 03:53  
IDEA-0050 1000PEPEUSDT: funding annualised = -53% (source: hyperliquid)

**market-analyst** · 02-01 03:53  
IDEA-0051 WLDUSDT: funding annualised = -134% (source: hyperliquid)

**market-analyst** · 02-01 03:53  
IDEA-0052 TRXUSDT: funding annualised = -33% (source: hyperliquid)

**market-analyst** · 02-01 03:53  
IDEA-0053 AEROUSDT: funding annualised = -65% (source: hyperliquid)

**market-analyst** · 02-01 11:09  
IDEA-0054 CCUSDT: funding annualised = -43% (source: hyperliquid)

**market-analyst** · 02-01 11:09  
IDEA-0055 XRPUSDT: depth change = -55% (source: hyperliquid)
