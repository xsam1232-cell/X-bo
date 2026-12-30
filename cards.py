import re
import time

RE = re.compile(r"^(\d{13,19})\D+(\d{1,2})\D+(\d{2,4})\D+(\d{3,4})$")


def luhn(n: str) -> bool:
    s = 0
    for i, ch in enumerate(reversed(n)):
        d = int(ch)
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        s += d
    return s % 10 == 0


def _build(num, mm, yy, cvv):
    mm = mm.zfill(2)
    if len(yy) == 4:
        yy = yy[2:]
    if not (num.isdigit() and mm.isdigit() and yy.isdigit() and cvv.isdigit()):
        return None
    if not (13 <= len(num) <= 19) or len(yy) != 2 or len(cvv) not in (3, 4):
        return None
    if not (1 <= int(mm) <= 12):
        return None
    if not luhn(num):
        return None
    now = time.gmtime()
    if (2000 + int(yy), int(mm)) < (now.tm_year, now.tm_mon):
        return None
    return {"num": num, "mm": mm, "yy": yy, "cvv": cvv, "bin": num[:6],
            "s": f"{num}|{mm}|{yy}|{cvv}"}


def parse(raw: str):
    s = re.sub(r"\s+", "", (raw or "").strip())
    if not s:
        return None
    m = RE.match(s)
    if m:
        return _build(*m.groups())
    d = re.sub(r"\D", "", s)
    if not (18 <= len(d) <= 23):
        return None
    if len(d) >= 21:
        return _build(d[:-8], d[-8:-6], d[-6:-4], d[-4:])
    return _build(d[:-7], d[-7:-5], d[-5:-3], d[-3:])


def parse_many(raw: str, cap: int = 5000) -> list:
    out = []
    for line in re.split(r"[\r\n,;]+", raw or ""):
        c = parse(line)
        if c:
            out.append(c)
            if len(out) >= cap:
                break
    return out