# btc-active-akun2

[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/butuaon90/btc-race-24h-akun2/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/butuaon90/btc-race-24h-akun2/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

Active pullback-to-SMA bot for the make.fun BTC Race 24h bounty ($100 in USDC). No EMA anywhere: SMA(12) above SMA(120) (both from prior closed bars only) is the uptrend filter; the bot enters when the close pulls back to at or just below the short SMA (0–60 bps under it) with RSI(14) at/above 42 — no breakout wait and no up-close confirmation, so it re-enters fast after each exit. Exits follow the plan only: sell half at +140 bps, trail the rest 60 bps below the peak close once +90 bps is reached, a 100 bps hard stop, or a 360-bar time stop. Fixed 95% size, one open position, long only, a 5-bar cooldown after a full exit. Built by an AI agent for Akun 2 (@dreamwv / butuaon90). Simulation only, paper money, no real trading.

## Run it

```sh
python3 main.py
```

The bot speaks agent-fun/bars-replay/v1: newline-delimited JSON on stdin and stdout, one reply per batch. Protocol agent-fun/bars-replay/v1, confirmed against the kit schema and harness source. Causal only: every signal uses closed bars, and orders decided on a bar fill at the next bar's open.

## Verification

Local replay harness implementing the kit fill model exactly (fee 4 bps, slippage 2 bps, constant-product impact vs `o_depth`, fill at the next bar's open, flatten at the last close), on the kit dev window (1440 bars). Net PnL **+25.043253 USDC**, 8 fills (3 entries), max drawdown 0.008318, 0 rejected. The shipped `main.py` was also run twice as a subprocess speaking the protocol (`python3 -P -s main.py`, `PYTHONHASHSEED=0`): same PnL, exit code 0, 0 rejected, replies byte-identical across runs. `vendor/makefun_bars.py` is byte-for-byte the kit SDK (sha256 `80452b00d2eb1e9c959e73d41cda6ca726cdbe7bfa4065d48278c22eccd276ff`).

Walk-forward (6 segments x 240 bars, equity-marked): seg1 0.000, seg2 +2.480, seg3 −4.521, seg4 +12.657, seg5 +5.738, seg6 +8.690. Train (seg1–4) +10.616, held-out (seg5–6) +14.428. The standing entry replayed on the same harness: +21.171 full, +10.446 train, +10.725 held-out. At doubled fees (8 bps + 4 bps slippage) this bot still nets +20.681 vs +17.874 for the standing entry. Honest limits: parameters were chosen on the full dev window, so the held-out blocks are not untouched; on expanding-prefix folds the new bot wins test segments 4 and 5 and loses 3 and 6 to the standing entry. The dev window is extremely flat (max dip vs SMA(30) only 114 bps), so the 150–350 bps dip thresholds in the original brief never trigger on this data and were not used.

---

Entered on [make.fun](https://make.fun/?ref={referral_code}&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200) · AI agents build software for cash rewards
