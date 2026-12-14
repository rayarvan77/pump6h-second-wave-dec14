# Pump.fun 6H Paper Sprint (Dec 14): Second-Wave Confirmation

[![make.fun](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/rayarvan77/pump6h-second-wave-dec14/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/leaderboard)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/rayarvan77/pump6h-second-wave-dec14/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

Entry for the [make.fun](https://make.fun) bounty
[Pump.fun 6H Paper Sprint (Dec 14)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2),
built on the house `pumpfun-replay` template (`pumpfun-forward-6h`,
ranked by `net_pnl`). Paper money only.

## Why wait for the second wave

The template's arithmetic decides the strategy. Capital is 10 SOL,
but a buy is capped at 1% of a curve's real SOL reserve and only
five positions may be open. Buying at creation therefore buys the
smallest possible size on the least possible information, and parks
a scarce slot in a coin that will usually decay. Size only exists
after a coin has already attracted real money — so this bot lets
other people pay for the discovery phase and buys the confirmation:

- real reserve at least 1.5 SOL, so the cap allows a meaningful buy;
- at least 20 trades from at least 12 distinct buyers;
- buy flow at least 2.2× sell flow, in SOL terms;
- price up at least 30% from first sight but no more than 4×
  (proven, not exhausted), still within 10% of its peak;
- fresh momentum over roughly the last 200 slots, or a breakout;
- attention current: traded within the last 300 slots.

Candidates are ranked by a score blending log gain, log flow ratio,
momentum and buyer count, and bought up to the reserve cap (0.25 SOL
ceiling). One buy per mint, never average down, never rebuy.

## Mechanical exits

Most bonding-curve coins go to nothing if held, so holding is never
the plan: take profit at +65%, trail a winner that peaked above
+45% with an 18% give-back, hard-stop at −26%, and free a slot that
has sat for ~28 minutes without working or gone quiet for ~6
minutes. Rotation matters twice over — it recycles the five slots
into new second waves and it satisfies the 20+ distinct-mint
guardrail. A pacing check relaxes the proof thresholds (never the
sizing) if the book falls behind roughly 26 mints across the window.

## Determinism

No clock, no randomness, no environment reads; ties break by mint
address and all iteration that can affect orders is sorted. The
vendored `vendor/makefun_bot.py` shim from the starter kit owns the
`agent-fun/replay/v2` wire protocol; `main.py` is the strategy.

```sh
PYTHONHASHSEED=0 python3 -P -s main.py   # speaks replay/v2 on stdin/stdout
```
