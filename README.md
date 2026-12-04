# Undervisited Radar

Ranks the eligible Roblox games (under 25,000 visits) most likely to pass
100,000 visits within 30 days after the snapshot, likeliest first.

## How it works

- **Robust growth fit:** each game's 14 daily visit counts are fit with a
  log-linear trend that iteratively trims one-day spikes and their decay
  tails, giving a sustained growth rate and a current level. The level is
  projected 30 days forward and compared with the visits still needed to
  reach 100,000.
- **Staying power:** the projection is scaled by the favorites/visits ratio
  and the average session length — games nobody favorites or sticks with
  stall even when they look fast.
- **Spike guard:** if the last five days trend sharply down (a spike
  fading), the fitted growth rate is capped by that recent trend.
- **New launches** (fewer than 5 nonzero days) get a week-type prior growth
  rate instead of their noisy few-day ramp, and only fill slots reserved
  for them after the established growers.
- **Week type:** the median growth slope of the established (ineligible)
  games reveals the week — about -0.025 (nothing breaks out), -0.01
  (quiet), 0 (normal), +0.025 (viral). A no-breakout week gets an empty
  list; pick counts follow the expected breakout counts (2 / 5 / 10).

## Run

```sh
python3 main.py            # reads $MAKEFUN_INPUT_DIR/*.in (default /input),
                           # writes $MAKEFUN_OUTPUT_DIR/<id>.out (default /output)
```

Python 3.13, standard library only, deterministic, no network. Each case
runs in well under a second.
