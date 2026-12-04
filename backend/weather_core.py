"""8.11 weather answers written by the app from live data (Open-Meteo), not by the model.

Why: a small model given the weather data could still write "check weather.com" (reported on Android) or round numbers
wrongly. A question that is only about the weather is answered from the data itself: instant, exact, with the source and
the observation time, and never a link to go somewhere else. Pure rules; same output as Android intel/WeatherCore.kt
(backend/tests/data/weather_cases.json).

data = {"place": "Delhi, India", "observed": "2026-12-03T14:00", "units": {"temp": "°C", "wind": "km/h"},
        "current": {"temp", "feels", "code", "humidity", "wind", "precip"},
        "daily": [{"date", "min", "max", "code", "rain"}, ...],          # today first
        "hourly": [{"time": "YYYY-MM-DDTHH:MM", "rain": int}, ...]}       # rain probability %, local time
"""
from __future__ import annotations

import re
from typing import Any

WMO = {0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "freezing fog", 51: "light drizzle",
       53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
       66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers",
       81: "showers", 82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm", 96: "thunderstorm with hail",
       99: "thunderstorm with heavy hail"}
SOURCE = "Weather data by Open-Meteo.com (CC BY 4.0)"
_TOMORROW = re.compile(r"\b(tomorrow|kal)\b", re.I)
_EVENING = re.compile(r"\b(evening|tonight|night|shaam|sham|raat)\b", re.I)
_RAIN = re.compile(r"\b(rain|raining|rainy|umbrella|shower|showers|drizzle|storm|baarish|barish)\b", re.I)


def _n(v: Any) -> str:
    """A number as the source gave it, without a trailing .0."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _likely(p: int | None) -> str:
    if p is None:
        return ""
    return "rain is unlikely" if p < 20 else "rain is possible" if p < 50 else "rain is likely" if p < 80 else "rain is very likely"


def _evening_rain(hourly: list[dict[str, Any]], date: str) -> int | None:
    vals = [h["rain"] for h in hourly if str(h.get("time", "")).startswith(date) and 17 <= int(str(h["time"])[11:13]) <= 22 and h.get("rain") is not None]
    return max(vals) if vals else None


def reply(question: str, data: dict[str, Any]) -> str:
    u = data.get("units") or {}
    t, w = u.get("temp", "°C"), u.get("wind", "km/h")
    cur, daily, hourly = data.get("current") or {}, data.get("daily") or [], data.get("hourly") or []
    q = str(question or "")
    tomorrow, evening, rain = bool(_TOMORROW.search(q)), bool(_EVENING.search(q)), bool(_RAIN.search(q))
    lines = []
    day = daily[1] if tomorrow and len(daily) > 1 else (daily[0] if daily else None)
    if not tomorrow:
        now = [f"{_n(cur['temp'])}{t}" if cur.get("temp") is not None else None,
               f"feels like {_n(cur['feels'])}{t}" if cur.get("feels") is not None else None,
               WMO.get(cur.get("code")), f"humidity {_n(cur['humidity'])}%" if cur.get("humidity") is not None else None,
               f"wind {_n(cur['wind'])} {w}" if cur.get("wind") is not None else None]
        now = [x for x in now if x]
        if now:
            lines.append("**Now:** " + ", ".join(now) + ".")
    if day:
        label = "Tomorrow" if tomorrow else "Today"
        bits = [f"{_n(day['min'])}–{_n(day['max'])}{t}" if day.get("min") is not None and day.get("max") is not None else None,
                WMO.get(day.get("code")), f"chance of rain {day['rain']}%" if day.get("rain") is not None else None]
        lines.append(f"**{label}:** " + ", ".join(x for x in bits if x) + ".")
    if evening and day:
        ev = _evening_rain(hourly, str(day.get("date", "")))
        if ev is not None:
            when = "Tomorrow evening" if tomorrow else "This evening"
            lines.append(f"**{when} (5–10 pm):** chance of rain up to {ev}%, so {_likely(ev)}.")
    elif rain and day and day.get("rain") is not None:
        lines.append(f"So {_likely(day['rain'])} {'tomorrow' if tomorrow else 'today'}.")
    if not lines:
        return ""
    head = f"Weather in **{data.get('place') or 'your city'}**"
    obs = str(data.get("observed") or "")
    foot = f"_{SOURCE}" + (f", updated {obs[11:16]} local time" if len(obs) >= 16 else "") + "._"
    return head + "\n\n" + "\n".join(lines) + "\n\n" + foot
