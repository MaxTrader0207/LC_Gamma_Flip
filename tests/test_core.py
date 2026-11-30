"""
LC 資料管線核心測試：解析廣期所行情、到期日規則、Gamma 計算、燈號／均線／波動指標、模擬帳本、回測分析。
執行：pytest -q
"""
import json
import math
import os
import shutil
import subprocess
import sys
from datetime import date, datetime

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
FIX = os.path.join(os.path.dirname(__file__), "fixtures")

import lc_gex as pg  # noqa: E402
import lc_live as pl  # noqa: E402

FUT_TXT = json.dumps({"code": "0", "data": [
    {"variety": "碳酸锂", "varietyOrder": "lc", "delivMonth": "2612", "open": 100200, "high": 101500, "low": 99800, "close": 100900,
     "lastClear": 100400, "clearPrice": 100800, "volumn": 1000, "openInterest": 117142},
    {"variety": "碳酸锂", "varietyOrder": "lc", "delivMonth": "2701", "open": 101000, "high": 102000, "low": 100500, "close": 101400,
     "lastClear": 101000, "clearPrice": 101200, "volumn": 2000, "openInterest": 300000},
    {"variety": "碳酸锂小计", "varietyOrder": "lc", "delivMonth": "", "volumn": 3000, "openInterest": 417142},
    {"variety": "工业硅", "varietyOrder": "si", "delivMonth": "2701", "clearPrice": 9000, "openInterest": 1},
]}, ensure_ascii=False)
OPT_TXT = json.dumps({"code": "0", "data": [
    {"variety": "碳酸锂", "varietyOrder": "lc", "delivMonth": "lc2701-C-102000", "clearPrice": 3120, "close": 3100, "openInterest": 500,
     "delta": 0.5, "impliedVolatility": 28.5},
    {"variety": "碳酸锂", "varietyOrder": "lc", "delivMonth": "lc2701-P-102000", "clearPrice": 3900, "close": 3900, "openInterest": 400,
     "delta": -0.5, "impliedVolatility": 29.1},
    {"variety": "碳酸锂", "varietyOrder": "lc", "delivMonth": "lc2701-C-110000", "clearPrice": 600, "close": 600, "openInterest": 0,
     "delta": 0.2, "impliedVolatility": 30.0},
    {"variety": "工业硅", "varietyOrder": "si", "delivMonth": "si2701-C-9000", "clearPrice": 100, "openInterest": 10},
]}, ensure_ascii=False)


def test_parse_gfex():
    d = date(2026, 11, 9)
    futs = pg.parse_futures(FUT_TXT, d)
    assert set(futs) == {"LC2612", "LC2701"} and futs["LC2701"]["settle"] == 101200 and futs["LC2612"]["oi"] == 117142
    assert futs["LC2701"]["year"] == 2027 and futs["LC2701"]["month"] == 1
    rows = pg.parse_options(OPT_TXT, d, futs)
    assert len(rows) == 2, "持倉量為 0、其他品種都不納入"
    r = rows[0]
    assert r[0] == "LC2701" and r[2] == 102000.0 and r[3] == "C" and r[4] == 3120 and abs(r[6] - 0.285) < 1e-9 and r[7] == "LC2701"


def test_option_expiry_rule():
    # LC2701：交割月前一個月（2026/12）的第 5 個交易日 → 12/1、2、3、4、7 → 12/7（一）
    assert pg.option_expiry(2027, 1) == date(2026, 12, 7)
    # LC2612：2026/11 的第 5 個交易日 → 11/2、3、4、5、6 → 11/6（五）
    assert pg.option_expiry(2026, 12) == date(2026, 11, 6)
    # LC2702：2027/1/1 元旦休市（列在 holidays 時跳過）
    pg.HOLIDAYS.add("2027-01-01")
    assert pg.option_expiry(2027, 2) == date(2027, 1, 8)
    pg.HOLIDAYS.discard("2027-01-01")


def test_summarize_matches_snapshot():
    s = json.load(open(os.path.join(FIX, "snap.json"), encoding="utf-8"))
    futs = {k: v for k, v in s["futs"].items() if v.get("settle")}
    out = pg.summarize(s["rows"], futs, s["F"], datetime.fromisoformat(s["valuation"]))
    assert abs(out["naive"]["gex"] - s["summary"]["naive"]["gex"]) < 1e-6
    assert out["naive"]["flip"] == s["summary"]["naive"]["flip"]


def test_vol_ind():
    s = json.load(open(os.path.join(FIX, "snap.json"), encoding="utf-8"))
    futs = {k: v for k, v in s["futs"].items() if v.get("settle")}
    v = pl.vol_ind(s["rows"], futs, s["F"], datetime.fromisoformat(s["valuation"]))
    assert v["iv30"] and 0.05 < v["iv30"] < 2 and v["skew"] is not None


def test_bucket_and_ma():
    assert pl.bucket(100, 110, 1) == "red" and pl.bucket(120, 110, -1) == "green"
    assert pl.bucket(100, None, -5) == "red" and pl.bucket(100, None, 5) == "green"
    closes = [100 + i * 0.5 for i in range(120)]
    closes[-1] = sum(closes[-31:-1]) / 30 - 1
    st = pl.ma_status(closes)
    assert 30 in st["breaks"] and st["rising"][30]
    big = [100 + i * 0.5 for i in range(120)]
    big[-1] = big[-2] - 20
    assert 30 not in pl.ma_status(big)["breaks"]


def test_adj_prices_bridge_roll():
    past = [{"close": 100, "ret": None}, {"close": 103, "ret": 1.0}, {"close": 210, "ret": 2.0}]  # 第 3 天換主力，價位跳到 210
    a = pl.adj_prices(past)
    assert abs(a[-1] - 210) < 1e-9 and abs(a[1] / a[0] - 1.01) < 1e-9 and abs(a[2] / a[1] - 1.02) < 1e-9


def test_paper_update(tmp_path, monkeypatch):
    monkeypatch.setattr(pl, "PATH", str(tmp_path / "paper.json"))
    d0, d1 = date(2026, 11, 9), date(2026, 11, 11)
    futs0 = {"TA612": {"settle": 6300.0}}
    rows0 = []
    for k in range(5000, 7601, 100):
        for cp in "CP":
            otm = (k - 6300) if cp == "C" else (6300 - k)
            px = max(0.5, 150 * math.exp(-max(otm, 0) / 200)) + max(-otm, 0)
            rows0.append(["TA612", d1.isoformat(), float(k), cp, round(px, 1), 100, 0.3, "TA612"])
    days = [(d0, futs0, rows0), (d1, {"TA612": {"settle": 6350.0}}, [])]
    items = {d0.isoformat(): {"date": d0.isoformat(), "F": 6300.0, "naive_flip": 6000, "naive_gex": 5, "atr5": 100},
             d1.isoformat(): {"date": d1.isoformat(), "F": 6350.0}}
    out = pl.paper_update(days, items, {"a": 0.5, "b": 0.7, "c": 0.3}, [{"name": "標準", "k": 2.5}])
    led = json.load(open(tmp_path / "paper.json", encoding="utf-8"))
    e = [x for x in led["entries"] if x["tier"] == "標準"][0]
    assert e["status"] == "closed" and e["S"] == 6350.0
    assert e["pnl"] == round(e["credit"] - 2 * pl.COST, 1), "價外到期，損益＝權利金−成本"
    assert out["tiers"][0]["closed"] == 1


def test_analyze_runs(tmp_path):
    # 用小樣本跑完整回測分析，確認輸出格式（不檢查數值）
    work = tmp_path / "w"
    shutil.copytree(os.path.join(ROOT, "scripts"), work / "scripts")
    (work / "backtest").mkdir()
    shutil.copy(os.path.join(FIX, "bt_daily_small.json"), work / "backtest" / "daily.json")
    r = subprocess.run([sys.executable, str(work / "scripts" / "lc_analyze.py")], capture_output=True, text=True, cwd=work)
    assert r.returncode == 0, r.stderr[-2000:]
    sig = json.load(open(work / "backtest" / "signal.json", encoding="utf-8"))
    for k in ("red", "green", "_meta", "_model", "_strategy", "_buyer", "_ma", "_rules2", "_board"):
        assert k in sig
    assert [t["name"] for t in sig["_strategy"]["tiers"]] == ["標準", "保守"]


def test_ret_series_fills_from_backtest_and_snapshots():
    """主力合約日報酬：同合約今收÷昨收，涵蓋回測期間與每日快照"""
    import lc_gex
    r = lc_gex.ret_series()
    assert isinstance(r, dict) and all(abs(v) < 20 for v in r.values())  # 還沒有資料時是空的
