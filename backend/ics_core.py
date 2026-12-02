"""ics_core.py: 7.4 local calendar import (.ics, RFC 5545 subset). Pure: no network, no storage, no new dependency.
Same rules as frontend/ics-core.js (Web) and Android calendar/IcsCore.kt; shared cases in tests/data/ics_cases.json.

* VEVENT: UID, SUMMARY, DESCRIPTION, LOCATION, DTSTART, DTEND or DURATION, RRULE (kept as text, expanded on demand).
* Times: DATE (all-day), UTC ("Z"), TZID resolved from the file's own VTIMEZONE (so every platform agrees without a tz
  database), floating local time. A TZID without a VTIMEZONE is kept as written and flagged ``tz_unresolved``.
* Text unescaping (\\n, \\, \\; \\,) and line unfolding. Problems are reported per event, never fatal for the file.
* ``key()``: duplicate detection (UID, else title + start + end).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

MAX_EVENTS = 5000
_DUR = re.compile(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
_DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def unfold(text: str) -> list[str]:
    out: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]
        elif raw.strip():
            out.append(raw)
    return out


def split_line(line: str) -> tuple[str, dict[str, str], str]:
    head, _, value = line.partition(":")
    parts = head.split(";")
    params = {}
    for p in parts[1:]:
        k, _, v = p.partition("=")
        params[k.upper()] = v.strip('"')
    return parts[0].upper(), params, value


def unescape(v: str) -> str:
    return re.sub(r"\\([nN\\;,])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v)


def parse_offset(s: str) -> int:
    """'+0530' -> 330 minutes."""
    s = s.strip()
    sign = -1 if s.startswith("-") else 1
    s = s.lstrip("+-")
    return sign * (int(s[:2]) * 60 + int(s[2:4]) + (int(s[4:6]) / 60 if len(s) >= 6 else 0))


def _local(v: str) -> datetime:
    return datetime.strptime(v[:15], "%Y%m%dT%H%M%S")


def _nth_weekday(year: int, month: int, byday: str) -> date:
    m = re.match(r"^([+-]?\d*)([A-Z]{2})$", byday)
    n = int(m.group(1)) if m and m.group(1) not in ("", "+", "-") else 1
    wd = _DAYS[m.group(2)] if m else 6
    if n > 0:
        d = date(year, month, 1)
        d += timedelta(days=(wd - d.weekday()) % 7)
        return d + timedelta(weeks=n - 1)
    last = (date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1))
    return last - timedelta(days=(last.weekday() - wd) % 7) - timedelta(weeks=-n - 1)


def _onsets(comp: dict[str, Any], year: int) -> list[datetime]:
    start = comp["dtstart"]
    rule = comp.get("rrule")
    if not rule:
        return [start]
    r = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    if r.get("FREQ") != "YEARLY" or "BYMONTH" not in r:
        return [start]
    out = []
    for y in (year - 1, year):
        if y < start.year:
            continue
        d = _nth_weekday(y, int(r["BYMONTH"]), r.get("BYDAY", "1SU"))
        out.append(datetime(d.year, d.month, d.day, start.hour, start.minute, start.second))
    return out


def tz_offset(tz: dict[str, Any], local: datetime) -> int:
    """UTC offset (minutes) of a local wall time in a VTIMEZONE: the latest transition onset at or before it."""
    best, best_off = None, None
    for comp in tz["components"]:
        for onset in _onsets(comp, local.year):
            if onset <= local and (best is None or onset > best):
                best, best_off = onset, comp["to"]
    if best_off is None:                                        # before every onset: the earliest component's "from" offset
        first = min(tz["components"], key=lambda c: c["dtstart"])
        return first["frm"]
    return best_off


def parse_duration(v: str) -> timedelta | None:
    m = _DUR.match(v.strip())
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(x) if x else 0 for x in m.groups()[1:])
    return sign * timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def _when(value: str, params: dict[str, str], tzs: dict[str, dict]) -> dict[str, Any]:
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", value.strip()):
        d = datetime.strptime(value.strip()[:8], "%Y%m%d").date()
        return {"all_day": True, "date": d.isoformat()}
    v = value.strip()
    loc = _local(v)
    if v.endswith("Z"):
        return {"all_day": False, "local": loc.isoformat(), "offset": 0, "utc": int(loc.replace(tzinfo=timezone.utc).timestamp() * 1000), "tzid": "UTC"}
    tzid = params.get("TZID")
    if tzid and tzid in tzs:
        off = tz_offset(tzs[tzid], loc)
        utc = loc - timedelta(minutes=off)
        return {"all_day": False, "local": loc.isoformat(), "offset": off, "utc": int(utc.replace(tzinfo=timezone.utc).timestamp() * 1000), "tzid": tzid}
    return {"all_day": False, "local": loc.isoformat(), "offset": None, "utc": None, "tzid": tzid, "tz_unresolved": bool(tzid)}


def key(ev: dict[str, Any]) -> str:
    if ev.get("uid"):
        return "uid:" + ev["uid"]
    return "h:" + "|".join([ev.get("title", "").lower().strip(), str(ev.get("start")), str(ev.get("end"))])


def parse(text: str) -> dict[str, Any]:
    lines = unfold(text or "")
    if not lines or not any(l.upper().startswith("BEGIN:VCALENDAR") for l in lines):
        return {"events": [], "errors": [{"index": None, "message": "This file isn't an iCalendar (.ics) file."}], "name": None}
    tzs: dict[str, dict] = {}
    events: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    stack: list[str] = []
    cur: dict[str, Any] = {}
    comp: dict[str, Any] = {}
    tz: dict[str, Any] = {}
    name = None
    n = 0
    for line in lines:
        prop, params, value = split_line(line)
        if prop == "BEGIN":
            stack.append(value.upper())
            if value.upper() == "VEVENT":
                cur = {"props": []}
            elif value.upper() == "VTIMEZONE":
                tz = {"id": None, "components": []}
            elif value.upper() in ("STANDARD", "DAYLIGHT") and "VTIMEZONE" in stack:
                comp = {}
            continue
        if prop == "END":
            top = stack.pop() if stack else None
            if top == "VEVENT":
                n += 1
                ev, err = _event(cur, tzs, n)
                if err:
                    errors.append(err)
                elif ev:
                    events.append(ev)
                if len(events) >= MAX_EVENTS:
                    errors.append({"index": n, "message": f"Only the first {MAX_EVENTS} events were read."})
                    break
            elif top in ("STANDARD", "DAYLIGHT") and comp.get("dtstart") is not None:
                tz["components"].append(comp)
            elif top == "VTIMEZONE" and tz.get("id") and tz["components"]:
                tzs[tz["id"]] = tz
            continue
        where = stack[-1] if stack else None
        if where == "VEVENT":
            cur["props"].append((prop, params, value))
        elif where == "VTIMEZONE" and prop == "TZID":
            tz["id"] = value.strip()
        elif where in ("STANDARD", "DAYLIGHT"):
            if prop == "DTSTART":
                comp["dtstart"] = _local(value.strip())
            elif prop == "TZOFFSETTO":
                comp["to"] = parse_offset(value)
            elif prop == "TZOFFSETFROM":
                comp["frm"] = parse_offset(value)
            elif prop == "RRULE":
                comp["rrule"] = value.strip()
        elif where == "VCALENDAR" and prop == "X-WR-CALNAME":
            name = unescape(value)
    for c in (t for z in tzs.values() for t in z["components"]):
        c.setdefault("frm", c.get("to", 0)); c.setdefault("to", c.get("frm", 0))
    return {"events": events, "errors": errors, "name": name}


def _event(cur: dict[str, Any], tzs: dict[str, dict], n: int) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    p: dict[str, tuple[dict[str, str], str]] = {}
    for prop, params, value in cur["props"]:
        p.setdefault(prop, (params, value))
    if "RECURRENCE-ID" in p:
        return None, {"index": n, "message": "A changed occurrence of a repeating event was skipped (the series itself is imported)."}
    if "DTSTART" not in p:
        return None, {"index": n, "message": "An event without a start time was skipped."}
    try:
        start = _when(p["DTSTART"][1], p["DTSTART"][0], tzs)
        if "DTEND" in p:
            end = _when(p["DTEND"][1], p["DTEND"][0], tzs)
        elif "DURATION" in p and parse_duration(p["DURATION"][1]) is not None:
            end = _shift(start, parse_duration(p["DURATION"][1]))
        else:
            end = _shift(start, timedelta(days=1) if start["all_day"] else timedelta(0))
    except (ValueError, KeyError) as e:
        return None, {"index": n, "message": f"An event with an unreadable date was skipped ({type(e).__name__})."}
    title = unescape(p.get("SUMMARY", ({}, ""))[1]).strip() or "(no title)"
    ev = {"uid": p.get("UID", ({}, ""))[1].strip() or None, "title": title[:300],
          "description": unescape(p.get("DESCRIPTION", ({}, ""))[1])[:5000], "location": unescape(p.get("LOCATION", ({}, ""))[1])[:300],
          "all_day": start["all_day"], "start": start.get("date") or start["local"], "end": end.get("date") or end["local"],
          "start_utc": start.get("utc"), "end_utc": end.get("utc"), "offset": start.get("offset"), "tzid": start.get("tzid"),
          "tz_unresolved": bool(start.get("tz_unresolved")), "rrule": p.get("RRULE", ({}, None))[1]}
    if ev["end_utc"] is not None and ev["start_utc"] is not None and ev["end_utc"] < ev["start_utc"]:
        return None, {"index": n, "message": f"\"{title}\" ends before it starts and was skipped."}
    ev["key"] = key(ev)
    return ev, None


def _shift(w: dict[str, Any], d: timedelta) -> dict[str, Any]:
    if w["all_day"]:
        return {"all_day": True, "date": (date.fromisoformat(w["date"]) + d).isoformat()}
    loc = datetime.fromisoformat(w["local"]) + d
    return {**w, "local": loc.isoformat(), "utc": None if w.get("utc") is None else w["utc"] + int(d.total_seconds() * 1000)}


def expand(ev: dict[str, Any], limit: int = 20, until: str | None = None) -> list[str]:
    """Occurrence starts (local wall time / date strings) of an event, the first [limit] ones (DAILY/WEEKLY/MONTHLY/YEARLY,
    INTERVAL, COUNT, UNTIL, BYDAY for WEEKLY). A non-repeating event has one occurrence."""
    first = ev["start"]
    if not ev.get("rrule"):
        return [first]
    r = dict(x.split("=", 1) for x in ev["rrule"].split(";") if "=" in x)
    freq, interval = r.get("FREQ", ""), max(1, int(r.get("INTERVAL", "1")))
    count = int(r["COUNT"]) if r.get("COUNT", "").isdigit() else None
    stop = r.get("UNTIL") or (until.replace("-", "") if until else None)
    is_date = ev["all_day"]
    base = datetime.fromisoformat(first if not is_date else first + "T00:00:00")
    fmt = (lambda d: d.date().isoformat()) if is_date else (lambda d: d.isoformat())
    stop_dt = datetime.strptime(stop[:8], "%Y%m%d") + timedelta(days=1) if stop else None
    out: list[str] = []
    days = sorted(_DAYS[x[-2:]] for x in r.get("BYDAY", "").split(",") if x[-2:] in _DAYS) if freq == "WEEKLY" else []
    i = 0
    while len(out) < limit and i < 5000:
        if freq == "DAILY":
            cands = [base + timedelta(days=i * interval)]
        elif freq == "WEEKLY":
            week = base + timedelta(weeks=i * interval)
            monday = (week - timedelta(days=week.weekday())).replace(hour=base.hour, minute=base.minute, second=base.second)
            cands = [monday + timedelta(days=d) for d in days] if days else [week]
        elif freq == "MONTHLY":
            y, m = divmod(base.month - 1 + i * interval, 12)
            try:
                cands = [base.replace(year=base.year + y, month=m + 1)]
            except ValueError:
                cands = []                                      # e.g. the 31st in a shorter month: skipped (RFC 5545)
        elif freq == "YEARLY":
            try:
                cands = [base.replace(year=base.year + i * interval)]
            except ValueError:
                cands = []
        else:
            return [first]
        for c in cands:
            if c < base:
                continue
            if stop_dt and c >= stop_dt:
                return out
            out.append(fmt(c))
            if (count and len(out) >= count) or len(out) >= limit:
                return out
        i += 1
    return out
