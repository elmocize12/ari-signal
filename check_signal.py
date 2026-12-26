"""아리바이오홀딩스(290690) 신호 확인. 주문은 하지 않는다.
사용: python check_signal.py evening|morning [--dry]   (알림 주소는 환경변수 NTFY_TOPIC)"""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone

CODE, NAME = "290690", "아리바이오홀딩스"
START = "20261228"          # 모의매매 시작일
COST, HOLD = 0.005, 40
KST = timezone(timedelta(hours=9))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "status.json")

def fetch(now):
    u = (f"https://api.stock.naver.com/chart/domestic/item/{CODE}/day"
         f"?startDateTime=202309010000&endDateTime={now:%Y%m%d}2359")
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    rows = json.load(urllib.request.urlopen(req, timeout=30))
    keys = ("openPrice", "highPrice", "lowPrice", "closePrice", "accumulatedTradingVolume")
    bars = [(r["localDate"], *[float(r[k]) for k in keys]) for r in rows]
    bars = [b for b in bars if min(b[1:5]) > 0 and b[5] > 0]      # 거래정지일 제외
    if bars and bars[-1][0] == f"{now:%Y%m%d}" and now.hour * 60 + now.minute < 940:
        bars.pop()                                                # 15:40 전에는 미확정 봉 제외
    return bars

def rsi(b, i, n=14):
    if i < n: return 50.0
    d = [b[k][4] - b[k-1][4] for k in range(i-n+1, i+1)]
    g, l = sum(x for x in d if x > 0), -sum(x for x in d if x < 0)
    return 100*g/(g+l) if g+l else 50.0

def atr(b, i, n=14):
    return sum(max(b[k][2]-b[k][3], abs(b[k][2]-b[k-1][4]), abs(b[k][3]-b[k-1][4])) for k in range(i-n+1, i+1))/n

def bottom(b, i):
    """최근 10일 안의 20일 최저가 + RSI 35 이하 경험. 바닥 위치 또는 None"""
    k = min(range(i-9, i+1), key=lambda j: b[j][3])
    ok = k < i and b[k][3] <= min(x[3] for x in b[i-19:i+1]) and min(rsi(b, j) for j in range(i-9, i+1)) <= 35
    return k if ok else None

def replay(b, start, skips=None):
    """규칙대로 매매했을 때의 완료 거래, 보유, 내일 할 일.
    skips 목록을 주면 알림의 지정가(+5%)보다 높게 시작한 날은 사지 않고 거기에 적는다."""
    done, pos, pending = [], None, None
    for i in range(20, len(b)):
        day, o, h, l, c, _ = b[i]
        if pos and pos["exit_next"]:
            done.append(close(pos, day, o, "기한")); pos = None    # 청산 당일 종가부터 새 신호 확인
        elif pending and skips is not None and o > tick(pending["close"]*1.05):
            skips.append(dict(date=day, open=o, limit=tick(pending["close"]*1.05))); pending = None
        elif pending:
            stop = min(pending["low"]*.99, o*.97)
            pos = dict(date=day, price=o, low=pending["low"], stop=stop, target=o+3*pending["atr"], days=-1, exit_next=False)
            pending = None
        if pos:
            pos["days"] += 1
            if l <= pos["stop"]:
                done.append(close(pos, day, min(o, pos["stop"]) if pos["days"] else pos["stop"], "손절")); pos = None
            elif h >= pos["target"]:
                done.append(close(pos, day, max(o, pos["target"]), "익절")); pos = None
            elif pos["days"] >= HOLD: pos["exit_next"] = True
        if not pos and day >= start:
            k = bottom(b, i)
            if k is not None and c >= 1.15*b[k][3]:
                pending = dict(date=day, close=c, low=b[k][3], low_date=b[k][0], atr=atr(b, i))
    return done, pos, pending

def close(p, day, x, why):
    return dict(buy_date=p["date"], buy=p["price"], sell_date=day, sell=x, why=why, ret=x/p["price"]-1-COST)

def tick(p):
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100)):
        if p < lim: return int(p//t*t)
    return int(p//500*500)

def status(b, now, start=START):
    skips = []
    done, pos, pend = replay(b, start, skips)
    i = len(b)-1; k = bottom(b, i); a = atr(b, i)
    if pend:
        pend = {**pend, "limit": tick(pend["close"]*1.05), "stop": tick(pend["low"]*.99), "target": tick(pend["close"]+3*pend["atr"])}
    return dict(name=NAME, code=CODE, updated=now.strftime("%Y-%m-%d %H:%M"), date=b[i][0], close=b[i][4],
                change=b[i][4]/b[i-1][4]-1, rsi=round(rsi(b, i), 1), atr=round(a, 1), low20=min(x[3] for x in b[-20:]),
                bottom=b[k][3] if k is not None else None, trigger=b[k][3]*1.15 if k is not None else None,
                signal=pend, position=pos, trades=done, skips=skips, start=start)

def message(s, mode, today):
    won = lambda v: f"{v:,.0f}원"
    p, t = s["signal"], s["position"]
    if mode == "morning":
        if p: return "오늘 09:00 매수 예정", f"08:30~08:59 KRX 지정가 {won(p['limit'])}. 09:00에 체결 안 되면 취소. 손절 {won(p['stop'])}"
        if t and t["exit_next"]: return "오늘 09:00 기한 매도", "40거래일이 지났어요. 시초가 매도 예정"
        return None
    if s["date"] != today: return None                             # 휴장일
    if p: return "매수 신호", f"종가 {won(p['close'])} / 바닥 {won(p['low'])}. 내일 지정가 {won(p['limit'])} 이하, 손절 {won(p['stop'])}, 익절 약 {won(p['target'])}"
    if s["trades"] and s["trades"][-1]["sell_date"] == today:
        x = s["trades"][-1]; return f"모의매매 {x['why']}", f"{won(x['buy'])} → {won(x['sell'])} ({x['ret']:+.1%})"
    if t and t["date"] == today: return "모의매매 매수", f"시초가 {won(t['price'])}에 매수. 손절 {won(tick(t['stop']))}, 익절 {won(tick(t['target']))}"
    if s["skips"] and s["skips"][-1]["date"] == today:
        x = s["skips"][-1]; return "모의매매 미체결", f"시초가 {won(x['open'])}이 지정가 {won(x['limit'])}보다 높아 사지 않았어요"
    if t and t["exit_next"]: return "내일 기한 매도", "40거래일이 지났어요. 내일 시초가 매도 예정"
    return None

def push(title, body):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic: raise SystemExit("NTFY_TOPIC이 비어 있어 알림을 보내지 못했습니다")
    data = json.dumps(dict(topic=topic, title=f"{NAME} {title}", message=body, priority=4)).encode()
    urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", data=data, headers={"Content-Type": "application/json"}), timeout=20)

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "evening"
    if mode == "test":
        push("테스트 알림", "알림 연결이 됐어요. 매수 신호가 아닙니다."); raise SystemExit
    if mode == "fail":
        push("확인 실패", "오늘 신호 확인에 실패했어요. 자동 실행을 살펴보세요."); raise SystemExit
    now = datetime.now(KST)
    s = status(fetch(now), now)
    with open(OUT, "w", encoding="utf-8") as f: json.dump(s, f, ensure_ascii=False, indent=1)
    m = message(s, mode, f"{now:%Y%m%d}")
    print(m or "보낼 알림 없음")
    if m and "--dry" not in sys.argv: push(*m)
