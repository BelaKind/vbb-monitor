from flask import Flask, jsonify, send_from_directory, request
from dotenv import load_dotenv
import requests
import os
import time
import json

load_dotenv()

app = Flask(__name__, static_folder="static")

API_BASE   = "https://vbb-demo.demo2.hafas.cloud/api/fahrinfo/latest"
VBB_KEY    = os.environ.get("VBB_KEY")
CACHE_FILE = os.path.join(os.path.dirname(__file__), "cache.json")

def _parse_dt(date, t):
    from datetime import datetime, timezone, timedelta
    dt = datetime.strptime(f"{date} {t}", "%Y-%m-%d %H:%M:%S")
    return dt.replace(tzinfo=timezone(timedelta(hours=2)))

def _normalize(hafas):
    result = []
    for d in hafas.get("Departure", []):
        prod    = d.get("ProductAtStop", {})
        icon    = prod.get("icon", {})
        bg      = icon.get("backgroundColor", {}).get("hex", "#333")
        fg      = icon.get("foregroundColor", {}).get("hex", "#fff")
        planned = _parse_dt(d["date"], d["time"])
        rt_time = d.get("rtTime")
        rt_date = d.get("rtDate")
        actual  = _parse_dt(rt_date, rt_time) if rt_time else planned
        delay   = int((actual - planned).total_seconds())
        result.append({
            "line":        {"name": prod.get("name", "?"), "color": {"bg": bg, "fg": fg}},
            "direction":   d.get("direction", "?"),
            "plannedWhen": planned.isoformat(),
            "when":        actual.isoformat(),
            "delay":       delay,
            "platform":    d.get("track"),
        })
    return {"departures": result}

def _load_cache():
    try:
        with open(CACHE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}

def _save_cache(cache):
    try:
        with open(CACHE_FILE, "w") as f:
            json.dump(cache, f)
    except Exception:
        pass

_cache = _load_cache()

STOPS = {
    "Wilhelmshorst, Goetheplatz": "900220743",
    "Alexanderplatz":             "900100003",
    "Hauptbahnhof":               "900003201",
    "Ostbahnhof":                 "900120005",
    "Frankfurwer Allee":          "900120003",
    "Bahnhof Wilhelmshorst":      "900220006"
}

@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/api/departures")
def departures():
    stop_id  = request.args.get("stop", "900100003")
    duration = request.args.get("duration", 40, type=int)
    params = {"id": stop_id, "duration": duration, "maxJourneys": 20, "format": "json"}
    if VBB_KEY:
        params["accessId"] = VBB_KEY

    try:
        r = requests.get(f"{API_BASE}/departureBoard", params=params, timeout=15)
        r.raise_for_status()
        data = _normalize(r.json())
        _cache[stop_id] = {"data": data, "ts": time.time()}
        _save_cache(_cache)
        return jsonify(data)
    except Exception:
        if stop_id in _cache:
            cached = _cache[stop_id]
            age = int((time.time() - cached["ts"]) / 60)
            cached["data"]["_cached"] = f"API nicht erreichbar — Daten von vor {age} Min"
            return jsonify(cached["data"])
        return jsonify({"error": "API nicht erreichbar, kein Cache vorhanden"}), 504

@app.route("/api/stops")
def stops():
    return jsonify(STOPS)

if __name__ == "__main__":
    app.run(debug=True, port=5001)
