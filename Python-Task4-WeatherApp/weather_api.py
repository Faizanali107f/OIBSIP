"""
OpenWeatherMap client and response parsing.

Kept separate from the GUI so it can be tested without a network connection.
Free-tier endpoints only:
  - /data/2.5/weather   current conditions
  - /data/2.5/forecast  5-day forecast in 3-hour steps
"""

import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import requests

BASE_URL = "https://api.openweathermap.org/data/2.5"
ICON_URL = "https://openweathermap.org/img/wn/{code}@2x.png"
IP_LOOKUP_URL = "https://ipinfo.io/json"
TIMEOUT = 8  # seconds


# ---------------- errors ----------------
class WeatherError(Exception):
    """Base class for errors shown to the user."""


class CityNotFoundError(WeatherError):
    pass


class ApiKeyError(WeatherError):
    pass


class NetworkError(WeatherError):
    pass


# ---------------- API key ----------------
def load_api_key(folder=None):
    """
    Read the key from the OPENWEATHER_API_KEY environment variable,
    or from a local .env file (never committed to GitHub).
    """
    key = os.environ.get("OPENWEATHER_API_KEY", "").strip()
    if key:
        return key
    folder = folder or os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.join(folder, ".env")
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as fh:
            for line in fh:
                name, _, value = line.partition("=")
                if name.strip() == "OPENWEATHER_API_KEY":
                    return value.strip().strip('"').strip("'")
    return ""


def validate_city(raw):
    city = str(raw).strip()
    if not city:
        raise WeatherError("Please enter a city name.")
    if len(city) > 80:
        raise WeatherError("City name is too long.")
    return city


# ---------------- unit helpers ----------------
def c_to_f(celsius):
    return celsius * 9 / 5 + 32


def format_temp(celsius, unit="C"):
    value = c_to_f(celsius) if unit == "F" else celsius
    return f"{round(value)}°{unit}"


def ms_to_kmh(ms):
    return ms * 3.6


def wind_direction(degrees):
    points = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return points[round(degrees / 45) % 8]


# ---------------- parsing ----------------
def _local_time(ts, offset_seconds):
    return datetime.fromtimestamp(ts, tz=timezone.utc) + timedelta(seconds=offset_seconds)


def parse_current(data):
    """Turn a /weather response into the fields the GUI shows (temps in °C)."""
    tz = data.get("timezone", 0)
    weather = data["weather"][0]
    main = data["main"]
    wind = data.get("wind", {})
    return {
        "city": data.get("name", ""),
        "country": data.get("sys", {}).get("country", ""),
        "temp": main["temp"],
        "feels_like": main.get("feels_like", main["temp"]),
        "temp_min": main.get("temp_min", main["temp"]),
        "temp_max": main.get("temp_max", main["temp"]),
        "humidity": main.get("humidity", 0),
        "pressure": main.get("pressure", 0),
        "condition": weather["main"],
        "description": weather["description"].capitalize(),
        "icon": weather["icon"],
        "wind_ms": wind.get("speed", 0.0),
        "wind_deg": wind.get("deg", 0),
        "local_time": _local_time(data["dt"], tz),
        "sunrise": _local_time(data["sys"]["sunrise"], tz) if "sunrise" in data.get("sys", {}) else None,
        "sunset": _local_time(data["sys"]["sunset"], tz) if "sunset" in data.get("sys", {}) else None,
    }


def parse_hourly(data, count=6):
    """Next `count` forecast points (the free API gives 3-hour steps)."""
    tz = data.get("city", {}).get("timezone", 0)
    points = []
    for item in data["list"][:count]:
        points.append({
            "time": _local_time(item["dt"], tz),
            "temp": item["main"]["temp"],
            "icon": item["weather"][0]["icon"],
            "condition": item["weather"][0]["main"],
            "rain_chance": round(item.get("pop", 0) * 100),
        })
    return points


def parse_daily(data, days=5):
    """Group 3-hour points into days: min/max temp and the most common condition."""
    tz = data.get("city", {}).get("timezone", 0)
    grouped = defaultdict(list)
    for item in data["list"]:
        local = _local_time(item["dt"], tz)
        grouped[local.date()].append((local, item))

    result = []
    for day in sorted(grouped)[:days]:
        entries = grouped[day]
        temps = [it["main"]["temp"] for _, it in entries]
        conditions = Counter(it["weather"][0]["main"] for _, it in entries)
        main_condition = conditions.most_common(1)[0][0]
        # use the icon closest to midday for that condition
        candidates = [(abs(t.hour - 12), it) for t, it in entries
                      if it["weather"][0]["main"] == main_condition]
        icon = min(candidates, key=lambda c: c[0])[1]["weather"][0]["icon"].replace("n", "d")
        result.append({
            "date": day,
            "min": min(temps),
            "max": max(temps),
            "condition": main_condition,
            "icon": icon,
            "rain_chance": round(max(it.get("pop", 0) for _, it in entries) * 100),
        })
    return result


# ---------------- client ----------------
class WeatherClient:
    def __init__(self, api_key, session=None):
        if not api_key:
            raise ApiKeyError(
                "No API key found. Add OPENWEATHER_API_KEY=your_key to a .env file "
                "in the app folder (see README)."
            )
        self.api_key = api_key
        self.session = session or requests.Session()

    def _get(self, url, params):
        params = dict(params, appid=self.api_key, units="metric")
        try:
            response = self.session.get(url, params=params, timeout=TIMEOUT)
        except requests.Timeout:
            raise NetworkError("The weather service took too long to respond. Please try again.")
        except requests.ConnectionError:
            raise NetworkError("No internet connection. Check your network and try again.")
        except requests.RequestException as err:
            raise NetworkError(f"Request failed: {err}")

        if response.status_code == 401:
            raise ApiKeyError("Invalid API key. New keys can take up to 2 hours to activate.")
        if response.status_code == 404:
            raise CityNotFoundError("City not found. Check the spelling (e.g. 'Lahore' or 'London, GB').")
        if response.status_code == 429:
            raise NetworkError("Too many requests. Please wait a minute and try again.")
        if response.status_code != 200:
            raise NetworkError(f"Weather service error ({response.status_code}).")
        try:
            return response.json()
        except ValueError:
            raise NetworkError("The weather service sent an unreadable response.")

    def by_city(self, city):
        city = validate_city(city)
        current = self._get(f"{BASE_URL}/weather", {"q": city})
        forecast = self._get(f"{BASE_URL}/forecast", {"q": city})
        return current, forecast

    def by_coords(self, lat, lon):
        current = self._get(f"{BASE_URL}/weather", {"lat": lat, "lon": lon})
        forecast = self._get(f"{BASE_URL}/forecast", {"lat": lat, "lon": lon})
        return current, forecast

    def detect_location(self):
        """Approximate location from the public IP address (ipinfo.io)."""
        try:
            data = self.session.get(IP_LOOKUP_URL, timeout=TIMEOUT).json()
            lat, lon = (float(x) for x in data["loc"].split(","))
            return lat, lon, data.get("city", "")
        except (requests.RequestException, ValueError, KeyError):
            raise NetworkError("Could not detect your location. Please type a city instead.")

    def icon_bytes(self, code):
        try:
            response = self.session.get(ICON_URL.format(code=code), timeout=TIMEOUT)
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            return None
