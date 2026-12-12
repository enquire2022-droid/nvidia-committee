"""80/20 ladder-code rework (branch ladder-80-20, prepared 2026-12-12): own USD per order, core rows, superseded history."""
import copy, json, pathlib, subprocess, sys, os
R = pathlib.Path(__file__).resolve().parents[1]
ENV = {**os.environ, "PYTHONPATH": str(R / "src")}
sys.path.insert(0, str(R / "src"))
from nvdaintel import ladderplan, engines  # noqa: E402

LAD = json.loads((R / "config/ladder.json").read_text())
TB = json.loads((R / "config/thesis_breaks.json").read_text())


def _tb(**status):
    t = copy.deepcopy(TB)
    for b in t["breaks"]:
        if b["id"] in status:
            b["status"] = status[b["id"]]
    return t


NONE = dict(TB1="NOT FIRED", TB2="CLEARED", TB3="NOT FIRED", TB4="NOT FIRED", TB5="NOT FIRED")


def test_orders_match_owner_sheet():
    o = {x["id"]: x for x in LAD["orders"]}
    assert (o["R1"]["limit"], o["R1"]["usd"]) == (127.0, 857.0)
    assert (o["R2"]["limit"], o["R2"]["usd"]) == (100.0, 1143.0)
    assert o["Alert"]["level"] == 171.5
    assert [o[f"Core-{i}"]["usd"] for i in range(1, 7)] == [1333.0] * 5 + [1335.0]
    assert sum(x["usd"] for x in LAD["orders"] if x["type"] in ("reserve", "core")) == LAD["budget_usd"] == 10000


def test_own_usd_no_weight_split():
    rows = {r["id"]: r for r in ladderplan.plan_rows(LAD, _tb(**NONE), None)["rows"]}
    assert rows["R1"]["usd"] == 857.0 and rows["R2"]["usd"] == 1143.0          # the 8 Dec trial showed R1 at $2,500
    assert rows["Alert"]["usd"] == 667                                         # 1/3 of the $2,000 reserve left
    assert rows["v3"]["usd"] == 2000.0


def test_alert_and_v3_follow_reserve_left():
    lad = copy.deepcopy(LAD); lad["filled_orders"] = [{"id": "R1", "actual_usd": 857.0}]
    rows = {r["id"]: r for r in ladderplan.plan_rows(lad, _tb(**NONE), None)["rows"]}
    assert rows["R1"]["status"] == "filled" and rows["Alert"]["usd"] == 381 and rows["v3"]["usd"] == 1143.0


def test_reserve_paused_under_any_fired_break():
    rows = {r["id"]: r for r in ladderplan.plan_rows(LAD, _tb(**{**NONE, "TB3": "FIRED (provisional)"}), None)["rows"]}
    assert rows["R1"]["status"].startswith("paused") and rows["Alert"]["status"].startswith("paused")
    rows = {r["id"]: r for r in ladderplan.plan_rows(LAD, _tb(**NONE), None)["rows"]}
    assert rows["R1"]["status"].startswith("live")


def test_core_statuses():
    v3 = {"confirmed": True}
    st = lambda tb, v: {r["id"]: r for r in ladderplan.plan_rows(LAD, tb, v, next_filing="late Feb 2027")["rows"]}["Core-1"]["status"]
    assert st(_tb(**NONE), None) == "waiting for v3"
    assert st(_tb(**NONE), v3) == "scheduled"
    assert st(_tb(**{**NONE, "TB2": "FIRED"}), v3) == "paused by C2"
    assert st(_tb(**{**NONE, "TB3": "FIRED"}), v3).startswith("scheduled: waits for the next company filing date (late Feb 2027)")


def test_tb5_class_from_status_and_owner_field():
    paper = {"id": "TB5", "status": "FIRED: material-weakness limb of the NT 10-Q. Severe limbs (...) NOT met as of 2026-12-08."}
    assert ladderplan.tb5_class(paper) == "paperwork"
    assert ladderplan.tb5_class({"id": "TB5", "status": "FIRED: restatement (Item 4.02)"}) == "severe"
    assert ladderplan.tb5_class({**paper, "c2_class": "severe"}) == "severe"
    assert ladderplan.c2_state(TB)["mode"] == "wait_next_filing"              # TB3 + TB5 paperwork, as on 2026-12-12


def test_uptrend_stop_shape():
    u = ladderplan.uptrend_stop(engines._weekly_full(), "2026-12-12")
    assert set(u) >= {"sma20w", "peak26w_close", "off_26w_peak_pct", "two_closes_below_20w", "hit"}
    assert u["hit"] is True                                                     # 45% off the 26W peak close


def test_nov22_rows_superseded_not_deleted():
    hist = engines.ladder_history(LAD)
    sup = [h for h in hist if h["status"].startswith("superseded")]
    assert [h["order"] for h in sup] == ["D0", "D1", "D2", "D3", "C1", "C2"]
    assert {h["order"] for h in hist} >= {"pre-ladder", "L1", "L2", "L3", "L4", "N1"}
    assert {o["id"] for o in LAD["orders"]}.isdisjoint({"D0", "D1", "D2", "D3", "C1", "C2"})


def test_set_switch_date(tmp_path, monkeypatch):
    p = tmp_path / "config"; p.mkdir(); (p / "ladder.json").write_text(json.dumps(LAD))
    monkeypatch.setattr(ladderplan, "ROOT", tmp_path)
    ladderplan.set_switch_date("2026-12-14")
    lad = json.loads((p / "ladder.json").read_text())
    assert lad["switch_date"] == "2026-12-14" and all(o["superseded_on"] == "2026-12-14" for o in lad["superseded_orders"])
    assert "superseded on 2026-12-14" in engines.ladder_history(lad)[7]["status"] or any(
        h["status"] == "superseded on 2026-12-14" for h in engines.ladder_history(lad))


def test_verify_catches_weight_split_usd(tmp_path, monkeypatch):
    from nvdaintel import verify
    run = "2026-12-12-review"
    (tmp_path / "outputs").mkdir(); (tmp_path / "committee/runs" / run).mkdir(parents=True)
    fs = {"ladder_audit": {"orders": [{"id": "R1", "usd": 857.0, "dist_from_price_pct": -0.4},
                                      {"id": "Core-1", "usd": 1333.0, "dist_from_price_pct": None}]}, "coverage": {}}
    (tmp_path / "outputs/fact_sheet.json").write_text(json.dumps(fs))
    (tmp_path / f"committee/runs/{run}/chair.json").write_text((R / f"committee/runs/{run}/chair.json").read_text())
    monkeypatch.setattr(verify, "ROOT", tmp_path)
    bad = verify.labelled("| R1 | $127 | $2,500 | -0.4% |\n| Core-1 | $1,333 | waiting for v3 |\n", run)
    good = verify.labelled("| R1 | $127 | $857 | -0.4% |\n| Core-1 | $1,333 | waiting for v3 |\n", run)
    assert any(e.startswith("L1b ladder R1") for e in bad)
    assert not any(e.startswith("L1") for e in good)
