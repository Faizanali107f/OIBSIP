# Weather App — Python (tkinter + OpenWeatherMap)

**Oasis Infobyte Internship (OIBSIP)** · Python Programming · Task 4 · **Advanced tier**
**Author:** Faizan Ali

A desktop weather app. Search any city, or use your current location, to see live conditions, the next hours, and a 5-day forecast. Switch between °C and °F instantly.

![Lahore, live weather in °C](screenshots/01_lahore_celsius.png)

## Features

**Beginner tier**
- Enter a city name and get the current weather from the OpenWeatherMap API
- Shows temperature, humidity, wind and the weather condition
- Input validation: empty or overly long city names are rejected with a clear message

**Advanced tier**
- tkinter GUI: city input, **Get Weather** button (or press Enter), results panels
- **Current weather:** temperature, feels like, high/low, condition with the official weather icon, humidity, wind speed (km/h) and direction, pressure, sunrise and sunset in the city's local time
- **Next hours:** 6 forecast points with icon, temperature and chance of rain
- **5-day forecast:** high/low, most common condition with its icon, and chance of rain for each day
- **°C / °F toggle:** converts instantly with no new request
- **Use my location** (bonus): approximate location from your IP address via ipinfo.io
- **Error handling shown in the window:** empty input, city not found, invalid or inactive API key, timeout, no internet, too many requests
- **Responsive:** network calls run in a background thread, so the window never freezes
- **API key kept out of the code:** read from a local `.env` file that Git ignores

## Screenshots

| Tokyo in °F | City not found |
|---|---|
| ![Tokyo](screenshots/02_tokyo_fahrenheit.png) | ![Error](screenshots/03_city_not_found.png) |

Screenshots show live OpenWeatherMap data captured on 1 December 2026.

## Tech Stack

Python 3 · tkinter · requests · threading · OpenWeatherMap API (free tier) · ipinfo.io

## Project Structure

```
Python-Task4-WeatherApp/
├── main.py           # tkinter GUI (run this)
├── weather_api.py    # API client, error handling, parsing, unit conversion
├── test_weather.py   # unit tests (no network or API key needed)
├── requirements.txt
├── .env.example      # template for your API key
└── README.md
```

## How to Run

1. Get a free API key at [openweathermap.org](https://home.openweathermap.org/api_keys). New keys can take up to 2 hours to activate.
2. In this folder, copy `.env.example` to `.env` and paste your key:
   ```
   OPENWEATHER_API_KEY=your_api_key_here
   ```
3. Install the dependency and start the app:
   ```bash
   cd Python-Task4-WeatherApp
   pip install -r requirements.txt
   python main.py
   ```
   On Windows, use `py main.py` if `python` doesn't work.

Run the tests: `python -m unittest test_weather.py`

## Design Notes

- **Two free endpoints:** `/data/2.5/weather` for current conditions and `/data/2.5/forecast` for the forecast. The free forecast comes in **3-hour steps**, so "Next hours" shows 6 points 3 hours apart (the next 18 hours).
- **5-day grouping:** forecast points are grouped by the city's local date. Each day shows its min/max temperature and its most frequent condition, with the daytime icon closest to midday.
- **Units:** the app always requests metric data and converts to °F locally, so the toggle is instant.
- **Threading:** a worker thread fetches data and icons, then passes the result to the GUI through a queue that the main thread checks every 100 ms. tkinter widgets are only ever touched from the main thread.
- **Security:** the API key is never hard-coded. It's read from the `OPENWEATHER_API_KEY` environment variable or a local `.env` file, and `.env` is listed in `.gitignore`.
