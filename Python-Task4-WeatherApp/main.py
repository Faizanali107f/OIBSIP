"""
Weather App — Oasis Infobyte Internship (Python Programming, Task 4, Advanced tier)

Author: Faizan Ali

Features
- tkinter GUI: city search, Get Weather button, results panels
- Current weather: temperature (°C/°F), feels like, condition, humidity, wind, pressure,
  sunrise and sunset, with the OpenWeatherMap icon
- Next-hours forecast (6 points) and 5-day forecast
- °C / °F toggle that converts instantly without a new request
- "Use my location" button (approximate location from your IP via ipinfo.io)
- Network calls run in a background thread so the window never freezes
- Clear error messages inside the window: empty input, city not found,
  invalid API key, timeout, no internet
"""

import base64
import queue
import threading
import tkinter as tk

from weather_api import (
    WeatherClient,
    WeatherError,
    format_temp,
    load_api_key,
    ms_to_kmh,
    parse_current,
    parse_daily,
    parse_hourly,
    validate_city,
    wind_direction,
)

BG = "#eef2f7"
CARD = "#ffffff"
HEADER = "#0f172a"
TEXT = "#0f172a"
MUTED = "#64748b"
ACCENT = "#2563eb"
ERROR = "#dc2626"
FONT = "Segoe UI"


class WeatherApp(tk.Tk):
    def __init__(self, client=None):
        super().__init__()
        self.title("Weather App — Faizan Ali | OIBSIP")
        self.geometry("1100x720")
        self.minsize(1000, 680)
        self.configure(bg=BG)

        self.unit = "C"
        self.data = None            # (current, hourly, daily) parsed, temps in °C
        self.icon_cache = {}        # code -> PNG bytes
        self.images = []            # keep PhotoImage references alive
        self.results = queue.Queue()
        self.busy = False

        self.client = client
        self.client_error = None
        if self.client is None:
            try:
                self.client = WeatherClient(load_api_key())
            except WeatherError as err:
                self.client_error = str(err)

        self._build_header()
        self._build_search()
        self._build_body()
        self.after(100, self._poll_results)
        if self.client_error:
            self._show_error(self.client_error)

    # ================= layout =================
    def _build_header(self):
        header = tk.Frame(self, bg=HEADER)
        header.pack(fill="x")
        tk.Label(header, text="Weather App", bg=HEADER, fg="white",
                 font=(FONT, 18, "bold")).pack(side="left", padx=24, pady=14)
        tk.Label(header, text="Live weather and 5-day forecast · OpenWeatherMap", bg=HEADER,
                 fg="#94a3b8", font=(FONT, 10)).pack(side="left", pady=(20, 14))

    def _card(self, parent, **pack):
        frame = tk.Frame(parent, bg=CARD, highlightthickness=1,
                         highlightbackground="#e2e8f0", highlightcolor="#e2e8f0")
        frame.pack(**pack)
        return frame

    def _build_search(self):
        bar = self._card(self, fill="x", padx=20, pady=(16, 0))
        inner = tk.Frame(bar, bg=CARD)
        inner.pack(fill="x", padx=16, pady=12)

        self.city_var = tk.StringVar()
        self.city_entry = tk.Entry(inner, textvariable=self.city_var, font=(FONT, 12),
                                   relief="solid", bd=1, width=32)
        self.city_entry.pack(side="left", ipady=6)
        self.city_entry.bind("<Return>", lambda e: self.on_search())
        self.city_entry.focus_set()

        self.search_btn = tk.Button(inner, text="Get Weather", command=self.on_search,
                                    bg=ACCENT, fg="white", activebackground="#1d4ed8",
                                    activeforeground="white", font=(FONT, 10, "bold"),
                                    relief="flat", cursor="hand2", padx=16, pady=6)
        self.search_btn.pack(side="left", padx=(10, 0))
        self.location_btn = tk.Button(inner, text="📍 Use my location", command=self.on_locate,
                                      bg="#e2e8f0", fg=TEXT, relief="flat", font=(FONT, 10),
                                      cursor="hand2", padx=12, pady=6)
        self.location_btn.pack(side="left", padx=(8, 0))

        toggle = tk.Frame(inner, bg="#e2e8f0")
        toggle.pack(side="right")
        self.c_btn = tk.Button(toggle, text="°C", width=4, relief="flat", font=(FONT, 10, "bold"),
                               cursor="hand2", command=lambda: self.set_unit("C"))
        self.f_btn = tk.Button(toggle, text="°F", width=4, relief="flat", font=(FONT, 10, "bold"),
                               cursor="hand2", command=lambda: self.set_unit("F"))
        self.c_btn.pack(side="left", padx=2, pady=2)
        self.f_btn.pack(side="left", padx=2, pady=2)
        self._style_toggle()

        self.status = tk.Label(bar, text="Type a city (e.g. Lahore, London, Tokyo) and press Enter.",
                               bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w")
        self.status.pack(fill="x", padx=16, pady=(0, 10))

    def _build_body(self):
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=16)

        left = tk.Frame(body, bg=BG, width=380)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(16, 0))

        # ---- current weather ----
        cur = self._card(left, fill="both", expand=True)
        self.cur_frame = tk.Frame(cur, bg=CARD)
        self.cur_frame.pack(fill="both", expand=True, padx=20, pady=16)
        self.city_label = tk.Label(self.cur_frame, text="—", bg=CARD, fg=TEXT,
                                   font=(FONT, 16, "bold"), anchor="w")
        self.city_label.pack(fill="x")
        self.time_label = tk.Label(self.cur_frame, text="", bg=CARD, fg=MUTED,
                                   font=(FONT, 9), anchor="w")
        self.time_label.pack(fill="x")

        row = tk.Frame(self.cur_frame, bg=CARD)
        row.pack(fill="x", pady=(6, 0))
        self.icon_label = tk.Label(row, bg=CARD)
        self.icon_label.pack(side="left")
        self.temp_label = tk.Label(row, text="--°", bg=CARD, fg=TEXT, font=(FONT, 40, "bold"))
        self.temp_label.pack(side="left", padx=(4, 0))

        self.desc_label = tk.Label(self.cur_frame, text="", bg=CARD, fg=TEXT,
                                   font=(FONT, 12, "bold"), anchor="w")
        self.desc_label.pack(fill="x")
        self.feels_label = tk.Label(self.cur_frame, text="", bg=CARD, fg=MUTED,
                                    font=(FONT, 10), anchor="w")
        self.feels_label.pack(fill="x", pady=(0, 10))

        grid = tk.Frame(self.cur_frame, bg=CARD)
        grid.pack(fill="x")
        self.stats = {}
        for i, key in enumerate(("Humidity", "Wind", "Pressure", "Sunrise / Sunset")):
            cell = tk.Frame(grid, bg="#f8fafc", highlightthickness=1,
                            highlightbackground="#e2e8f0", highlightcolor="#e2e8f0")
            cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=4, pady=4)
            tk.Label(cell, text=key, bg="#f8fafc", fg=MUTED, font=(FONT, 8)).pack(anchor="w", padx=10, pady=(8, 0))
            val = tk.Label(cell, text="—", bg="#f8fafc", fg=TEXT, font=(FONT, 11, "bold"))
            val.pack(anchor="w", padx=10, pady=(0, 8))
            self.stats[key] = val
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        # ---- next hours ----
        hours = self._card(right, fill="x")
        tk.Label(hours, text="Next hours (3-hour steps)", bg=CARD, fg=TEXT,
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
        self.hour_row = tk.Frame(hours, bg=CARD)
        self.hour_row.pack(fill="x", padx=12, pady=(0, 12))

        # ---- 5 days ----
        days = self._card(right, fill="both", expand=True, pady=(16, 0))
        tk.Label(days, text="5-day forecast", bg=CARD, fg=TEXT,
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
        self.day_box = tk.Frame(days, bg=CARD)
        self.day_box.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # ================= actions =================
    def on_search(self):
        if self.busy:
            return
        try:
            city = validate_city(self.city_var.get())
        except WeatherError as err:
            self._show_error(str(err))
            return
        self._start(lambda: self.client.by_city(city), f"Getting weather for {city}…")

    def on_locate(self):
        if self.busy:
            return
        def job():
            lat, lon, _ = self.client.detect_location()
            return self.client.by_coords(lat, lon)
        self._start(job, "Detecting your location…")

    def set_unit(self, unit):
        self.unit = unit
        self._style_toggle()
        if self.data:
            self._render()

    def _style_toggle(self):
        for btn, u in ((self.c_btn, "C"), (self.f_btn, "F")):
            on = self.unit == u
            btn.config(bg=ACCENT if on else "#e2e8f0", fg="white" if on else TEXT,
                       activebackground=ACCENT if on else "#cbd5e1")

    # ================= background work =================
    def _start(self, job, message):
        if self.client is None:
            self._show_error(self.client_error or "No API key configured.")
            return
        self.busy = True
        self.search_btn.config(state="disabled", text="Loading…")
        self.location_btn.config(state="disabled")
        self.status.config(text=message, fg=MUTED)

        def worker():
            try:
                current_raw, forecast_raw = job()
                current = parse_current(current_raw)
                hourly = parse_hourly(forecast_raw)
                daily = parse_daily(forecast_raw)
                codes = {current["icon"]} | {h["icon"] for h in hourly} | {d["icon"] for d in daily}
                for code in codes:
                    if code not in self.icon_cache:
                        self.icon_cache[code] = self.client.icon_bytes(code)
                self.results.put(("ok", (current, hourly, daily)))
            except WeatherError as err:
                self.results.put(("error", str(err)))
            except (KeyError, IndexError, TypeError, ValueError):
                self.results.put(("error", "Unexpected data from the weather service. Please try again."))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_results(self):
        try:
            while True:
                kind, payload = self.results.get_nowait()
                self.busy = False
                self.search_btn.config(state="normal", text="Get Weather")
                self.location_btn.config(state="normal")
                if kind == "ok":
                    self.data = payload
                    self._render()
                    current = payload[0]
                    self.status.config(text=f"Updated {current['local_time']:%H:%M} local time · "
                                            "Data: OpenWeatherMap", fg="#16a34a")
                else:
                    self._show_error(payload)
        except queue.Empty:
            pass
        self.after(100, self._poll_results)

    def _show_error(self, message):
        self.status.config(text="⚠ " + message, fg=ERROR)

    # ================= rendering =================
    def _icon(self, code, shrink=1):
        """Build a PhotoImage from cached PNG bytes; shrink=2 halves it, 3 makes it a third."""
        data = self.icon_cache.get(code)
        if not data:
            return None
        img = tk.PhotoImage(data=base64.b64encode(data))
        if shrink > 1:
            img = img.subsample(shrink, shrink)
        self.images.append(img)
        return img

    def _render(self):
        current, hourly, daily = self.data
        self.images = []
        u = self.unit

        place = current["city"] + (f", {current['country']}" if current["country"] else "")
        self.city_label.config(text=place)
        self.time_label.config(text=f"{current['local_time']:%A, %d %B · %H:%M} local time")
        img = self._icon(current["icon"])
        self.icon_label.config(image=img if img else "", text="" if img else current["condition"])
        self.temp_label.config(text=format_temp(current["temp"], u))
        self.desc_label.config(text=current["description"])
        self.feels_label.config(text=f"Feels like {format_temp(current['feels_like'], u)}  ·  "
                                     f"H {format_temp(current['temp_max'], u)}  L {format_temp(current['temp_min'], u)}")
        self.stats["Humidity"].config(text=f"{current['humidity']}%")
        self.stats["Wind"].config(text=f"{ms_to_kmh(current['wind_ms']):.0f} km/h "
                                       f"{wind_direction(current['wind_deg'])}")
        self.stats["Pressure"].config(text=f"{current['pressure']} hPa")
        if current["sunrise"] and current["sunset"]:
            self.stats["Sunrise / Sunset"].config(
                text=f"{current['sunrise']:%H:%M} / {current['sunset']:%H:%M}")

        for w in self.hour_row.winfo_children():
            w.destroy()
        for i, h in enumerate(hourly):
            cell = tk.Frame(self.hour_row, bg="#f8fafc", highlightthickness=1,
                            highlightbackground="#e2e8f0", highlightcolor="#e2e8f0")
            cell.grid(row=0, column=i, sticky="nsew", padx=4)
            self.hour_row.columnconfigure(i, weight=1)
            tk.Label(cell, text=f"{h['time']:%H:%M}", bg="#f8fafc", fg=MUTED,
                     font=(FONT, 9)).pack(pady=(8, 0))
            hi = self._icon(h["icon"], shrink=2)
            tk.Label(cell, image=hi if hi else "", text="" if hi else h["condition"],
                     bg="#f8fafc").pack()
            tk.Label(cell, text=format_temp(h["temp"], u), bg="#f8fafc", fg=TEXT,
                     font=(FONT, 12, "bold")).pack()
            tk.Label(cell, text=f"💧 {h['rain_chance']}%", bg="#f8fafc", fg=MUTED,
                     font=(FONT, 8)).pack(pady=(0, 8))

        for w in self.day_box.winfo_children():
            w.destroy()
        for d in daily:
            row = tk.Frame(self.day_box, bg=CARD)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=f"{d['date']:%a %d %b}", bg=CARD, fg=TEXT, width=12, anchor="w",
                     font=(FONT, 10, "bold")).pack(side="left", padx=(4, 0))
            di = self._icon(d["icon"], shrink=3)
            tk.Label(row, image=di if di else "", bg=CARD).pack(side="left")
            tk.Label(row, text=d["condition"], bg=CARD, fg=MUTED, width=12, anchor="w",
                     font=(FONT, 10)).pack(side="left")
            tk.Label(row, text=f"💧 {d['rain_chance']}%", bg=CARD, fg=MUTED, width=8, anchor="w",
                     font=(FONT, 9)).pack(side="left")
            tk.Label(row, text=f"{format_temp(d['max'], u)}  /  {format_temp(d['min'], u)}",
                     bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(side="right", padx=8)


if __name__ == "__main__":
    WeatherApp().mainloop()
