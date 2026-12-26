import csv, os, unittest
from datetime import datetime
import check_signal as c
H = os.path.dirname(os.path.abspath(__file__))
B = c.fetch(datetime(2026, 12, 26, 12, tzinfo=c.KST))
class T(unittest.TestCase):
    def test_backtest_match(self):
        done, pos, _ = c.replay(B, "20240101")
        R = list(csv.DictReader(open(os.path.join(H, "expected_trades.csv"), encoding="utf-8-sig")))
        self.assertEqual([(t["buy_date"], round(t["buy"]), t["sell_date"], round(t["sell"]), t["why"]) for t in done],
                         [(r["매수일"], int(r["매수가"]), r["매도일"], int(r["매도가"]), r["이유"]) for r in R[:-1]])
        self.assertEqual((pos["date"], pos["price"], round(pos["stop"])), ("20261201", 2315, 1930))
    def test_signal_and_messages(self):
        b = [x for x in B if x[0] <= "20261130"]; n = datetime(2026, 11, 30, 16, tzinfo=c.KST)
        s = c.status(b, n, "20261107")
        self.assertEqual(s["signal"]["low"], 1950)
        self.assertEqual(c.message(s, "evening", "20261130")[0], "매수 신호")
        self.assertEqual(c.message(s, "morning", "20261201")[0], "오늘 09:00 매수 예정")
        self.assertIsNone(c.message(s, "evening", "20261201"))
    def test_exit_message(self):
        b = [x for x in B if x[0] <= "20261106"]
        s = c.status(b, datetime(2026, 11, 6, 16, tzinfo=c.KST), "20261016")
        self.assertEqual(c.message(s, "evening", "20261106")[0], "모의매매 익절")
    def test_buy_and_skip_messages(self):
        at = lambda d, start: c.status([x for x in B if x[0] <= d], datetime.strptime(d+"16", "%Y%m%d%H").replace(tzinfo=c.KST), start)
        s = at("20261201", "20261107")
        self.assertEqual(s["position"]["price"], 2315)
        self.assertEqual(c.message(s, "evening", "20261201")[0], "모의매매 매수")
        s = at("20260515", "20260512")                       # 상한가 시작
        self.assertEqual([x["open"] for x in s["skips"]], [5570]); self.assertIsNone(s["position"])
        s["signal"] = None
        self.assertEqual(c.message(s, "evening", "20260515")[0], "모의매매 미체결")
    def test_now_flat(self):
        s = c.status(B, datetime(2026, 12, 26, tzinfo=c.KST))
        self.assertIsNone(s["signal"]); self.assertIsNone(s["position"]); self.assertEqual(s["trades"], [])
unittest.main()
