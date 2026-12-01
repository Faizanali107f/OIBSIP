"""
Unit tests for the weather logic. Run: python -m unittest test_weather.py

No network or API key needed: requests are replaced by a fake session that
returns small sample payloads in OpenWeatherMap's documented format.
"""

import os
import tempfile
import unittest
from unittest import mock

import requests

from weather_api import (
    ApiKeyError,
    CityNotFoundError,
    NetworkError,
    WeatherClient,
    WeatherError,
    c_to_f,
    format_temp,
    load_api_key,
    parse_current,
    parse_daily,
    parse_hourly,
    validate_city,
    wind_direction,
)

TZ = 18000  # UTC+5
CURRENT = {
    "name": "Testville", "sys": {"country": "PK", "sunrise": 1700000000, "sunset": 1700038000},
    "timezone": TZ, "dt": 1700020000,
    "main": {"temp": 21.4, "feels_like": 20.9, "temp_min": 19.0, "temp_max": 23.0,
             "humidity": 55, "pressure": 1015},
    "weather": [{"main": "Clouds", "description": "scattered clouds", "icon": "03d"}],
    "wind": {"speed": 2.5, "deg": 270},
}


def forecast_payload():
    start = 1700020800  # an exact hour
    items = []
    for i in range(40):  # 5 days x 8 three-hour steps
        cond, icon = ("Rain", "10d") if i % 8 in (3, 4, 5) else ("Clear", "01n")
        items.append({"dt": start + i * 10800, "main": {"temp": 15 + (i % 8)},
                      "weather": [{"main": cond, "icon": icon}], "pop": 0.4 if cond == "Rain" else 0})
    return {"city": {"timezone": TZ}, "list": items}


class FakeResponse:
    def __init__(self, status, payload=None, content=b""):
        self.status_code, self._payload, self.content = status, payload, content

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(self.status_code)


class FakeSession:
    def __init__(self, response=None, exc=None):
        self.response, self.exc, self.calls = response, exc, []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if self.exc:
            raise self.exc
        return self.response


class TestHelpers(unittest.TestCase):
    def test_conversions(self):
        self.assertEqual(c_to_f(0), 32)
        self.assertEqual(c_to_f(100), 212)
        self.assertEqual(format_temp(21.4, "C"), "21°C")
        self.assertEqual(format_temp(21.4, "F"), "71°F")
        self.assertEqual(wind_direction(270), "W")
        self.assertEqual(wind_direction(350), "N")

    def test_validate_city(self):
        self.assertEqual(validate_city("  Lahore "), "Lahore")
        for bad in ("", "   ", "x" * 81):
            with self.assertRaises(WeatherError):
                validate_city(bad)

    def test_load_key_from_env_file(self):
        folder = tempfile.mkdtemp()
        with open(os.path.join(folder, ".env"), "w") as fh:
            fh.write('OPENWEATHER_API_KEY="abc123"\n')
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(load_api_key(folder), "abc123")
            self.assertEqual(load_api_key(tempfile.mkdtemp()), "")


class TestParsing(unittest.TestCase):
    def test_current(self):
        c = parse_current(CURRENT)
        self.assertEqual((c["city"], c["country"], c["humidity"]), ("Testville", "PK", 55))
        self.assertEqual(c["description"], "Scattered clouds")
        self.assertEqual(c["local_time"].hour, (1700020000 // 3600 + 5) % 24)

    def test_hourly(self):
        h = parse_hourly(forecast_payload())
        self.assertEqual(len(h), 6)
        self.assertEqual((h[1]["time"] - h[0]["time"]).seconds, 3 * 3600)

    def test_daily(self):
        d = parse_daily(forecast_payload())
        self.assertEqual(len(d), 5)
        for day in d:
            self.assertLessEqual(day["min"], day["max"])
            self.assertFalse(day["icon"].endswith("n"))  # daytime icons


class TestClient(unittest.TestCase):
    def test_missing_key(self):
        with self.assertRaises(ApiKeyError):
            WeatherClient("")

    def test_status_errors(self):
        for status, exc in ((401, ApiKeyError), (404, CityNotFoundError), (500, NetworkError)):
            client = WeatherClient("k", session=FakeSession(FakeResponse(status, {})))
            with self.assertRaises(exc):
                client.by_city("Nowhere")

    def test_timeout_and_offline(self):
        for err in (requests.Timeout(), requests.ConnectionError()):
            client = WeatherClient("k", session=FakeSession(exc=err))
            with self.assertRaises(NetworkError):
                client.by_city("Lahore")

    def test_success_sends_metric_and_key(self):
        session = FakeSession(FakeResponse(200, CURRENT))
        WeatherClient("secret", session=session).by_city("Lahore")
        url, params = session.calls[0]
        self.assertTrue(url.endswith("/weather"))
        self.assertEqual(params, {"q": "Lahore", "appid": "secret", "units": "metric"})


if __name__ == "__main__":
    unittest.main()
