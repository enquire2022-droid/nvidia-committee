"""Owner's 80/20 plan of record as engine rows (ladder-code rework, owner-approved 2026-12-08 to prepare after the 12-12 run).

Every order carries its OWN USD size (no weight split of the whole budget). Order types:
  reserve      resting buy-limit at `limit` (R1, R2); zone_low = zone_high = limit
  alert        weekly close above `level` -> buy `usd_rule` (1/3 of the reserve left) next session; zone = level
  v3_reserve   v3 confirmed -> buy the rest of the reserve (no price level)
  core         monthly core buy (no price level): waiting for v3 / paused by C2 / scheduled
  dip, confirmation   legacy Nov 22 rows (now only in superseded_orders; kept readable for history and tests)

python -m nvdaintel.ladderplan status              # print the rows the fact sheet would show
python -m nvdaintel.ladderplan set-switch-date D   # stamp the switch date on the superseded Nov 22 rows (on merge only)
"""
import json, sys, pathlib
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
PRICED = ("reserve", "alert", "dip", "confirmation")
BELOW = ("reserve", "dip")          # resting limits below price; reach = touch of zone_high


def otype(o):
    return o.get("type", "dip")


def has_level(o):
    return otype(o) in PRICED


def zone(o):
    """(low, high) for priced orders; a single-price order (limit/level) is a zero-width zone."""
    if "zone_low" in o and "zone_high" in o:
        return float(o["zone_low"]), float(o["zone_high"])
    p = o.get("limit", o.get("level"))
    return (float(p), float(p)) if p is not None else (None, None)


def touch_level(o):
    lo, hi = zone(o)
    return hi if otype(o) in BELOW else lo


def label_size(o, ladder=None):
    if o.get("usd") is None and otype(o) == "alert" and ladder is not None:
        return f"${round(reserve_left(ladder) * float(o.get('reserve_fraction', 1 / 3))):,.0f}"
    if o.get("usd") is not None:
        return f"${o['usd']:,.0f}"
    if o.get("weight") is not None:
        return f"w{o['weight']:g}"
    return "$?"


# ---------- thesis breaks -> plan gates ----------
def _fired(b):
    return str(b.get("status", "")).strip().upper().startswith("FIRED")


def fired_breaks(tb):
    return [b["id"] for b in tb.get("breaks", []) if _fired(b)]


def tb5_class(b):
    """C2 class of a fired TB5. An explicit owner field `c2_class` wins; otherwise 'paperwork' only while the status says the
    material-weakness limb alone is met and the severe limbs are NOT met; anything else is treated as severe (full pause)."""
    if b.get("c2_class") in ("paperwork", "severe"):
        return b["c2_class"]
    s = str(b.get("status", "")).lower()
    return "paperwork" if ("material-weakness" in s and "severe limbs" in s and "not met" in s) else "severe"


def c2_state(tb):
    """Core-pause rule C2 (owner 2026-12-08): full pause / wait for the next company filing date / none."""
    full, wait = [], []
    for b in tb.get("breaks", []):
        if not _fired(b):
            continue
        if b["id"] in ("TB1", "TB2", "TB4"):
            full.append(b["id"])
        elif b["id"] == "TB3":
            wait.append(b["id"])
        elif b["id"] == "TB5":
            (wait if tb5_class(b) == "paperwork" else full).append(f"TB5 ({tb5_class(b)})" if b["id"] == "TB5" else b["id"])
        else:
            full.append(b["id"])            # an unknown future break pauses until the owner classes it
    mode = "full_pause" if full else "wait_next_filing" if wait else "none"
    return {"mode": mode, "full_pause_by": full, "wait_by": wait}


# ---------- uptrend stop (core months 2-6) ----------
def uptrend_stop(weekly: pd.DataFrame, as_of) -> dict:
    """2 completed weekly closes below the 20W average, or the last completed weekly close 8%+ below the 26W peak close."""
    asof = pd.Timestamp(as_of)
    comp = weekly[weekly.index <= asof - pd.Timedelta(days=5)]
    c = comp["c"]
    sma20 = c.rolling(20).mean()
    two_below = bool((c.iloc[-2:] < sma20.iloc[-2:]).all())
    peak26 = float(c.iloc[-26:].max())
    off_peak = float(c.iloc[-1] / peak26 - 1) * 100
    hit = two_below or off_peak <= -8
    return {"last_completed_week": str(c.index[-1].date()), "close": round(float(c.iloc[-1]), 2), "sma20w": round(float(sma20.iloc[-1]), 2),
            "two_closes_below_20w": two_below, "peak26w_close": round(peak26, 2), "off_26w_peak_pct": round(off_peak, 1), "hit": hit,
            "rule": "pause core months 2-6 after 2 weekly closes below the 20W average, or a close 8%+ below the 26W peak"}


# ---------- statuses ----------
def reserve_left(ladder):
    plan = ladder.get("reserve_usd") or sum(o["usd"] for o in ladder["orders"] if otype(o) == "reserve")
    spent = sum(f.get("actual_usd", 0) for f in ladder.get("filled_orders", []) if f.get("id") in
                {o["id"] for o in ladder["orders"] if otype(o) in ("reserve", "alert", "v3_reserve")})
    return round(plan - spent, 2)


def plan_rows(ladder, tb, v3, weekly=None, as_of=None, next_filing=None):
    """One row per order of record with its own USD and a computed status. v3 = {"confirmed": bool|None, ...}."""
    fired = fired_breaks(tb)
    c2 = c2_state(tb)
    filled = {f.get("id"): f for f in ladder.get("filled_orders", [])}
    left = reserve_left(ladder)
    v3ok = bool((v3 or {}).get("confirmed"))
    v3txt = "v3 confirmed" if v3ok else ("v3 not confirmed" if (v3 or {}).get("confirmed") is False else "v3 status not recorded")
    us = uptrend_stop(weekly, as_of) if weekly is not None and as_of is not None else None
    rows = []
    for o in ladder["orders"]:
        t = otype(o); r = {"id": o["id"], "type": t}
        if o["id"] in filled:
            r.update(status="filled", usd=filled[o["id"]].get("actual_usd")); rows.append(r); continue
        if t in ("reserve", "alert"):
            usd = o.get("usd") if t == "reserve" else round(left * float(o.get("reserve_fraction", 1 / 3)))
            r.update(usd=usd, status=(f"paused ({', '.join(fired)} fired)" if fired else "live (good-till-cancelled)" if t == "reserve" else "armed"))
        elif t == "v3_reserve":
            usd_rest = round(left, 2)
            r.update(usd=usd_rest, status=(f"paused ({', '.join(fired)} fired)" if fired and v3ok else "waiting for v3" if not v3ok else "due"))
        elif t == "core":
            r["usd"] = o["usd"]; m = int(o.get("month", 1))
            if not v3ok:
                st = "waiting for v3"
            elif c2["mode"] == "full_pause":
                st = "paused by C2"
            elif m > 1 and us and us["hit"]:
                st = "paused by uptrend stop"
            elif c2["mode"] == "wait_next_filing":
                st = f"scheduled: waits for the next company filing date ({next_filing or 'date not set'}) under C2"
            else:
                st = "scheduled"
            r["status"] = st
            if m > 1 and us is not None:
                r["uptrend_stop_now"] = "hit" if us["hit"] else "not hit"
            if not v3ok and c2["mode"] != "none":
                r["c2_if_v3_confirmed"] = ("paused by C2" if c2["mode"] == "full_pause" else
                                           f"waits for the next company filing date ({next_filing or 'date not set'})")
        else:
            r.update(usd=o.get("usd"), status=o.get("status", "resting"))
        rows.append(r)
    return {"rows": rows, "fired": fired, "c2": c2, "v3": v3txt, "reserve_left_usd": left, "uptrend_stop": us}


def set_switch_date(date):
    p = ROOT / "config/ladder.json"
    lad = json.loads(p.read_text())
    pd.Timestamp(date)                                   # validate
    n = 0
    for o in lad.get("superseded_orders", []):
        if o.get("superseded_on") in (None, "", "PENDING"):
            o["superseded_on"] = date; n += 1
    lad["switch_date"] = date
    p.write_text(json.dumps(lad, indent=1) + "\n")
    print(f"switch date {date} stamped on {n} superseded rows")


if __name__ == "__main__":
    if sys.argv[1:2] == ["set-switch-date"]:
        set_switch_date(sys.argv[2])
    else:
        from nvdaintel import engines
        lad = json.loads((ROOT / "config/ladder.json").read_text()); tb = json.loads((ROOT / "config/thesis_breaks.json").read_text())
        rd = json.loads((ROOT / "inputs/readings.json").read_text())
        print(json.dumps(plan_rows(lad, tb, rd.get("v3"), engines._weekly_full(), rd["as_of"]), indent=1))
