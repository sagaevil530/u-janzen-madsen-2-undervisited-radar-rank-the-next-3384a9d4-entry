"""Undervisited Radar: rank the eligible Roblox games most likely to pass
100,000 visits within 30 days after the snapshot.

Method (fitted on the 12 public practice snapshots):
- Robust log-linear fit of each game's daily visits (iteratively trims
  one-day spikes and their decay tails), giving a sustained growth rate and
  a current level; project 30 days forward and compare with the visits
  still needed to reach 100k.
- Favorites/visits ratio and session length scale the projection: games
  nobody favorites or sticks with stall even when they look fast. Games
  with both signals very low (favorites < 3% and sessions < 10 min) get
  an extra halving: only ~2% of such fast growers broke out in practice.
- A recent-trend guard rejects spike-and-fade games whose last days fall.
- New launches (<5 nonzero days) get a week-type prior slope instead of
  their noisy few-day ramp, and only fill reserved slots after the
  established growers.
- Week type (none / quiet / normal / viral) is read off the median growth
  slope of the established (ineligible) games: about -0.025 / -0.01 / 0 /
  +0.025. A no-breakout week gets an empty list; pick counts follow the
  expected breakout counts (2 / 5 / 10).
Stdlib only, deterministic, no network.
"""
import json
import math
import os
import statistics

INPUT_DIR = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")

RMAX = 0.15          # clamp on sustained daily growth
RMIN = -0.02
GUARD = 0.15         # recent-trend guard offset
LAUNCH_PRIOR = {"viral": 0.13, "normal": 0.09, "quiet": 0.05, "none": 0.02}
LAUNCH_W = 0.2       # weight of a launch's own few-day slope
CUT = {"viral": 0.6, "normal": 0.8, "quiet": 1.0}      # min projected/need
MAXN = {"viral": 10, "normal": 5, "quiet": 2}          # max picks per week
RESERVE = {"viral": 3, "normal": 1, "quiet": 0}        # slots held for launches
NONE_MS = -0.0185    # median ineligible slope below this -> no breakouts


def _ols(xs, ys):
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0, my
    sl = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    return sl, my - sl * mx


def robust_fit(d):
    """Trimmed log-linear fit on nonzero days -> (slope, fitted last value, n)."""
    pts = [(i, v) for i, v in enumerate(d) if v > 0]
    if len(pts) < 2:
        return 0.0, float(pts[0][1]) if pts else 0.0, len(pts)
    cur = pts[:]
    for _ in range(4):
        if len(cur) < 3:
            break
        sl, ic = _ols([p[0] for p in cur], [math.log(p[1]) for p in cur])
        worst = None
        wr = 0.0
        for k, (x, y) in enumerate(cur):
            r = math.log(y) - (ic + sl * x)
            if r > wr:
                wr = r
                worst = k
        if worst is not None and wr > 0.7:
            cur.pop(worst)
        else:
            break
    sl, ic = _ols([p[0] for p in cur], [math.log(p[1]) for p in cur])
    return sl, math.exp(ic + sl * pts[-1][0]), len(cur)


def recent_slope(d, k=5):
    nz = [v for v in d if v > 0][-k:]
    if len(nz) < 2:
        return 0.0
    return _ols(list(range(len(nz))), [math.log(v) for v in nz])[0]


def week_type(games):
    slopes = [robust_fit(g["daily_visits"])[0]
              for g in games if g["visits"] >= 25000]
    ms = statistics.median(slopes) if slopes else 0.0
    if ms < NONE_MS:
        return "none"
    if ms < -0.002:
        return "quiet"
    if ms < 0.012:
        return "normal"
    return "viral"


def forecast(g, wk):
    """Projected 30-day visits (quality-adjusted) and nonzero-day count."""
    d = g["daily_visits"]
    v = g["visits"]
    s, level, n = robust_fit(d)
    fav = g["favorites"] / v if v else 0.0
    sess = g["avg_session_min"]
    qfac = (max(0.35, min(fav / 0.06, 1.7)) ** 0.7) * \
           (max(0.5, min(sess / 15.0, 1.4)) ** 0.4)
    if fav < 0.03 and sess < 10:
        # Stall profile: among fast growers with both signals this low,
        # only ~2% broke out in the practice set, so halve the projection.
        qfac *= 0.5
    if n >= 5:
        s_adj = min(s, recent_slope(d) + GUARD)
        s_adj = max(RMIN, min(s_adj, RMAX))
    else:
        s_obs = s if n >= 3 else LAUNCH_PRIOR[wk]
        s_adj = max(0.0, min(LAUNCH_W * s_obs +
                              (1 - LAUNCH_W) * LAUNCH_PRIOR[wk], RMAX))
    tot = 0.0
    cur = level
    for _ in range(30):
        tot += cur
        cur *= 1.0 + s_adj
    return tot * qfac, n


def rank(snap):
    games = snap["games"]
    wk = week_type(games)
    if wk == "none":
        return []
    est, lau = [], []
    for g in games:
        if g["visits"] >= 25000:
            continue
        proj, n = forecast(g, wk)
        ratio = proj / (100000 - g["visits"])
        (lau if n < 5 else est).append((ratio, g["id"]))
    est.sort(reverse=True)
    lau.sort(reverse=True)
    picks = [i for r, i in est if r > CUT[wk]][:MAXN[wk] - RESERVE[wk]]
    picks += [i for r, i in lau if r > CUT[wk]][:RESERVE[wk]]
    room = MAXN[wk] - len(picks)
    if room > 0 and wk in ("viral", "normal"):
        # Only top up where extra picks are cheap: in a quiet week a wrong
        # extra pick drops a one-correct-pick score from 0.61 to 0.47.
        used = set(picks)
        picks += [i for r, i in lau if r > CUT[wk] and i not in used][:room]
    return picks[:10]


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for name in sorted(os.listdir(INPUT_DIR)):
        if not name.endswith(".in"):
            continue
        with open(os.path.join(INPUT_DIR, name), encoding="utf-8") as f:
            snap = json.load(f)
        ranked = rank(snap)
        out = os.path.join(OUTPUT_DIR, name[:-3] + ".out")
        with open(out, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
