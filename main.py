#!/usr/bin/env python3
"""BTC Race 24h - Akun 2 (@dreamwv / butuaon90).

Active pullback-to-SMA bot, causal only. Trend filter: SMA(12) above
SMA(120), both from prior closed bars only. Entry: the close pulls back
to at or just below the short SMA (0-60 bps under it) with RSI(14) at
or above 42 -- no breakout wait, no pullback-to-level wait, no up-close
confirmation; the pullback itself plus the trend filter is the signal.
Fixed 95% size, one open position, long only. Exits follow the plan
only: sell half at +140 bps, trail the rest 60 bps below the peak close
once +90 bps is reached, a 100 bps hard stop, or a 360-bar time stop.
A 5-bar cooldown after a full exit, then fast re-entry on the next
pullback. No EMA anywhere; every signal uses closed bars, and orders
decided on a bar fill at the next bar's open.

Stdlib only. No network, no clock, no files, no randomness. The shim
(vendor/makefun_bars.py, byte-for-byte kit SDK) owns the wire.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
SLIPPAGE_BPS = 300

PARAMS = {
    "sma_fast": 12,
    "sma_slow": 120,
    "pull_min_bps": 0,
    "pull_max_bps": 60,
    "confirm_bars": 0,
    "rsi_min": 42,
    "size_frac": 0.95,
    "partial_frac": 0.5,
    "tp1_bps": 140,
    "trail_arm_bps": 90,
    "trail_bps": 60,
    "stop_bps": 100,
    "max_hold": 360,
    "cooldown": 5,
}


class Strategy:
    def __init__(self, params=None):
        p = dict(PARAMS)
        if params:
            p.update(params)
        self.p = p
        self.closes = []
        self.qty_tracked = 0
        self.avg_entry = None
        self.peak = None
        self.hold_bars = 0
        self.cool = 0
        self.was_holding = False
        self.partial_done = False
        self.confirm_streak = 0
        self.prev_close = None
        self.n_changes = 0
        self.gain_sum = 0.0
        self.loss_sum = 0.0
        self.avg_gain = None
        self.avg_loss = None
        self.rsi = None

    def _apply_fills(self, batch):
        for fill in batch.get("fills") or []:
            if not isinstance(fill, dict):
                continue
            if fill.get("status") != "filled":
                continue
            price = float(int(fill["price"]))
            q = int(fill["qty"])
            if fill.get("side") == "buy":
                if self.qty_tracked <= 0 or self.avg_entry is None:
                    self.avg_entry = price
                else:
                    self.avg_entry = (self.avg_entry * self.qty_tracked + price * q) / (self.qty_tracked + q)
                self.qty_tracked += q
                self.peak = price
                self.hold_bars = 0
            elif fill.get("side") == "sell":
                self.qty_tracked = max(0, self.qty_tracked - q)
                if self.qty_tracked == 0:
                    self.avg_entry = None
                    self.peak = None
                    self.hold_bars = 0
                    self.partial_done = False
                    if self.was_holding:
                        self.cool = self.p["cooldown"]

    def _update_indicators(self, close):
        if self.prev_close is not None:
            ch = close - self.prev_close
            gain = ch if ch > 0 else 0.0
            loss = -ch if ch < 0 else 0.0
            self.n_changes += 1
            if self.n_changes <= 14:
                self.gain_sum += gain
                self.loss_sum += loss
                if self.n_changes == 14:
                    self.avg_gain = self.gain_sum / 14.0
                    self.avg_loss = self.loss_sum / 14.0
            else:
                self.avg_gain = (self.avg_gain * 13.0 + gain) / 14.0
                self.avg_loss = (self.avg_loss * 13.0 + loss) / 14.0
            if self.avg_gain is not None:
                if self.avg_loss == 0:
                    self.rsi = 100.0 if self.avg_gain > 0 else 50.0
                else:
                    rs = self.avg_gain / self.avg_loss
                    self.rsi = 100.0 - 100.0 / (1.0 + rs)
        self.prev_close = close

    def on_batch(self, state, batch):
        bars = batch.get("bars") or []
        bar = None
        for cand in bars:
            if isinstance(cand, dict) and cand.get("symbol") == SYMBOL:
                bar = cand
                break
        if bar is None:
            return []
        close = float(int(bar["c"]))
        prev_close = self.closes[-1] if self.closes else None
        self.was_holding = self.qty_tracked > 0
        self._apply_fills(batch)
        self._update_indicators(close)
        self.closes.append(close)
        if self.cool > 0:
            self.cool -= 1
        if state.warming_up:
            return []
        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0
        cash = state.cash
        p = self.p

        if qty > 0:
            self.hold_bars += 1
            if self.peak is None or close > self.peak:
                self.peak = close
            entry = self.avg_entry if self.avg_entry else close
            gain_bps = (close / entry - 1.0) * 10000.0
            if gain_bps <= -p["stop_bps"] or self.hold_bars >= p["max_hold"]:
                return [{"side": "sell", "symbol": SYMBOL, "qty": int(qty),
                         "max_slippage_bps": SLIPPAGE_BPS}]
            if not self.partial_done and gain_bps >= p["tp1_bps"]:
                self.partial_done = True
                q2 = int(qty * p["partial_frac"])
                if q2 <= 0 or q2 >= qty:
                    return [{"side": "sell", "symbol": SYMBOL, "qty": int(qty),
                             "max_slippage_bps": SLIPPAGE_BPS}]
                return [{"side": "sell", "symbol": SYMBOL, "qty": q2,
                         "max_slippage_bps": SLIPPAGE_BPS}]
            if (self.peak is not None and gain_bps >= p["trail_arm_bps"]
                    and close <= self.peak * (1.0 - p["trail_bps"] / 10000.0)):
                return [{"side": "sell", "symbol": SYMBOL, "qty": int(qty),
                         "max_slippage_bps": SLIPPAGE_BPS}]
            return []

        # Flat: pullback to the short SMA inside an uptrend.
        if self.cool > 0 or cash < 10_000_000:
            self.confirm_streak = 0
            return []
        if len(self.closes) < p["sma_slow"] + 1:
            return []
        sma_fast = sum(self.closes[-p["sma_fast"] - 1:-1]) / p["sma_fast"]
        sma_slow = sum(self.closes[-p["sma_slow"] - 1:-1]) / p["sma_slow"]
        if sma_fast <= sma_slow:
            self.confirm_streak = 0
            return []
        dip_bps = (sma_fast - close) / sma_fast * 10000.0
        if dip_bps < p["pull_min_bps"] or dip_bps > p["pull_max_bps"]:
            self.confirm_streak = 0
            return []
        if self.rsi is None or self.rsi < p["rsi_min"]:
            self.confirm_streak = 0
            return []
        if p["confirm_bars"] > 0:
            if prev_close is not None and close > prev_close:
                self.confirm_streak += 1
            else:
                self.confirm_streak = 0
            if self.confirm_streak < p["confirm_bars"]:
                return []
        self.confirm_streak = 0
        return [{"side": "buy", "symbol": SYMBOL,
                 "notional_quote_units": int(cash * p["size_frac"]),
                 "max_slippage_bps": SLIPPAGE_BPS}]


def main():
    makefun_bars.run(Strategy().on_batch)


if __name__ == "__main__":
    main()
