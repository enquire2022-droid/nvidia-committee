"""Section charts for the memo (owner request 2026-12-05: "full charts in memo").
Display only: every value comes from data/, outputs/fact_sheet.json, config/ladder.json and committee/runs/<run_id>/.
Nothing here feeds a forecast, a thesis-break ruling or the ladder.

python -m nvdaintel.memocharts <run_id>
  -> outputs/charts/<run_id>_weekly.png     weekly closes, 100W/200W SMA, open gaps, support confluence
  -> outputs/charts/<run_id>_relative.png   NVDA/SOX weekly ratio with the committee's reference lines
  -> outputs/charts/<run_id>_ladder.png     ladder orders: distance from price and reach odds by quarter end
  -> outputs/charts/<run_id>_members.png    every member's up/range/down vs the chair and the base rate
"""
import json, sys, pathlib, datetime as dt
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

ROOT = pathlib.Path(__file__).resolve().parents[2]
INK, MUTE, GRID, SURF = "#1f2328", "#6e7781", "#e6e8eb", "#ffffff"
# diverging polarity: up = blue, range = neutral gray, down = orange-red (validated: CVD dE 28.8 between poles)
UPC, RNGC, DNC = "#0969da", "#8c959f", "#bc4c00"
SEQ_LIGHT, SEQ_DARK = "#80b6f4", "#0550ae"     # one hue, light -> dark
plt.rcParams.update({"font.size": 10, "axes.edgecolor": MUTE, "axes.labelcolor": INK, "xtick.color": MUTE,
                     "ytick.color": MUTE, "axes.spines.top": False, "axes.spines.right": False})


def _load(p):
    return json.loads((ROOT / p).read_text())


def _dates(ts):
    return [dt.datetime.fromtimestamp(x, dt.timezone.utc).replace(tzinfo=None) for x in ts]


def _sma(c, n):
    out = np.full(len(c), np.nan)
    cs = np.cumsum(np.insert(c, 0, 0.0))
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def _finish(fig, ax, title, sub, note, path):
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    fig.text(0.012, 0.975, title, fontsize=14, fontweight="bold", color=INK, va="top")
    fig.text(0.012, 0.935, sub, fontsize=10, color=MUTE, va="top")
    fig.text(0.012, 0.012, note, fontsize=8, color=MUTE)
    fig.savefig(path, facecolor=SURF); plt.close(fig)
    print(path)


def weekly(run_id, fs, ch):
    f = _load("data/nvda_weekly_full.json")
    t, c = _dates(f["t"]), np.array(f["c"], float)
    s100, s200 = _sma(c, 100), _sma(c, 200)
    k = [i for i, x in enumerate(t) if x >= t[-1] - dt.timedelta(days=int(365 * 2.2))]
    t, c, s100, s200 = [t[i] for i in k], c[k], s100[k], s200[k]
    fig, ax = plt.subplots(figsize=(13, 6.6), dpi=150); fig.subplots_adjust(top=0.86, bottom=0.1, left=0.06, right=0.97)
    x0, x1 = t[0], t[-1] + dt.timedelta(days=21)
    for lo, hi in fs["structure"]["gap_zones_open"]:
        ax.axhspan(lo, hi, color=UPC, alpha=0.07, lw=0)
        ax.text(x1, (lo + hi) / 2, f"open gap {lo:g}–{hi:g}", fontsize=8, color=MUTE, va="center")
    conf = [kl["level"] for kl in ch["key_levels"] if kl["level"] in (124.5, 125.38)]
    lo_c, hi_c = 124.5, fs["fib_check"]["chart_labels"]["0.5"]
    ax.axhspan(lo_c, hi_c, color=DNC, alpha=0.10, lw=0)
    ax.text(x1, lo_c - 4, f"support {lo_c:g}–{hi_c:g}\n(incl. 200W {s200[-1]:.2f})", fontsize=8, color=DNC, va="top")
    ax.plot(t, s200, color=MUTE, lw=1.5, ls="--")
    ax.plot(t, s100, color=SEQ_LIGHT, lw=2)
    ax.plot(t, c, color=INK, lw=2)
    ax.text(x1, s100[-1] - 5, f"100W SMA {s100[-1]:.2f}", fontsize=9, color=SEQ_DARK, va="center")
    ax.scatter([t[-1]], [c[-1]], s=60, color=INK, zorder=5, edgecolor=SURF, lw=2)
    ax.annotate(f"{c[-1]:.2f}\n{fs['structure']['drawdown_from_ath_pct']}% from ATH", (t[-1], c[-1]), xytext=(-150, -75),
                textcoords="offset points", fontsize=9, color=INK, arrowprops=dict(arrowstyle="-", color=MUTE))
    ath = fs["snapshot"]["nvda_ath"]
    ax.axhline(ath, color=GRID, lw=1); ax.text(t[0], ath + 3, f"ATH {ath:g}", fontsize=8, color=MUTE)
    ax.set_xlim(x0, x1 + dt.timedelta(days=80)); ax.set_ylabel("NVDA weekly close (USD)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    _finish(fig, ax, f"NVDA weekly: {abs(fs['structure']['dist_to_sma100w_pct'])}% below the 100W, {fs['structure']['dist_to_sma200w_pct']}% above the 200W",
            f"Completed weekly closes to {ch['as_of']}; black = close, blue = 100-week SMA, dashed gray = 200-week SMA. Weekly RSI14 {fs['weekly_rsi']['now_tradingview']}.",
            f"Run {run_id}. Source: TradingView weekly bars (data/nvda_weekly_full.json); SMAs computed from those closes; gaps and support from the fact sheet.",
            ROOT / f"outputs/charts/{run_id}_weekly.png")


def relative(run_id, fs, ch):
    w, b = _load("data/nvda_weekly.json"), _load("data/benchmarks_weekly.json")
    n = len(b["SOX"])
    nv = np.array(w["close"][-n:], float); sox = np.array(b["SOX"], float)
    r = nv / sox * 1000
    t = [dt.datetime.fromtimestamp(b["t0"] + i * b["step"], dt.timezone.utc).replace(tzinfo=None) for i in range(n)]
    fig, ax = plt.subplots(figsize=(13, 6.2), dpi=150); fig.subplots_adjust(top=0.85, bottom=0.1, left=0.06, right=0.84)
    ax.plot(t, r, color=SEQ_DARK, lw=2)
    ax.scatter([t[-1]], [r[-1]], s=60, color=SEQ_DARK, zorder=5, edgecolor=SURF, lw=2)
    ax.annotate(f"{r[-1]:.2f} (lowest since the 2026-11-12 exit)", (t[-1], r[-1]), xytext=(10, -14), textcoords="offset points", fontsize=9, color=INK)
    refs = [(14.93, "post-exit low 14.93 (D1 relative gate)"), (17.21, "2026-11-23 repair 17.21")]
    for y, lab in refs:
        ax.axhline(y, color=MUTE, lw=1, ls=":")
        ax.text(t[-1] + dt.timedelta(days=30), y + 0.12, lab, fontsize=8, color=MUTE, va="bottom")
    ax.set_xlim(t[0], t[-1] + dt.timedelta(days=95)); ax.set_ylabel("NVDA / SOX × 1000 (weekly closes)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    rel = fs["relative"]
    _finish(fig, ax, f"NVDA vs semis: ratio {rel['nvda_vs_sox_ratio_now']:.2f}, {rel['nvda_vs_sox_13w_change_pct']}% over 13 weeks, {rel['nvda_vs_sox_52w_change_pct']}% over 52",
            f"NVDA weekly close divided by the SOX weekly close. Beta to SOX {rel['beta_vs_sox_59w']}, to SPX {rel['beta_vs_spx_59w']}.",
            f"Run {run_id}. Source: data/nvda_weekly.json and data/benchmarks_weekly.json (TradingView closes).",
            ROOT / f"outputs/charts/{run_id}_relative.png")


def ladder(run_id, fs, ch):
    la = fs["ladder_audit"]; allo = la["orders"]
    orders = sorted([o for o in allo if o.get("mid") is not None], key=lambda o: -o["mid"])
    other = [o for o in allo if o.get("mid") is None]          # v3 / core rows: no price level, status only
    dates = sorted(orders[0]["reach_now"])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 6.2 + (0.9 if other else 0)), dpi=150, gridspec_kw={"width_ratios": [1, 1.25]})
    # group the no-level rows that share a status into one line (6 core rows -> 1-2 lines)
    groups = []
    for o in other:
        key = (o["type"], o["status"], o.get("c2_if_v3_confirmed"), o.get("uptrend_stop_now"))
        if groups and groups[-1][0] == key:
            groups[-1][1].append(o)
        else:
            groups.append((key, [o]))
    bot = 0.13 + (0.04 * (len(groups) + 1) if other else 0)
    fig.subplots_adjust(top=0.84, bottom=bot, left=0.21, right=0.97, wspace=0.12)
    y = np.arange(len(orders))[::-1]
    def _lab(o):
        z = o["zone"]; zz = f"{z[0]:g}" if z[0] == z[1] else f"{z[0]:g}–{z[1]:g}"
        size = f"${o['usd']:,.0f}" if o.get("usd") is not None else f"w{o['weight']:g}" if o.get("weight") is not None else "$?"
        return f"{o['id']}  {zz}  ({o['type']}, {size})"
    labels = [_lab(o) for o in orders]
    d = [o["dist_from_price_pct"] for o in orders]
    a1.barh(y, d, color=[UPC if v > 0 else DNC for v in d], height=0.55)
    for yi, v in zip(y, d):
        a1.text(v + (1 if v > 0 else -1), yi, f"{v:+.1f}%", va="center", ha="left" if v > 0 else "right", fontsize=9, color=INK)
    a1.axvline(0, color=INK, lw=1); a1.set_yticks(y); a1.set_yticklabels(labels, fontsize=9)
    a1.set_xlim(min(d + [0]) - 12, max(d + [0]) + 12); a1.set_xlabel(f"distance from {fs['snapshot']['nvda_price']:g} (%)")
    a1.set_title("Where each order sits", fontsize=10, color=INK, loc="left")
    a1.grid(axis="x", color=GRID); a1.set_axisbelow(True)
    h = 0.36
    for j, (dd, col) in enumerate(zip(dates, (SEQ_LIGHT, SEQ_DARK))):
        v = [o["reach_now"][dd]["freq_pct"] for o in orders]
        a2.barh(y + (h / 2 if j == 0 else -h / 2), v, height=h - 0.04, color=col, label=f"reached by {dd}")
        for yi, vv in zip(y, v):
            a2.text(vv + 1, yi + (h / 2 if j == 0 else -h / 2), f"{vv:.1f}%", va="center", fontsize=8, color=INK)
    a2.set_yticks(y); a2.set_yticklabels([]); a2.set_xlim(0, 110); a2.set_xlabel("share of past windows in which the level was reached (%)")
    a2.legend(loc="lower right", frameon=False, fontsize=9)
    a2.set_title("How often history reached it", fontsize=10, color=INK, loc="left")
    a2.grid(axis="x", color=GRID); a2.set_axisbelow(True)
    g = la.get("gates") or {}
    fired = g.get("fired_breaks") or []
    head = (f"Ladder Audit: 80/20 plan; reserve and alert paused ({', '.join(fired)} fired)" if fired else "Ladder Audit: 80/20 plan of record") \
        if other else ("Ladder Audit: dormant, buying paused (" + ", ".join(fired) + ")" if fired else "Ladder Audit")
    fig.text(0.012, 0.975, head, fontsize=14, fontweight="bold", color=INK, va="top")
    sub = ("Limits sit below price (orange), the weekly-close alert above (blue); each order shows its own USD. Reach = a daily close at the level "
           "(the alert needs a weekly close, so its real odds are lower).") if other else \
          "Dip orders sit below price (orange), confirmation retests above (blue). Reach = touch of the zone's near edge; dip zone_high, confirmation zone_low."
    fig.text(0.012, 0.935, sub, fontsize=10, color=MUTE, va="top")
    if other:
        yy = bot - 0.075
        fig.text(0.012, yy, f"No price level ({g.get('v3', '')}; core-pause rule C2: {g.get('c2', {}).get('mode', '').replace('_', ' ')}; reserve left ${g.get('reserve_left_usd', 0):,.0f})",
                 fontsize=9, color=INK, va="top", fontweight="bold")
        for k, ((_, st, c2x, ups), grp) in enumerate(groups, 1):
            ids = grp[0]["id"] if len(grp) == 1 else f"{grp[0]['id']} to {grp[-1]['id']}"
            usd = " + ".join(f"${o['usd']:,.0f}" for o in grp) if len(grp) <= 2 else f"${sum(o['usd'] for o in grp):,.0f} in {len(grp)} buys"
            extra = (f"; if v3 confirms: {c2x}" if c2x else "") + (f"; uptrend stop now {ups}" if ups else "")
            fig.text(0.012, yy - 0.036 * k, f"{ids}  {usd}: {st}{extra}", fontsize=8.6, color=INK, va="top")
    fig.text(0.012, 0.004, f"Run {run_id}. Source: config/ladder.json, fact_sheet.ladder_audit (reach engine, NVDA daily closes). No order is placed by the committee.", fontsize=8, color=MUTE)
    p = ROOT / f"outputs/charts/{run_id}_ladder.png"; fig.savefig(p, facecolor=SURF); plt.close(fig); print(p)


def members(run_id, fs, ch):
    rows = [m for m in ch["member_table"] if not m["agent"].startswith("chair 20")]
    names = {"base_rates (outside view)": "Base rate", "chair (ruled, not averaged)": "Chair"}
    hz = [("next_2_weeks", "Next 2 weeks"), ("this_quarter", "This quarter"), ("next_quarter", "Next quarter")]
    fig, axes = plt.subplots(1, 3, figsize=(14, 6.4), dpi=150, sharey=True)
    fig.subplots_adjust(top=0.82, bottom=0.12, left=0.13, right=0.98, wspace=0.08)
    y = np.arange(len(rows))[::-1]
    for ax, (k, lab) in zip(axes, hz):
        for yi, m in zip(y, rows):
            u, r_, d = m[k]
            bold = m["agent"].startswith("chair")
            for left, w, col in ((0, u, UPC), (u, r_, RNGC), (u + r_, d, DNC)):
                ax.barh(yi, w - 0.6, left=left + 0.3, color=col, height=0.62 if bold else 0.5, edgecolor=INK if bold else "none", lw=1.2 if bold else 0)
            ax.text(u / 2, yi, f"{u}", ha="center", va="center", fontsize=8, color=SURF)
            ax.text(u + r_ / 2, yi, f"{r_}", ha="center", va="center", fontsize=8, color=INK)
            ax.text(u + r_ + d / 2, yi, f"{d}", ha="center", va="center", fontsize=8, color=SURF)
        ax.set_xlim(0, 100); ax.set_title(lab, fontsize=11, color=INK, loc="left"); ax.set_xticks([0, 25, 50, 75, 100])
        ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(y); axes[0].set_yticklabels([names.get(m["agent"], m["agent"].replace("_", " ").capitalize()) for m in rows], fontsize=10)
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(color=UPC, label="Up"), Patch(color=RNGC, label="Range"), Patch(color=DNC, label="Down")],
               loc="upper right", ncol=3, frameon=False, bbox_to_anchor=(0.98, 0.93))
    P = ch["probabilities"]
    fig.text(0.012, 0.975, f"Committee probabilities: chair {P['next_2_weeks']['down']} down on 2 weeks, {P['this_quarter']['range']} range this quarter",
             fontsize=14, fontweight="bold", color=INK, va="top")
    fig.text(0.012, 0.935, "Each bar = up / range / down (%) for one member; outlined bar = the chair's ruling (ruled, not averaged); base rate = outside view.", fontsize=10, color=MUTE, va="top")
    fig.text(0.012, 0.012, f"Run {run_id}. Source: committee/runs/{run_id}/chair.json member_table; base rates from the fact sheet.", fontsize=8, color=MUTE)
    p = ROOT / f"outputs/charts/{run_id}_members.png"; fig.savefig(p, facecolor=SURF); plt.close(fig); print(p)


def main(run_id):
    fs = _load("outputs/fact_sheet.json")
    ch = _load(f"committee/runs/{run_id}/chair.json")
    weekly(run_id, fs, ch); relative(run_id, fs, ch); ladder(run_id, fs, ch); members(run_id, fs, ch)


if __name__ == "__main__":
    main(sys.argv[1])
