#!/usr/bin/env python3
"""
Daily air quality summary for the siemreap.cloud Telegram channel.

Reads the last 24 full hours of outdoor PM2.5 (SEN55) from InfluxDB,
works out hourly averages, the 24-hour average, and the worst and
cleanest 3-hour blocks (so a short spike from one fire doesn't decide it), turns them into AQI the same way the site's sensor does,
then builds a short message.

  python3 daily_summary.py          dry run: print the message only
  python3 daily_summary.py --send   post it to the Telegram channel

Run by cron at 7:00 am Phnom Penh time. Exits with code 1 on any failure.
"""

import argparse
import csv
import io
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

# --- Settings --------------------------------------------------------------

HERE = Path(__file__).resolve().parent
APP_ENV = HERE.parent / ".env"          # InfluxDB settings, shared with the Flask app
TELEGRAM_ENV = HERE / "telegram.env"    # TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID

LOCAL_TZ = ZoneInfo("Asia/Phnom_Penh")
MIN_HOURS = 18          # don't post if fewer hours than this have data
BLOCK_HOURS = 3         # worst/cleanest = average of this many hours in a row
TIMEOUT = 15            # seconds, for every network request

# Same sensor the homepage shows (see INFLUX_ENTITIES in app/app.py).
# Note: the "μ" here is the Greek letter mu, exactly as Home Assistant writes it.
MEASUREMENT = "μg/m³"
ENTITY_ID = "environmental_outdoor_sen55_pm2_5"

# Temperature and humidity from the same outdoor SEN55 (measurement, entity_id)
TEMPERATURE = ("°C", "environmental_outdoor_sen55_temperature")
HUMIDITY = ("%", "environmental_outdoor_sen55_humidity")

# --- Message wording (edit here, e.g. to add Khmer) ------------------------

TEMPLATE = """{date}
Siem Reap air, last 24 hours
{emoji} {category}: AQI {aqi} (PM2.5 {pm25} µg/m³)
🔺 Worst: {worst_time} (AQI {worst})
🍃 Cleanest: {best_time} (AQI {best})
🌡️ Temperature: {temp}
💧 Humidity: {humidity}
Live: https://siemreap.cloud"""

# AQI categories, same cut-offs as the homepage (getAqiStatus in index.html).
# An AQI belongs to the first row whose top value it doesn't exceed.
CATEGORIES = [
    (50,  "🟢", "Good"),
    (100, "🟡", "Moderate"),
    (150, "🟠", "Unhealthy for Sensitive Groups"),
    (200, "🔴", "Unhealthy"),
    (300, "🟣", "Very Unhealthy"),
    (float("inf"), "🟤", "Hazardous"),
]


TEMP_RANGE = "{low}–{high} °C"       # e.g. 29–33 °C
HUMIDITY_RANGE = "{low}–{high}%"     # e.g. 58–75%
NO_DATA = "no data"


def date_label(dt):
    """Wednesday, 16 December 2026 (the morning the post goes out)."""
    d = dt.astimezone(LOCAL_TZ)
    return f"{d:%A}, {d.day} {d:%B %Y}"


def block_label(start):
    """9 pm–12 am: start of the block to its end, Phnom Penh time."""
    end = start + timedelta(hours=BLOCK_HOURS)
    return f"{hour_label(start.astimezone(LOCAL_TZ))}–{hour_label(end.astimezone(LOCAL_TZ))}"


def hour_label(dt):
    """7 pm, 12 am, etc."""
    h = dt.hour
    return f"{h % 12 or 12} {'am' if h < 12 else 'pm'}"

# ---------------------------------------------------------------------------

log = logging.getLogger("daily_summary")


def load_env(path):
    """Read KEY=VALUE lines from an env file into a dict."""
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def round_half_up(x):
    """Round to a whole number, halves going up (9.5 -> 10), like ESPHome does."""
    return int(x + 0.5)


def category_for(aqi):
    for top, emoji, name in CATEGORIES:
        if aqi <= top:
            return emoji, name


# PM2.5 to AQI, copied from ESPHome's aqi component (aqi_calculator.h),
# which calculates the AQI shown on the site. EPA 2024 breakpoints.
# Each row: (PM2.5 from, PM2.5 up to but not including, AQI from, AQI to)
PM25_TO_AQI = [
    (0.0,   9.1,   0,   50),
    (9.1,   35.5,  51,  100),
    (35.5,  55.5,  101, 150),
    (55.5,  125.5, 151, 200),
    (125.5, 225.5, 201, 300),
    (225.5, 500.4, 301, 500),
]


def pm25_to_aqi(pm):
    """Whole-number AQI for a PM2.5 value, same formula as ESPHome."""
    for c_lo, c_hi, a_lo, a_hi in PM25_TO_AQI:
        if pm < c_hi or c_hi == 500.4:          # last row catches everything above
            aqi = (pm - c_lo) * (a_hi - a_lo) / (c_hi - c_lo) + a_lo
            return round_half_up(min(max(aqi, 0), 500))


def run_flux(env, flux):
    """Send a Flux query to InfluxDB and return the result rows as dicts."""
    resp = requests.post(
        f"{env['INFLUX_URL']}/api/v2/query",
        params={"org": env["INFLUX_ORG"]},
        headers={"Authorization": f"Token {env['INFLUX_TOKEN']}",
                 "Accept": "application/csv"},
        json={"query": flux, "type": "flux",
              "dialect": {"header": True, "annotations": []}},
        timeout=TIMEOUT,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"InfluxDB returned HTTP {resp.status_code}")
    # Skip blank lines and repeated header rows between tables
    return [row for row in csv.DictReader(io.StringIO(resp.text))
            if row.get("_time") and row["_time"] != "_time"]


def utc_text(dt):
    return dt.strftime('%Y-%m-%dT%H:%M:%SZ')


def fetch_hourly(env, start, stop):
    """Return {hour start (UTC datetime): mean PM2.5} for each hour that has data."""
    flux = f'''
from(bucket: "{env['INFLUX_BUCKET']}")
  |> range(start: {utc_text(start)}, stop: {utc_text(stop)})
  |> filter(fn: (r) => r["_measurement"] == "{MEASUREMENT}")
  |> filter(fn: (r) => r["entity_id"] == "{ENTITY_ID}")
  |> filter(fn: (r) => r["_field"] == "value")
  |> aggregateWindow(every: 1h, fn: mean, createEmpty: false, timeSrc: "_start")
  |> keep(columns: ["_time", "_value"])
'''
    hourly = {}
    for row in run_flux(env, flux):
        t = datetime.fromisoformat(row["_time"].replace("Z", "+00:00"))
        hourly[t] = float(row["_value"])
    return hourly


def fetch_low_high(env, sensor, start, stop):
    """Lowest and highest single reading in the window, like the site's High/Low.
    Returns (low, high), or None if there's no data."""
    measurement, entity_id = sensor
    data = f'''from(bucket: "{env['INFLUX_BUCKET']}")
  |> range(start: {utc_text(start)}, stop: {utc_text(stop)})
  |> filter(fn: (r) => r["_measurement"] == "{measurement}")
  |> filter(fn: (r) => r["entity_id"] == "{entity_id}")
  |> filter(fn: (r) => r["_field"] == "value")
'''
    low = run_flux(env, data + "  |> min()")
    high = run_flux(env, data + "  |> max()")
    if not low or not high:
        return None
    return float(low[0]["_value"]), float(high[0]["_value"])


def range_text(pattern, low_high):
    if low_high is None:
        return NO_DATA
    low, high = low_high
    return pattern.format(low=round_half_up(low), high=round_half_up(high))


def block_averages(hourly):
    """{block start: average of BLOCK_HOURS hours in a row}.
    Only blocks where every hour has data, so a gap can't skew a block."""
    blocks = {}
    for t in hourly:
        hours = [t + timedelta(hours=i) for i in range(BLOCK_HOURS)]
        if all(h in hourly for h in hours):
            blocks[t] = sum(hourly[h] for h in hours) / BLOCK_HOURS
    return blocks


def build_message(hourly, temp, humidity, stop):
    # 24-hour average = mean of the hourly averages
    avg = sum(hourly.values()) / len(hourly)
    aqi = pm25_to_aqi(avg)
    emoji, category = category_for(aqi)   # category from the AQI shown

    # With at least 18 of 24 hours present there is always a full block,
    # but fall back to single hours just in case
    blocks = block_averages(hourly)
    if blocks:
        label = block_label
    else:
        blocks = hourly
        label = lambda t: hour_label(t.astimezone(LOCAL_TZ))
    worst_t = max(blocks, key=blocks.get)
    best_t = min(blocks, key=blocks.get)

    return TEMPLATE.format(
        date=date_label(stop),
        emoji=emoji,
        category=category,
        aqi=aqi,
        pm25=round_half_up(avg),
        worst_time=label(worst_t),
        worst=pm25_to_aqi(blocks[worst_t]),
        best_time=label(best_t),
        best=pm25_to_aqi(blocks[best_t]),
        temp=range_text(TEMP_RANGE, temp),
        humidity=range_text(HUMIDITY_RANGE, humidity),
    )


def send_telegram(token, chat_id, text):
    """Post the message. Never logs the token or the URL (which contains it)."""
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text,
                  # no big preview card for the siemreap.cloud link
                  "link_preview_options": {"is_disabled": True}},
            timeout=TIMEOUT,
        )
    except requests.RequestException as e:
        # Only the error type: the full error text can include the URL
        log.error("Telegram request failed: %s", type(e).__name__)
        return False

    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code == 200 and body.get("ok") is True:
        log.info("Posted to Telegram (message_id %s)", body.get("result", {}).get("message_id"))
        return True
    log.error("Telegram refused the post: HTTP %s, %s",
              resp.status_code, body.get("description", "no description"))
    return False


def main():
    parser = argparse.ArgumentParser(description="Daily PM2.5 summary for Telegram")
    parser.add_argument("--send", action="store_true", help="post to Telegram (default: dry run)")
    args = parser.parse_args()

    logging.basicConfig(stream=sys.stdout, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    # Window: the 24 full hours before the current hour, e.g. at 7:05 am
    # that's 7 am yesterday to 7 am today. Times sent to InfluxDB are UTC.
    stop = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = stop - timedelta(hours=24)
    log.info("Window %s to %s (Phnom Penh)",
             start.astimezone(LOCAL_TZ).strftime("%Y-%m-%d %H:%M"),
             stop.astimezone(LOCAL_TZ).strftime("%Y-%m-%d %H:%M"))

    try:
        env = load_env(APP_ENV)
        hourly = fetch_hourly(env, start, stop)
    except requests.RequestException as e:
        log.error("InfluxDB request failed: %s", type(e).__name__)
        return 1
    except (RuntimeError, KeyError, OSError, ValueError) as e:
        log.error("Could not read PM2.5 data: %s", e)
        return 1

    if len(hourly) < MIN_HOURS:
        log.error("Only %d of 24 hours have data (need %d); not posting", len(hourly), MIN_HOURS)
        return 1
    log.info("%d of 24 hours have data", len(hourly))

    # Temperature and humidity are extras: if they fail, post without them
    extras = {}
    for name, sensor in (("temperature", TEMPERATURE), ("humidity", HUMIDITY)):
        try:
            extras[name] = fetch_low_high(env, sensor, start, stop)
        except requests.RequestException as e:
            log.warning("Could not read %s: %s", name, type(e).__name__)
            extras[name] = None
        except (RuntimeError, ValueError) as e:
            log.warning("Could not read %s: %s", name, e)
            extras[name] = None
        if extras[name] is None:
            log.warning("No %s data; posting '%s' for it", name, NO_DATA)

    message = build_message(hourly, extras["temperature"], extras["humidity"], stop)

    if not args.send:
        print("--- dry run, not posted ---")
        print(message)
        return 0

    try:
        tg = load_env(TELEGRAM_ENV)
        token, chat_id = tg["TELEGRAM_BOT_TOKEN"], tg["TELEGRAM_CHAT_ID"]
    except (OSError, KeyError) as e:
        log.error("Could not read Telegram settings from %s: %s", TELEGRAM_ENV, type(e).__name__)
        return 1
    if not token or token.startswith("PASTE_") or not chat_id or chat_id.startswith("PASTE_"):
        log.error("Telegram settings in %s are still placeholders", TELEGRAM_ENV)
        return 1

    return 0 if send_telegram(token, chat_id, message) else 1


if __name__ == "__main__":
    sys.exit(main())
