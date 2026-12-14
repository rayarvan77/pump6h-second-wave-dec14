"""Pump.fun 6H Paper Sprint (Dec 14): second-wave confirmation bot.

Thesis, from the template's own arithmetic: capital is 10 SOL but a
buy is capped at 1% of a curve's real SOL reserve, so size only
exists after a coin has already attracted real money. Buying at
creation buys the smallest size on the least information. This bot
waits for the second wave instead -- a coin must prove attention
(many trades, many distinct buyers, buy flow dominating sell flow,
price up but not exhausted, still near its peak) before it earns
one of only five position slots.

Exits are mechanical because most bonding-curve coins decay to
nothing if held: take profit into strength, trail a real winner,
cut losers fast, and free stale slots so the book keeps rotating
(the guardrail wants 20+ distinct mints in six hours). One buy per
mint, never average down, never rebuy a sold coin. Deterministic:
no clock, no randomness, ties broken by mint address.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
STAKE_MAX = SOL // 4            # 0.25 SOL ceiling; the 1% reserve cap usually binds first
BUY_SLIPPAGE_BPS = 900
SELL_SLIPPAGE_BPS = 2000        # exiting matters more than the last tick

stats = {}      # mint -> observation record, built only from batches seen
bought = set()  # every mint ever bought (one shot per coin)
held_since = {}  # mint -> slot first seen in positions
peak_mult = {}  # mint -> best value/cost multiple seen while held
t0 = None       # slot of the first batch: the window's local clock
batches = 0


def price(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def observe(state, batch):
    """Fold this batch's trade flow into per-mint records."""
    for e in batch["events"]:
        mint = e["mint"]
        rec = stats.get(mint)
        if rec is None:
            rec = stats[mint] = {
                "first_slot": batch["slot"], "first_price": 0.0, "peak": 0.0,
                "buys": 0, "sells": 0, "buy_sol": 0, "sell_sol": 0,
                "users": set(), "last_trade": batch["slot"], "hist": [],
            }
        p = price(state.curves.get(mint))
        if p > 0:
            if rec["first_price"] == 0.0:
                rec["first_price"] = p
            rec["peak"] = max(rec["peak"], p)
            hist = rec["hist"]
            if not hist or batch["slot"] - hist[-1][0] >= 25:
                hist.append((batch["slot"], p))
                del hist[:-48]
        if e["event"] == "TradeEvent":
            rec["last_trade"] = batch["slot"]
            rec["users"].add(e["user"])
            if e["is_buy"]:
                rec["buys"] += 1
                rec["buy_sol"] += int(e["sol_amount"])
            else:
                rec["sells"] += 1
                rec["sell_sol"] += int(e["sol_amount"])


def momentum(rec, slot, p):
    """Price versus roughly 200 slots ago (about 80 seconds)."""
    old = None
    for s, hp in rec["hist"]:
        if s <= slot - 200:
            old = hp
        else:
            break
    return p / old if old else 1.0


def exits(state, slot, order_cap):
    """Mechanical sells: profit, trailing stop, hard stop, stale slot."""
    orders = []
    pending_sell = {p.order["mint"] for p in state.pending.values()
                    if p.order["side"] == "sell"}
    for mint in sorted(state.positions):
        if len(orders) >= order_cap:
            break
        holding = state.positions[mint]
        curve = state.curves.get(mint)
        held_since.setdefault(mint, slot)
        if mint in pending_sell or curve is None or curve.complete:
            continue
        if holding.cost_lamports <= 0 or holding.token_amount <= 0:
            continue
        value = holding.token_amount * price(curve)
        mult = value / holding.cost_lamports
        peak_mult[mint] = max(peak_mult.get(mint, mult), mult)
        age = slot - held_since[mint]
        rec = stats.get(mint)
        quiet = slot - rec["last_trade"] if rec else 0
        sell = (
            mult >= 1.65                                   # bank a strong move
            or (peak_mult[mint] >= 1.45 and mult <= peak_mult[mint] * 0.82)
            or mult <= 0.74                                # hard stop, fees included
            or (age > 4200 and mult < 1.12)                # ~28 min, not working
            or (age > 900 and quiet > 900)                 # attention has left
        )
        if sell:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": SELL_SLIPPAGE_BPS})
    for mint in list(held_since):
        if mint not in state.positions:
            held_since.pop(mint, None)
            peak_mult.pop(mint, None)
    return orders


def entries(state, slot, slots_free, order_cap, free_cash):
    """Rank second-wave candidates and buy the best the caps allow."""
    if slots_free <= 0 or order_cap <= 0:
        return []
    elapsed = slot - t0
    # Pace guardrail: aim for ~26 distinct mints across the window;
    # falling behind schedule relaxes proof thresholds, never sizing.
    expected = 26 * min(1.0, elapsed / 45000)
    behind = expected - len(bought)
    if behind > 8 or (elapsed > 40000 and len(bought) < 22):
        min_reserve, min_trades, min_users, min_flow, min_gain = SOL * 4 // 5, 10, 7, 1.35, 1.10
    elif behind > 4:
        min_reserve, min_trades, min_users, min_flow, min_gain = SOL * 6 // 5, 14, 9, 1.7, 1.20
    else:
        min_reserve, min_trades, min_users, min_flow, min_gain = SOL * 3 // 2, 20, 12, 2.2, 1.30
    ranked = []
    for mint, rec in stats.items():
        if mint in bought or mint in state.positions:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        if curve.real_quote_reserves < min_reserve:
            continue
        if curve.trades < min_trades or len(rec["users"]) < min_users:
            continue
        if rec["buy_sol"] < min_flow * max(1, rec["sell_sol"]):
            continue
        p = price(curve)
        if p <= 0 or rec["first_price"] <= 0:
            continue
        gain = p / rec["first_price"]
        if gain < min_gain or gain > 4.0:      # proven, not exhausted
            continue
        if p < 0.90 * rec["peak"]:             # not already dumping
            continue
        mom = momentum(rec, slot, p)
        if mom < 1.03 and p < 0.995 * rec["peak"]:
            continue                            # needs fresh push or a breakout
        if slot - rec["last_trade"] > 300:     # attention must be current
            continue
        flow = rec["buy_sol"] / max(1, rec["sell_sol"])
        score = (math.log(gain) + 0.45 * math.log(flow)
                 + 0.30 * math.log(mom) + 0.02 * math.log(len(rec["users"])))
        ranked.append((-score, mint))
    ranked.sort()
    orders, tx = [], state.tx_fee_lamports()
    for neg_score, mint in ranked:
        if len(orders) >= min(slots_free, order_cap):
            break
        cap = state.max_buy_lamports(mint)
        stake = min(cap, STAKE_MAX, SOL // 8 + int(-neg_score * SOL // 25))
        if stake < SOL // 100:                  # below the round-trip minimum
            continue
        if free_cash < stake + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": stake,
                       "max_slippage_bps": BUY_SLIPPAGE_BPS})
        bought.add(mint)
        free_cash -= stake + tx
    return orders


def on_batch(state, batch):
    global t0, batches
    if t0 is None:
        t0 = batch["slot"]
    batches += 1
    observe(state, batch)
    if batches % 500 == 0:  # forget dead coins so memory stays bounded
        for mint in [m for m, r in stats.items()
                     if batch["slot"] - r["last_trade"] > 8000
                     and m not in state.positions and m not in bought]:
            del stats[mint]
    caps = state.hello["caps"]
    orders = exits(state, batch["slot"], caps["max_orders_per_batch"])
    slots_free = caps["max_open_positions"] - state.committed_position_count()
    orders += entries(state, batch["slot"], slots_free,
                      caps["max_orders_per_batch"] - len(orders),
                      state.free_cash_lamports())
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
