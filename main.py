#!/usr/bin/env python3
"""BTC Race 24h - Akun 2 (@dreamwv / butuaon90).

EMA drift ride, causal only: buy 90% of cash when EMA 8 crosses above
EMA 21, sell half at +2% over the filled entry, and exit the rest on
a 300 bps trailing stop from the peak close. After an exit it may
re-enter on a fresh EMA cross up, after a 20-bar cooldown. One
position, long only, no leverage. Deliberately different from Akun 1:
a crossover entry instead of a return entry, a wider trailing stop,
and a smaller stake, so its action log is its own.

Stdlib only. No network, no clock, no files, no randomness. Prices
are bar closes as integers at the symbol's price_scale, so every
ratio/crossover is scale-free; position and cash come from the shim
state, and the entry price and peak are tracked from filled fills only.

Protocol layer: a thin wrapper over the kit shim vendored at
vendor/makefun_bars.py (byte-for-byte copy of the kit SDK). The shim
owns the wire: it speaks agent-fun/bars-replay/v1, one
{"type": "reply", "seq": ..., "orders": [...]} per batch, and keeps
state (cash, equity, positions, latest closes) current. This file only
decides orders: buy orders carry notional_quote_units, sell orders
carry qty, both with max_slippage_bps, in the shim's order dicts.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

QUOTE = 1_000_000
SYMBOL = "CBBTC"
FAST = 8
SLOW = 21
SIZE_FRAC = 0.9
TRAIL_BPS = 300
TP_BPS = 200
TP_FRAC = 0.5
COOLDOWN = 20
SLIPPAGE_BPS = 300


class EmaDrift:
    def __init__(self):
        self.avg_entry = None
        self.peak = None
        self.cool = 0
        self.partial_done = False
        self.ema_fast = None
        self.ema_slow = None
        self.prev_gap = None

    def _apply_fills(self, state, batch):
        fills = batch.get("fills") or []
        holding = state.positions.get(SYMBOL)
        qty_after = holding.qty if holding is not None else 0
        net = 0
        for fill in fills:
            if not isinstance(fill, dict) or fill.get("status") != "filled":
                continue
            net += int(fill["qty"]) if fill.get("side") == "buy" else -int(fill["qty"])
        qty = qty_after - net
        for fill in fills:
            if not isinstance(fill, dict) or fill.get("status") != "filled":
                continue
            price = float(int(fill["price"]))
            q = int(fill["qty"])
            if fill.get("side") == "buy":
                if qty <= 0 or self.avg_entry is None:
                    self.avg_entry = price
                else:
                    self.avg_entry = (self.avg_entry * qty + price * q) / (qty + q)
                qty += q
            elif fill.get("side") == "sell":
                qty = max(0, qty - q)
                if qty == 0:
                    self.avg_entry = None
                    self.peak = None
                    self.partial_done = False

    def on_batch(self, state, batch):
        bars = batch.get("bars") or []
        bar = None
        for candidate in bars:
            if isinstance(candidate, dict) and candidate.get("symbol") == SYMBOL:
                bar = candidate
                break
        if bar is None:
            return []
        close = float(int(bar["c"]))
        self._apply_fills(state, batch)
        self.ema_fast = close if self.ema_fast is None else close * (2.0 / (FAST + 1.0)) + self.ema_fast * (1.0 - 2.0 / (FAST + 1.0))
        self.ema_slow = close if self.ema_slow is None else close * (2.0 / (SLOW + 1.0)) + self.ema_slow * (1.0 - 2.0 / (SLOW + 1.0))
        gap = self.ema_fast - self.ema_slow
        prev_gap = self.prev_gap
        self.prev_gap = gap
        if self.cool > 0:
            self.cool -= 1
        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0
        cash = state.cash

        if qty > 0:
            if self.peak is None or close > self.peak:
                self.peak = close
            entry = self.avg_entry if self.avg_entry else close
            gain = close / entry - 1.0
            if not self.partial_done and gain >= TP_BPS / 10000.0:
                self.partial_done = True
                return [{"side": "sell", "symbol": SYMBOL,
                         "qty": int(qty * TP_FRAC),
                         "max_slippage_bps": SLIPPAGE_BPS}]
            if close < self.peak * (1.0 - TRAIL_BPS / 10000.0):
                self.cool = COOLDOWN
                return [{"side": "sell", "symbol": SYMBOL, "qty": int(qty),
                         "max_slippage_bps": SLIPPAGE_BPS}]
            return []

        if self.cool > 0 or cash < QUOTE:
            return []
        if state.warming_up:
            return []
        if prev_gap is not None and prev_gap <= 0 and gap > 0:
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": int(cash * SIZE_FRAC),
                     "max_slippage_bps": SLIPPAGE_BPS}]
        return []


def main():
    makefun_bars.run(EmaDrift().on_batch)


if __name__ == "__main__":
    main()
