"""
Standalone script to fetch hourly weather data from the PVGIS API, expand it to
quarter-hourly (15-min) resolution using solar-aware redistribution via pvlib,
and write it to a CSV file.

Beam (bhi) and diffuse (dhi) irradiance are split proportionally to sin(solar
elevation) at each 15-min sub-slot so that hourly energy totals are conserved.
h_sun is recomputed from scratch at each 15-min timestamp.
Temperature and wind speed are linearly interpolated between consecutive hours.

Mirrors the PvGis / fetch_weather_from_pvgis patterns from weather_data.py,
with a corrected API endpoint and horizontal-irradiance JSON keys.

Usage:
    python fetch_pvgis.py

Edit the CONFIG section below to change location, year range, or output file.
"""

import csv
import json
import math
import pandas as pd
import pvlib
import requests
from datetime import datetime, timedelta

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
LATITUDE   = 50.56389182840358
LONGITUDE  = 4.701803761280071
START_YEAR = 2023
END_YEAR   = 2023          # inclusive
RAD_DB     = "PVGIS-SARAH3"
OUTPUT_CSV = "../data/pvgis_data.csv"
# ---------------------------------------------------------------------------

# Updated PVGIS API v5.2 endpoint
API_HOURLY_TIME_SERIES = "http://re.jrc.ec.europa.eu/api/seriescalc"
DATE_FORMAT = "%Y%m%d:%H%M"

# CSV column headers (matching PvGis.pandas_data_frame() in weather_data.py)
HEADER_DATE_TIME = "DateTime"
HEADER_GHI       = "ghi"
HEADER_DNI       = "dni"
HEADER_DHI       = "dhi"
HEADER_TA        = "temp_air"
HEADER_WS        = "wind_speed"
HEADER_H_SUN     = "h_sun"

# PVGIS JSON keys returned by the seriescalc endpoint with components=1
KEY_TIME = "time"
KEY_GB    = "Gb(i)"  # beam on horizontal surface
KEY_GD    = "Gd(i)"  # diffuse on horizontal surface
KEY_GR    = "Gr(i)"  # reflected (≈0 for horizontal)
KEY_H_SUN = "H_sun"  # solar elevation angle [degrees]
KEY_TA    = "T2m"
KEY_WS    = "WS10m"


def _parse_json(response_text, start_date, end_date):
    """Parse PVGIS JSON response into a list of hourly row dicts.

    Internal keys ``_bhi`` and ``_dhi_total`` (dhi + gri) are added so that
    ``_expand_to_15min`` can redistribute irradiance correctly. They are
    stripped before rows reach the CSV writer.
    """
    rows = []
    pvgis_json = json.loads(response_text)

    for obj in pvgis_json["outputs"]["hourly"]:
        date = datetime.strptime(obj[KEY_TIME], DATE_FORMAT)
        if date > end_date:
            break
        if date >= start_date:
            bhi      = float(obj[KEY_GB])
            dhi      = float(obj[KEY_GD])
            gri      = float(obj[KEY_GR])   # ≈ 0 for horizontal plane
            h_sun    = float(obj[KEY_H_SUN])
            ghi      = bhi + dhi + gri
            dni      = bhi / math.sin(math.radians(h_sun)) if h_sun > 0.1 else 0.0
            rows.append({
                HEADER_DATE_TIME: date,
                HEADER_GHI:       ghi,
                HEADER_DNI:       dni,
                HEADER_DHI:       dhi,
                HEADER_TA:        float(obj[KEY_TA]),
                HEADER_WS:        float(obj[KEY_WS]),
                HEADER_H_SUN:     h_sun,
                # internal — used by _expand_to_15min, not written to CSV
                "_bhi":           bhi,
                "_dhi_total":     dhi + gri,
            })
    return rows


def _solar_elevations(timestamps, latitude, longitude):
    """Return a list of solar elevation angles [degrees] for *timestamps* (naive UTC)."""
    times = pd.DatetimeIndex(timestamps).tz_localize("UTC")
    solpos = pvlib.solarposition.get_solarposition(times, latitude, longitude)
    return solpos["elevation"].tolist()


def _expand_to_15min(hourly_rows, latitude, longitude):
    """Expand hourly rows to quarter-hourly (15-min) rows.

    Strategy
    --------
    * **Irradiance** (bhi, dhi): redistributed proportionally to
      ``max(sin(elevation), 0)`` at each 15-min sub-slot so that
      ``sum(irr_q * 15 min) == irr_hourly * 60 min`` (energy conserved).
      ghi and dni are then recomputed from the redistributed values.
    * **h_sun**: recomputed by pvlib at every 15-min timestamp.
    * **temp_air / wind_speed**: linearly interpolated between consecutive
      hourly values; the last hour holds its value constant.
    """
    n = len(hourly_rows)

    # Build all 4*n quarter-hourly timestamps in one shot for a single pvlib call
    all_ts = [
        hourly_rows[i][HEADER_DATE_TIME] + timedelta(minutes=15 * q)
        for i in range(n)
        for q in range(4)
    ]
    all_elevs = _solar_elevations(all_ts, latitude, longitude)

    result = []
    for i, row in enumerate(hourly_rows):
        bhi       = row["_bhi"]
        dhi_total = row["_dhi_total"]

        slot_elevs = all_elevs[i * 4 : i * 4 + 4]
        sins       = [max(math.sin(math.radians(e)), 0.0) for e in slot_elevs]
        sin_sum    = sum(sins)

        # Next hour's values for linear interpolation (clamp at last row)
        next_row = hourly_rows[i + 1] if i + 1 < n else row

        for q in range(4):
            dt_q    = row[HEADER_DATE_TIME] + timedelta(minutes=15 * q)
            h_sun_q = slot_elevs[q]

            # Irradiance redistribution: each sub-slot gets a share of the
            # hourly energy.  Multiply by 4 so that the mean of the 4 slots
            # equals the original hourly W/m² average (energy conserved).
            if sin_sum > 0.0:
                weight    = sins[q] / sin_sum
                bhi_q     = 4.0 * bhi       * weight
                dhi_q     = 4.0 * dhi_total * weight
            else:
                bhi_q = 0.0
                dhi_q = 0.0

            ghi_q = bhi_q + dhi_q
            dni_q = bhi_q / math.sin(math.radians(h_sun_q)) if h_sun_q > 0.1 else 0.0

            # Linear interpolation for temperature and wind speed
            frac  = q / 4.0
            ta_q  = row[HEADER_TA] + frac * (next_row[HEADER_TA] - row[HEADER_TA])
            ws_q  = row[HEADER_WS] + frac * (next_row[HEADER_WS] - row[HEADER_WS])

            result.append({
                HEADER_DATE_TIME: dt_q,
                HEADER_GHI:       ghi_q,
                HEADER_DNI:       dni_q,
                HEADER_DHI:       dhi_q,
                HEADER_TA:        ta_q,
                HEADER_WS:        ws_q,
                HEADER_H_SUN:     h_sun_q,
            })

    return result


def fetch_weather_from_pvgis(latitude, longitude, start_year, end_year):
    """
    Fetch PVGIS data for each year in [start_year, end_year] and return
    quarter-hourly (15-min) rows as a flat list of dicts ready for CSV writing.
    """
    all_rows = []

    for year in range(start_year, end_year + 1):
        print(f"Fetching year {year} ...")

        payload = {
            "lat":          latitude,
            "lon":          longitude,
            "raddatabase":  RAD_DB,
            "useHorizon":   1,
            "startyear":    year,
            "endyear":      year,
            "components":   1,
            "outputformat": "json",
        }

        res = requests.get(API_HOURLY_TIME_SERIES, params=payload, timeout=120)
        res.raise_for_status()

        start_date = datetime(year, 1, 1, 0, 0, 0)
        end_date   = datetime(year, 12, 31, 23, 59, 59)

        hourly_rows = _parse_json(res.text, start_date, end_date)
        print(f"  Expanding {len(hourly_rows)} hourly rows to 15-min resolution ...")
        all_rows.extend(_expand_to_15min(hourly_rows, latitude, longitude))

    return all_rows


def save_csv(rows, filename):
    """Write a list of row dicts to a CSV file."""
    fieldnames = [HEADER_DATE_TIME, HEADER_GHI, HEADER_DNI,
                  HEADER_DHI, HEADER_TA, HEADER_WS, HEADER_H_SUN]

    with open(filename, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main():
    rows = fetch_weather_from_pvgis(LATITUDE, LONGITUDE, START_YEAR, END_YEAR)
    save_csv(rows, OUTPUT_CSV)
    print(f"Done. {len(rows)} rows written to '{OUTPUT_CSV}'.")


if __name__ == "__main__":
    main()
