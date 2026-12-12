"""Engines -> outputs/fact_sheet.json. Every number agents may use comes from here.

python -m nvdaintel.factsheet
"""
import json, math, pathlib
import numpy as np
import pandas as pd
from nvdaintel import engines, ladderplan

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load(p):
    return json.loads((ROOT / p).read_text())


def rsi(closes, n=14):
    c = np.asarray(closes, float)
    d = np.diff(c)
    up, dn = np.clip(d, 0, None), np.clip(-d, 0, None)
    au, ad = up[:n].mean(), dn[:n].mean()
    out = [None] * (n + 1)
    for i in range(n, len(d)):
        au = (au * (n - 1) + up[i]) / n
        ad = (ad * (n - 1) + dn[i]) / n
        out.append(100 - 100 / (1 + au / ad) if ad else 100.0)
    return out[: len(c)]


def buckets(closes, horizon, thr):
    c = np.asarray(closes, float)
    r = c[horizon:] / c[:-horizon] - 1
    n = len(r)
    up = float((r > thr).mean() * 100)
    dn = float((r < -thr).mean() * 100)
    return {"n": n, "up": round(up), "range": round(100 - up - dn), "down": round(dn), "horizon_weeks": horizon, "threshold_pct": thr * 100}


def conditional(closes, rsis, horizon, thr, cond):
    c = np.asarray(closes, float)
    idx = [i for i in range(30, len(c) - horizon) if cond(i)]
    if not idx:
        return {"n": 0}
    r = np.array([c[i + horizon] / c[i] - 1 for i in idx])
    up, dn = (r > thr).mean() * 100, (r < -thr).mean() * 100
    return {"n": len(idx), "up": round(up), "range": round(100 - up - dn), "down": round(dn),
            "median_return_pct": round(float(np.median(r) * 100), 1), "note": "overlapping weekly windows; small, autocorrelated sample"}


def build():
    rd = load("inputs/readings.json")
    pg = rd["pages"]
    nv = load("data/nvda_weekly.json")
    bm = load("data/benchmarks_weekly.json")
    ladder = load("config/ladder.json")
    tb = load("config/thesis_breaks.json")
    c = nv["close"]
    price = rd["snapshot"]["nvda_price"]
    r = rsi(c)

    # base rates (outside view), NVDA weekly since Nov 2021
    base = {
        "next_2_weeks": buckets(c, 2, 0.05),
        "this_quarter_approx_7w": buckets(c, 7, 0.10),
        "next_quarter_13w": buckets(c, 13, 0.10),
        "sample": f"NVDA weekly closes {len(c)} bars from 2021-11-22",
    }
    # conditional: weekly RSI <= 36 (stretched, as now)
    cond = lambda i: r[i] is not None and r[i] <= 36
    base["conditional_weekly_rsi_le_36"] = {
        "next_2_weeks": conditional(c, r, 2, 0.05, cond),
        "next_quarter_13w": conditional(c, r, 13, 0.10, cond),
    }
    cond2 = lambda i: c[i] / c[i - 2] - 1 <= -0.15
    base["conditional_2w_drop_le_minus15"] = {
        "next_2_weeks": conditional(c, r, 2, 0.05, cond2),
        "next_quarter_13w": conditional(c, r, 13, 0.10, cond2),
    }

    # weekly RSI context
    rs_hist = [x for x in r if x is not None]
    weekly_rsi = {
        "now_engine": round(r[-1], 1),
        "now_tradingview": pg["tv_technicals_1w"]["values"]["rsi14"],
        "oversold_threshold": 30,
        "is_oversold": bool(r[-1] < 30),
        "rsi_at_apr_2025_low_week": 35.7,
        "lowest_since_2023": round(min(rs_hist[60:]), 1),
        "note": rd["snapshot"].get("weekly_bar_status", "current weekly bar is open; RSI on completed bars only after Friday close"),
    }

    # drawdown / structure
    ath = rd["snapshot"]["nvda_ath"]
    structure = {
        "price": price, "last_completed_close": rd["snapshot"]["nvda_last_close"],
        "prev_week_close": rd["snapshot"]["nvda_prev_week_close"],
        "drawdown_from_ath_pct": round((price / ath - 1) * 100, 1),
        "week_change_pct": round((price / rd["snapshot"]["nvda_prev_week_close"] - 1) * 100, 1),
        "dist_to_sma100w_pct": round((price / pg["tv_technicals_1w"]["values"]["sma100"] - 1) * 100, 1),
        "dist_to_sma200w_pct": round((price / pg["tv_technicals_1w"]["values"]["sma200"] - 1) * 100, 1),
        "dist_to_sma200d_pct": round((price / pg["tv_technicals_1d"]["values"]["sma200"] - 1) * 100, 1),
        "gap_zone": rd["snapshot"].get("gap_zone", [179.92, 185.22]),
        "gap_zones_open": rd["snapshot"].get("gap_zones_open", [[179.92, 185.22]]),
        "volume_spike_ratio_mon": round(pg["tv_chart_owner"]["values"]["volume_mon_tue_shares"][0] / pg["tv_chart_owner"]["values"]["daily_avg_volume_60d_shares"], 1),
        "atr_daily": pg["tv_technicals_1d"]["values"]["atr14"],
        "atr_daily_pct": round(pg["tv_technicals_1d"]["values"]["atr14"] / price * 100, 1),
        "two_week_change_pct": round((price / rd["snapshot"]["nvda_close_2w_ago_weekly"] - 1) * 100, 1),
        "today_gap_open_pct": round((rd["snapshot"]["today_open"] / rd["snapshot"].get("prev_session_close", rd["snapshot"]["nvda_last_close"]) - 1) * 100, 1),
        "today_recovery_from_low_pct": round((price / rd["snapshot"]["today_low"] - 1) * 100, 1),
        "today_low_vs_prev_close_pct": round((rd["snapshot"]["today_low"] / rd["snapshot"].get("prev_session_close", rd["snapshot"]["nvda_last_close"]) - 1) * 100, 1),
        "today_volume_vs_60d_avg": round(rd["snapshot"]["today_volume_so_far"] / pg["tv_chart_owner"]["values"]["daily_avg_volume_60d_shares"], 1),
        "today_bar_status": rd["snapshot"].get("today_bar_status", "open (intraday, streaming); hammer/spring shape is unconfirmed until the close"),
    }

    # fib check (linear, owner's anchors)
    lo, hi = pg["tv_chart_owner"]["values"]["fib_anchor_low"], pg["tv_chart_owner"]["values"]["fib_anchor_high"]
    fib = {f"fib_{k}": round(hi - (hi - lo) * k, 2) for k in (0.236, 0.382, 0.5, 0.618, 0.65, 0.786)}
    labels = {"fib_0.786": "fib_0786", "fib_0.65": "fib_065", "fib_0.618": "fib_0618", "fib_0.5": "fib_05", "fib_0.382": "fib_0382"}
    # owner's chart labels measure retracement from the low (0 at 10.81, 1 at ATH): level = lo + (hi-lo)*k
    fib_owner = {f"level_{k}": round(lo + (hi - lo) * k, 2) for k in (0.236, 0.382, 0.5, 0.618, 0.65, 0.786)}
    fib_check = {"anchors": [lo, hi], "scale": "linear", "computed": fib_owner,
                 "chart_labels": {k: pg["tv_chart_owner"]["values"][v] for k, v in [("0.786", "fib_0786"), ("0.65", "fib_065"), ("0.618", "fib_0618"), ("0.5", "fib_05"), ("0.382", "fib_0382")]},
                 "log_scale_info": {f"log_{k}": round(math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * k), 2) for k in (0.5, 0.618, 0.65, 0.786)}}

    # relative strength (weekly)
    sox, spx = bm["SOX"][-60:], bm["SPX"][-60:]
    nv60 = c[-60:]
    rel = {
        "nvda_vs_sox_ratio_now": round(nv60[-1] / sox[-1] * 1000, 4),
        "nvda_vs_sox_ratio_13w_ago": round(nv60[-14] / sox[-14] * 1000, 4),
        "nvda_vs_sox_ratio_52w_ago": round(nv60[-53] / sox[-53] * 1000, 4),
        "nvda_vs_sox_13w_change_pct": round(((nv60[-1] / sox[-1]) / (nv60[-14] / sox[-14]) - 1) * 100, 1),
        "nvda_vs_sox_52w_change_pct": round(((nv60[-1] / sox[-1]) / (nv60[-53] / sox[-53]) - 1) * 100, 1),
        "nvda_vs_spx_13w_change_pct": round(((nv60[-1] / spx[-1]) / (nv60[-14] / spx[-14]) - 1) * 100, 1),
        "nvda_vs_spx_52w_change_pct": round(((nv60[-1] / spx[-1]) / (nv60[-53] / spx[-53]) - 1) * 100, 1),
    }
    rn = np.diff(np.log(nv60)); rs_ = np.diff(np.log(sox)); rp = np.diff(np.log(spx))
    rel["beta_vs_spx_59w"] = round(float(np.cov(rn, rp)[0, 1] / np.var(rp, ddof=1)), 2)
    rel["beta_vs_sox_59w"] = round(float(np.cov(rn, rs_)[0, 1] / np.var(rs_, ddof=1)), 2)
    rel["corr_vs_sox_59w"] = round(float(np.corrcoef(rn, rs_)[0, 1]), 2)
    # mid-week runs: the weekly files hold completed weeks only, so also give the ratio at the last close
    sox_live = pg["tv_purple_list"]["values"].get("sox")
    if sox_live:
        rel["nvda_vs_sox_ratio_last_completed_week"] = rel["nvda_vs_sox_ratio_now"]
        rel["nvda_vs_sox_ratio_now"] = round(price / sox_live * 1000, 4)
        rel["nvda_vs_sox_ratio_basis"] = "now = last close (snapshot price / purple-list SOX); 13w/52w changes use completed weekly closes"
    rel["this_week_nvda_minus_sox_pts"] = round(pg["tv_relative"]["values"]["nvda_perf_w"] - pg["tv_relative"]["values"]["sox_perf_w"], 1)

    # ladder audit
    fibv = pg["tv_chart_owner"]["values"]
    sma200w = pg["tv_technicals_1w"]["values"]["sma200"]
    resolve = {"tv_chart_owner.fib_065": fibv["fib_065"], "tv_chart_owner.fib_0618": fibv["fib_0618"], "tv_chart_owner.fib_05": fibv["fib_05"], "tv_technicals_1w.sma200": sma200w}
    # 80/20 rework (branch ladder-80-20): each order carries its own USD; non-priced rows (v3, core) carry a status only
    asof = pd.Timestamp(rd["as_of"])
    q_end = (asof + pd.offsets.QuarterEnd(0)).strftime("%Y-%m-%d")
    nq_end = (asof + pd.offsets.QuarterEnd(0) + pd.offsets.QuarterEnd(1)).strftime("%Y-%m-%d")
    plan = ladderplan.plan_rows(ladder, tb, rd.get("v3"), engines._weekly_full(), rd["as_of"],
                                next_filing=pg["tv_fundamentals"]["values"].get("next_earnings"))
    pstat = {r["id"]: r for r in plan["rows"]}
    budget = ladder.get("budget_usd")
    orders, prev_mid = [], None
    for o in ladder["orders"]:
        otype = ladderplan.otype(o); st = pstat.get(o["id"], {})
        row = {"id": o["id"], "type": otype, "usd": st.get("usd", o.get("usd")), "status": st.get("status", o.get("status")),
               "share_of_budget_pct": round(st["usd"] / budget * 100, 1) if (budget and st.get("usd") is not None) else None}
        if "weight" in o:
            row["weight"] = o["weight"]
        for k in ("c2_if_v3_confirmed", "uptrend_stop_now"):
            if k in st:
                row[k] = st[k]
        if not ladderplan.has_level(o):
            row.update({"zone": None, "mid": None, "dist_from_price_pct": None, "reach_now": None, "gate": o.get("gate"),
                        "trigger": o.get("trigger"), "usd_rule": o.get("usd_rule"), "flags": []})
            orders.append(row); continue
        zl, zh = ladderplan.zone(o)
        mid = round((zl + zh) / 2, 2)
        anchors = []
        for a in o.get("anchors", []):
            v = a.get("value", resolve.get(a.get("ref")))
            anchors.append({"name": a["name"], "value": v, "drift_pct_vs_mid": round((mid / v - 1) * 100, 1)})
        below = otype in ladderplan.BELOW
        # spacing and anchor drift are resting-limit checks; alert/confirmation rows are triggers, not zones
        gap = None if (prev_mid is None or not below) else round((prev_mid / mid - 1) * 100, 1)
        flags = []
        if below and any(abs(a["drift_pct_vs_mid"]) > 2 for a in anchors):
            flags.append("anchor drift >2%")
        if gap is not None and gap < 3:
            flags.append("<3% from previous order")
        if below and mid > price:
            flags.append("limit above price")
        if below and zl <= price <= zh:
            flags.append("price inside zone")
        if not below and mid < price:
            flags.append("trigger below price")
        # reachability recomputed at THIS run's price (owner-approved 2026-11-24, chair proposal P3); never stored in config
        lvl = ladderplan.touch_level(o)
        reach_now = {d: engines.reach_trigger(lvl, d, price, rd["as_of"]) for d in (q_end, nq_end)}
        usd = row["usd"]
        row.update({"zone": [zl, zh], "mid": mid, "level": lvl,
                    "est_shares": round(usd / lvl, 2) if usd else None, "usd_rule": o.get("usd_rule"),
                    "reach_now": {d: {"level": r["level"], "freq_pct": r["freq_pct"], "verdict": r["verdict"]} for d, r in reach_now.items()},
                    "reach_basis": ("daily closes; the rule needs a WEEKLY close, so the real odds are lower" if otype == "alert" else "daily closes touching the level"),
                    "dist_from_price_pct": round((mid / price - 1) * 100, 1), "gap_from_prev_pct": gap,
                    "anchors": anchors, "flags": flags})
        orders.append(row)
        prev_mid = mid if below else prev_mid
    # cumulative average walking DOWN the resting limits with each order's own USD (no weight split); alert/v3/core excluded
    dips = sorted([o for o in orders if o["type"] in ladderplan.BELOW and o.get("usd")], key=lambda o: -o["mid"])
    hold = ladder.get("holdings") or {}
    cum, cu, cs = [], 0.0, 0.0
    for o in dips:
        cu += o["usd"]; cs += o["usd"] / o["level"]
        row = {"through": o["id"], "usd_used": round(cu, 2), "share_of_budget_pct": round(cu / budget * 100, 1) if budget else None,
               "avg_price_if_filled": round(cu / cs, 2)}
        if hold.get("shares"):
            row["avg_cost_incl_holdings"] = round((hold["shares"] * hold["avg_cost"] + cu) / (hold["shares"] + cs), 2)
        cum.append(row)
    usd_sum = round(sum(o.get("usd") or 0 for o in ladder["orders"] if ladderplan.otype(o) in ("reserve", "core")), 2)
    ladder_audit = {"status": ladder["_status"], "budget_usd": budget, "switch_date": ladder.get("switch_date"), "orders": orders, "cumulative": cum,
                    "plan_check": {"reserve_limits_plus_core_usd": usd_sum, "budget_usd": budget,
                                   "matches_budget": abs(usd_sum - (budget or 0)) < 0.5,
                                   "note": "Alert and v3 spend from the same reserve as R1/R2 (what is left), so they add nothing to the total."},
                    "gates": {"fired_breaks": plan["fired"], "c2": plan["c2"], "v3": plan["v3"], "reserve_left_usd": plan["reserve_left_usd"],
                              "uptrend_stop": plan["uptrend_stop"]},
                    "earnings_blackout": {"earnings": pg["tv_fundamentals"]["values"]["next_earnings"], "blackout_trading_days": ladder.get("earnings_blackout_trading_days"), "blackout_window": rd["snapshot"].get("blackout_window", "2026-11-12 to 2026-11-17"), "orders_touched_today_intraday": [o["id"] for o in orders if o["type"] in ladderplan.BELOW and rd["snapshot"]["today_low"] <= o["zone"][1]]},
                    "confirmation_tranches": [o["id"] for o in orders if o["type"] in ("alert", "confirmation")],
                    "holdings": hold or None,
                    "holdings_vs_price_pct": round((price / hold["avg_cost"] - 1) * 100, 1) if hold.get("avg_cost") else None,
                    "blend_note": None if budget else "budget not set: average cost including existing holdings cannot be computed",
                    "history": engines.ladder_history(ladder)}
    fs_lt = engines.ladder_triggers(ladder, rd["as_of"], pg["tv_technicals_1w"]["values"].get("sma200"),
                                    pg["tv_technicals_1d"]["values"].get("atr14") or 0.0,
                                    json.loads((ROOT / "config/thesis_breaks.json").read_text()))

    cov = engines.coverage(rd, rd["as_of"])
    fs = {
        "coverage": cov,
        "reachability": engines.reach_table(),
        "hyperscaler_capex": engines.capex_monitor(),
        "as_of": rd["as_of"], "price_note": rd["price_note"], "snapshot": rd["snapshot"],
        "base_rates": base, "weekly_rsi": weekly_rsi, "structure": structure, "fib_check": fib_check,
        "relative": rel, "ladder_audit": ladder_audit, "ladder_triggers": fs_lt, "thesis_breaks": tb["breaks"],
        "thesis_break_status": rd.get("thesis_break_status", {}),
        "pages": pg,
    }
    out = ROOT / "outputs/fact_sheet.json"
    out.write_text(json.dumps(fs, indent=1, default=float))
    print("wrote", out)
    print("coverage:", cov["line"])
    for r in cov["rows"]:
        if r["state"] not in ("ok", "deferred"):
            print("  ", r["state"].upper(), r["id"], "-", "; ".join(r.get("reasons", [])) or r.get("reason") or "")
    return fs


if __name__ == "__main__":
    build()
