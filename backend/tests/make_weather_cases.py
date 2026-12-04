"""8.11: writes tests/data/weather_cases.json from the Python reference (weather_core.reply), after hand-checked asserts.
Android intel/WeatherCore.kt is checked against the same cases."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import weather_core as w  # noqa: E402

D = {"place": "Delhi, India", "observed": "2026-12-03T14:00", "units": {"temp": "°C", "wind": "km/h"},
     "current": {"temp": 24.0, "feels": 25.3, "code": 2, "humidity": 41, "wind": 9.4, "precip": 0.0},
     "daily": [{"date": "2026-12-03", "min": 12.1, "max": 26.0, "code": 3, "rain": 10}, {"date": "2026-12-04", "min": 11.0, "max": 24.5, "code": 61, "rain": 70}],
     "hourly": [{"time": "2026-12-03T%02d:00" % h, "rain": (h - 10) * 3 if h > 10 else 0} for h in range(24)]
               + [{"time": "2026-12-04T%02d:00" % h, "rain": 60} for h in range(24)]}
EMPTY = {"place": "Nowhere", "current": {}, "daily": [], "hourly": []}
PARTIAL = {"place": "Pune, India", "observed": "bad", "current": {"temp": 27.4, "code": 999}, "daily": [{"date": "2026-11-18", "min": 17.9, "max": 30.1, "rain": None}]}

r = w.reply("What is the weather in Delhi today?", D)
assert r.startswith("Weather in **Delhi, India**\n\n**Now:** 24°C, feels like 25.3°C, partly cloudy, humidity 41%, wind 9.4 km/h.\n**Today:** 12.1–26°C, overcast, chance of rain 10%.")
assert r.endswith("_Weather data by Open-Meteo.com (CC BY 4.0), updated 14:00 local time._") and "http" not in r       # never a link to go elsewhere
assert "**This evening (5–10 pm):** chance of rain up to 36%, so rain is possible." in w.reply("Will it rain in the evening?", D)   # max of 17..22 = 36
assert w.reply("kal baarish hogi?", D).split("\n\n")[1] == "**Tomorrow:** 11–24.5°C, light rain, chance of rain 70%.\nSo rain is likely tomorrow."
assert "**Tomorrow evening (5–10 pm):** chance of rain up to 60%" in w.reply("weather tomorrow evening", D)
assert w.reply("weather?", EMPTY) == ""
assert w.reply("weather in pune", PARTIAL) == "Weather in **Pune, India**\n\n**Now:** 27.4°C.\n**Today:** 17.9–30.1°C.\n\n_Weather data by Open-Meteo.com (CC BY 4.0)._"
QS = ["What is the weather in Delhi today?", "Will it rain in the evening?", "kal baarish hogi?", "weather tomorrow evening", "aaj raat ka mausam",
      "Do I need an umbrella today?", "How hot is it?", "weather?"]
out = {"cases": [{"q": q, "data": d, "want": w.reply(q, d)} for q in QS for d in (D, PARTIAL)] + [{"q": "weather?", "data": EMPTY, "want": ""}]}
(HERE / "data" / "weather_cases.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print("weather_cases.json:", len(out["cases"]))
