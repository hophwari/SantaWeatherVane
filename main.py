# Santa Weather Vane
import argparse
import json
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from Hue.HueSwitch import HueSwitch
from OpenMeteo.OpenMeteo import get_weather, get_next_hour_gust, get_next_hour_windspeed


class DashboardState:
    def __init__(self):
        self._lock = threading.Lock()
        self._values = {
            "updated_at": None,
            "temperature_c": None,
            "weather_code": None,
            "current_windspeed_kmh": None,
            "next_hour_windspeed_kmh": None,
            "next_hour_gust_kmh": None,
            "wind_limit_kmh": None,
            "switch_on": None,
            "time_window": None,
            "time_window_active": False,
            "error": None,
        }

    def update(self, values):
        with self._lock:
            self._values.update(values)

    def snapshot(self):
        with self._lock:
            return dict(self._values)


class DashboardHandler(BaseHTTPRequestHandler):
    state: DashboardState

    def do_GET(self):
        if self.path == "/":
            content = DASHBOARD_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
        elif self.path == "/api/status":
            content = json.dumps(self.state.snapshot()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
        else:
            self.send_error(404)
            return

        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#123b2a">
  <title>Santa Weather Vane</title>
  <style>
    :root { color-scheme: dark; font-family: system-ui, sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; color: #fff8e7; background:
      radial-gradient(ellipse at top, #286246 0, #123b2a 45%, #09251b 100%); }
    main { width: min(960px, 100%); margin: auto; padding: 48px 22px; }
    header { text-align: center; margin-bottom: 34px; }
    .kicker { color: #f3c969; letter-spacing: .18em; text-transform: uppercase; font-size: .8rem; }
    h1 { margin: 8px 0; font-family: Georgia, serif; font-size: clamp(2.4rem, 8vw, 4.5rem); }
    header p, .schedule, footer { color: #d4e2d7; }
    .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px; }
    .card { padding: 22px; border: 1px solid #ffffff24; border-radius: 18px;
      background: #ffffff0c; box-shadow: 0 12px 35px #071b1433; }
    .card h2 { margin: 0; color: #f3c969; font-size: .9rem; letter-spacing: .08em; text-transform: uppercase; }
    .value { margin: 14px 0 2px; font-size: 2rem; font-weight: 700; }
    .detail { color: #d4e2d7; min-height: 1.5em; }
    .badge { display: inline-block; padding: 7px 12px; border-radius: 99px;
      background: #c52f3d; font-weight: 700; }
    .badge.on, .badge.active { background: #2c8151; }
    .schedule { margin-top: 22px; padding: 18px 22px; border-left: 3px solid #c52f3d;
      background: #ffffff0c; border-radius: 0 12px 12px 0; }
    #error { margin-top: 16px; color: #ffd7d7; }
    footer { margin-top: 28px; text-align: center; font-size: .9rem; }
    .snow { color: #fff; }
  </style>
</head>
<body>
  <main>
    <header>
      <div class="kicker">❄ North Pole Field Station ❄</div>
      <h1>Santa Weather Vane</h1>
    </header>
    <section class="cards" aria-label="Live status">
      <article class="card"><h2>Weather</h2>
        <div class="value" id="temperature">--</div>
        <div class="detail" id="current-wind">Waiting for forecast…</div>
      </article>
      <article class="card"><h2>Next hour</h2>
        <div class="value" id="gust">--</div>
        <div class="detail" id="wind-speed">Wind speed: --</div>
        <div class="detail" id="wind-limit">Switch limit: --</div>
      </article>
      <article class="card"><h2>Santa switch</h2>
        <div class="value"><span id="santa-icon" aria-hidden="true">🎅❔</span>
          <span class="badge" id="switch-state">Waiting</span></div>
        <div class="detail" id="switch-detail">Hue status</div>
      </article>
      <article class="card"><h2>Time window</h2>
        <div class="value" id="window-state">--</div>
        <div class="detail" id="window-detail">Current schedule status</div>
      </article>
      <article class="card"><h2>Conditions</h2>
        <div class="value" id="weather-icon">--</div>
        <div class="detail" id="weather-code">Weather code: --</div>
      </article>
    </section>
    <section class="schedule">
      <strong>Santa's schedule</strong><br>
      Every day: 07:00–09:00 and 16:00–22:00 · Weekends and Dec 24–26 also: 10:00–16:00
    </section>
    <div id="error" role="status"></div>
    <footer><span class="snow">✦</span> Last updated: <span id="updated">not yet</span>
      · Refreshes automatically <span class="snow">✦</span></footer>
  </main>
  <script>
    const show = (id, value) => { document.getElementById(id).textContent = value; };
    function weatherIcon(code) {
      if (code == null) return { icon: '--', label: 'Unknown' };
      if (code === 0) return { icon: '☀️', label: 'Clear sky' };
      if (code === 1) return { icon: '🌤️', label: 'Mostly clear' };
      if (code === 2) return { icon: '⛅', label: 'Partly cloudy' };
      if (code === 3) return { icon: '☁️', label: 'Overcast' };
      if ([45, 48].includes(code)) return { icon: '🌫️', label: 'Fog' };
      if ([51, 53, 55, 56, 57].includes(code)) return { icon: '🌦️', label: 'Drizzle' };
      if ([61, 63, 65, 66, 67].includes(code)) return { icon: '🌧️', label: 'Rain' };
      if ([71, 73, 75, 77].includes(code)) return { icon: '🌨️', label: 'Snow' };
      if ([80, 81, 82].includes(code)) return { icon: '🌦️', label: 'Rain showers' };
      if ([85, 86].includes(code)) return { icon: '🌨️', label: 'Snow showers' };
      if ([95, 96, 99].includes(code)) return { icon: '⛈️', label: 'Thunderstorm' };
      return { icon: '❔', label: 'Unknown conditions' };
    }
    async function refresh() {
      try {
        const response = await fetch('/api/status', { cache: 'no-store' });
        if (!response.ok) throw new Error(`Status request failed (${response.status})`);
        const data = await response.json();
        show('temperature', data.temperature_c == null ? '--' : `${data.temperature_c} °C`);
        const conditions = weatherIcon(data.weather_code);
        show('weather-icon', conditions.icon);
        show('weather-code', data.weather_code == null ?
          'Weather code: --' : `${conditions.label} · Code ${data.weather_code}`);
        show('current-wind', data.current_windspeed_kmh == null ? 'Current wind: --' :
          `Current wind: ${data.current_windspeed_kmh} km/h`);
        show('gust', data.next_hour_gust_kmh == null ? '--' : `${data.next_hour_gust_kmh} km/h gust`);
        show('wind-speed', data.next_hour_windspeed_kmh == null ? 'Wind speed: --' :
          `Wind speed: ${data.next_hour_windspeed_kmh} km/h`);
        show('wind-limit', data.wind_limit_kmh == null ? 'Switch limit: --' :
          `Switch limit: ${data.wind_limit_kmh} km/h gust`);
        const switchState = document.getElementById('switch-state');
        show('santa-icon', data.switch_on == null ? '🎅❔' : data.switch_on ? '🎅😊' : '🎅💤');
        switchState.textContent = data.switch_on == null ? 'Unknown' : data.switch_on ? 'ON' : 'OFF';
        switchState.className = `badge ${data.switch_on ? 'on' : ''}`;
        show('switch-detail', data.switch_on == null ? 'Hue status unavailable' :
          'Reported by your Hue Bridge');
        show('window-state', data.time_window_active ? 'Active' : 'Inactive');
        const windowState = document.getElementById('window-state');
        windowState.style.color = data.time_window_active ? '#8ee0a8' : '#d4e2d7';
        show('window-detail', data.time_window || 'Schedule status unavailable');
        show('updated', data.updated_at || 'not yet');
        show('error', data.error ? `Santa's status needs attention: ${data.error}` : '');
      } catch (error) {
        show('error', `Dashboard could not refresh: ${error.message}`);
      }
    }
    refresh();
    setInterval(refresh, 60000);
  </script>
</body>
</html>
"""


def start_dashboard(state):
    handler = type("StatefulDashboardHandler", (DashboardHandler,), {"state": state})
    server = ThreadingHTTPServer(("0.0.0.0", 5004), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print("Dashboard available at http://localhost:5004")
    return server


def get_time_window_status(now=None):
    now = now or datetime.now()
    hour = now.hour
    weekday = now.weekday()
    holiday = (now.month, now.day) in {(12, 24), (12, 25), (12, 26)}

    if 7 <= hour < 9:
        label = "Morning window (07:00–09:00)"
    elif 16 <= hour < 22:
        label = "Evening window (16:00–22:00)"
    elif (weekday >= 5 or holiday) and 10 <= hour < 16:
        label = "Weekend/holiday window (10:00–16:00)"
    else:
        label = "Outside active time window"

    return {"active": label != "Outside active time window", "label": label}


def load_env_file():
    env_file = Path(__file__).resolve().parent / ".env"
    values = {}

    if not env_file.is_file():
        return values

    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value

    return values


def apply_wind_logic(windgust, windlimit, hue):
    """
    Turns a Hue light on/off based on time window and wind gust threshold.

    Time windows:
      - 07:00 to 09:00
      - 16:00 to 22:00
    """

    now = datetime.now()

    weekday_names = ["Mon", "Tues", "Weds", "Thurs", "Fri", "Sat", "Sun"]
    weekday_str = weekday_names[now.weekday()]

    in_time_window = get_time_window_status(now)["active"]

    # Get Current State of Switch
    switch_state = hue.get_state()
    if "error" in switch_state:
        raise RuntimeError(switch_state["error"])
    current_state = switch_state["on"]
    print (f"Current State: {current_state}")

    if in_time_window:
        print(f"Within time window at {now.strftime('%H:%M')} on day {weekday_str}.")

        if windgust < windlimit:
            result = hue.turn_on()
            print("Wind OK — turning Santa ON.")
            return result
        else:
            result = hue.turn_off()
            print("Wind too high — turning Santa OFF.")
            return result

    else:
        if current_state:
            result = hue.turn_off()
            print(f"Outside active time window at {now.strftime('%H:%M')} — turning Santa OFF.")
            return result
        else:
            print(f"Outside active time window at {now.strftime('%H:%M')}. Doing nothing.")

        return None


def main():

    env = load_env_file()
    parser = argparse.ArgumentParser(description="Get current weather data from Open-Meteo.")
    parser.add_argument("--lat", type=float, default=env.get("LAT"), required="LAT" not in env, help="Latitude coordinate")
    parser.add_argument("--lon", type=float, default=env.get("LON"), required="LON" not in env, help="Longitude coordinate")
    parser.add_argument("--windlimit", type=float, default=env.get("WINDLIMIT"), required="WINDLIMIT" not in env, help="Wind gust limit in km/h")
    parser.add_argument("--bridge", type=str, default=env.get("BRIDGE"), required="BRIDGE" not in env, help="Hue Bridge IP address")
    parser.add_argument("--user", type=str, default=env.get("HUE_USER"), required="HUE_USER" not in env, help="Hue Bridge username")
    parser.add_argument("--lightname", type=str, default=env.get("LIGHTNAME"), required="LIGHTNAME" not in env, help="Hue light name")
    args = parser.parse_args()

    BRIDGE_IP = args.bridge
    USERNAME = args.user
    NAME = args.lightname
    LIGHT_ID = HueSwitch.find_light_by_name(BRIDGE_IP, USERNAME, NAME)

    hue = HueSwitch(BRIDGE_IP, USERNAME, LIGHT_ID)
    dashboard_state = DashboardState()
    start_dashboard(dashboard_state)

    while True:

        now = datetime.now()
        print(f"Time: {now}")

        try:
            weather = get_weather(args.lat, args.lon)
            if "error" in weather:
                raise RuntimeError(weather["error"])

            windspeed = get_next_hour_windspeed(weather)["windspeed_kmh"]
            windgust  = get_next_hour_gust(weather)["wind_gust_kmh"]
            current_weather = weather.get("current_weather", {})

            print(f"Wind Speed:  {windspeed}")
            print(f"Wind Speed Gust:  {windgust}")
            print(f"Wind Gust Limit:  {args.windlimit}")

            action_result = apply_wind_logic(windgust, args.windlimit, hue)
            if isinstance(action_result, dict) and "error" in action_result:
                raise RuntimeError(action_result["error"])

            switch_state = hue.get_state()
            if "error" in switch_state:
                raise RuntimeError(switch_state["error"])
            switch_on = switch_state.get("on")

            window = get_time_window_status()
            dashboard_state.update({
                "updated_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
                "temperature_c": current_weather.get("temperature"),
                "weather_code": current_weather.get("weathercode"),
                "current_windspeed_kmh": current_weather.get("windspeed"),
                "next_hour_windspeed_kmh": windspeed,
                "next_hour_gust_kmh": windgust,
                "wind_limit_kmh": args.windlimit,
                "switch_on": switch_on,
                "time_window": window["label"],
                "time_window_active": window["active"],
                "error": None,
            })
        except Exception as error:
            print(f"Error updating weather and switch status: {error}")
            dashboard_state.update({"error": str(error)})

        print(f"Sleeping...")

        time.sleep(600)  # 600 seconds = 10 minutes


if __name__ == "__main__":
    main()

