"""
generate_data.py
-----------------
Simulates the kind of raw GPS telemetry and delivery-order data a last-mile
carrier would land in S3 from its fleet-tracking + order-management systems.

In production this file is replaced by the real ingestion pipeline (fleet
telematics -> Kinesis/S3, order data -> RDS export). It exists here so the
rest of the project is runnable end-to-end without proprietary data.

Outputs (data/raw/):
    depots.csv              depot id, name, lat, lon
    customers.csv            customer id, lat, lon, delivery window
    orders.csv                order id, customer id, depot id, driver id, promised window
    gps_telemetry.csv         driver id, order id, timestamp, lat, lon, speed_kph
"""
import numpy as np
import pandas as pd
from pathlib import Path

from config import (
    RAW_DIR, CITY_CENTER_LAT, CITY_CENTER_LON, CITY_RADIUS_KM,
    NUM_DEPOTS, NUM_CUSTOMERS, NUM_DRIVERS, RANDOM_SEED,
)

rng = np.random.default_rng(RANDOM_SEED)

KM_PER_DEG_LAT = 111.0


def km_to_deg(km, lat):
    """Rough conversion of km offsets to degree offsets at a given latitude."""
    deg_lat = km / KM_PER_DEG_LAT
    deg_lon = km / (111.320 * np.cos(np.radians(lat)))
    return deg_lat, deg_lon


def random_points(n, center_lat, center_lon, radius_km, seed_rng):
    """Uniform random points inside a circle (approx) around a center."""
    r = radius_km * np.sqrt(seed_rng.random(n))
    theta = seed_rng.random(n) * 2 * np.pi
    dlat_km = r * np.sin(theta)
    dlon_km = r * np.cos(theta)
    deg_lat_per_km = 1 / KM_PER_DEG_LAT
    deg_lon_per_km = 1 / (111.320 * np.cos(np.radians(center_lat)))
    lats = center_lat + dlat_km * deg_lat_per_km
    lons = center_lon + dlon_km * deg_lon_per_km
    return lats, lons


def gen_depots():
    lats, lons = random_points(NUM_DEPOTS, CITY_CENTER_LAT, CITY_CENTER_LON, 6, rng)
    df = pd.DataFrame({
        "depot_id": [f"D{i+1:02d}" for i in range(NUM_DEPOTS)],
        "name": [f"Depot {i+1}" for i in range(NUM_DEPOTS)],
        "lat": lats,
        "lon": lons,
    })
    return df


def gen_customers():
    lats, lons = random_points(NUM_CUSTOMERS, CITY_CENTER_LAT, CITY_CENTER_LON, CITY_RADIUS_KM, rng)
    windows = rng.choice(
        ["08:00-10:00", "10:00-12:00", "12:00-14:00", "14:00-16:00", "16:00-18:00"],
        size=NUM_CUSTOMERS,
    )
    df = pd.DataFrame({
        "customer_id": [f"C{i+1:04d}" for i in range(NUM_CUSTOMERS)],
        "lat": lats,
        "lon": lons,
        "delivery_window": windows,
    })
    return df


def gen_orders(customers, depots):
    n = len(customers)
    depot_ids = rng.choice(depots["depot_id"], size=n)
    driver_ids = rng.choice([f"DR{i+1:03d}" for i in range(NUM_DRIVERS)], size=n)
    order_dates = pd.to_datetime("2025-11-01") + pd.to_timedelta(
        rng.integers(0, 30, size=n), unit="D"
    )
    df = pd.DataFrame({
        "order_id": [f"O{i+1:05d}" for i in range(n)],
        "customer_id": customers["customer_id"].values,
        "depot_id": depot_ids,
        "driver_id": driver_ids,
        "order_date": order_dates,
        "promised_window": customers["delivery_window"].values,
    })
    return df


def gen_gps_telemetry(orders, customers, depots):
    """
    Simulate a GPS ping trail for every order: driver starts at the assigned
    depot and moves toward the customer stop, with pings every ~2 minutes.
    Speed is perturbed to create congestion 'bottleneck' pockets during
    morning/evening rush windows, which the geospatial analysis step later
    recovers.
    """
    cust_lookup = customers.set_index("customer_id")
    depot_lookup = depots.set_index("depot_id")

    rows = []
    for _, order in orders.iterrows():
        cust = cust_lookup.loc[order["customer_id"]]
        depot = depot_lookup.loc[order["depot_id"]]

        start_lat, start_lon = depot["lat"], depot["lon"]
        end_lat, end_lon = cust["lat"], cust["lon"]

        window_start_hour = int(order["promised_window"].split(":")[0])
        base_time = order["order_date"] + pd.Timedelta(hours=max(window_start_hour - 1, 6))

        n_pings = rng.integers(8, 16)
        is_rush = window_start_hour in (8, 16, 17)

        for i in range(n_pings):
            frac = i / max(n_pings - 1, 1)
            # slight random walk so the path isn't perfectly linear
            jitter_lat = rng.normal(0, 0.0015)
            jitter_lon = rng.normal(0, 0.0015)
            lat = start_lat + (end_lat - start_lat) * frac + jitter_lat
            lon = start_lon + (end_lon - start_lon) * frac + jitter_lon

            base_speed = rng.normal(38, 8)  # kph, city driving
            if is_rush:
                base_speed *= rng.uniform(0.35, 0.65)  # congestion penalty
            speed = max(base_speed, 3)

            ts = base_time + pd.Timedelta(minutes=2 * i)

            rows.append((
                order["driver_id"], order["order_id"], ts,
                round(lat, 6), round(lon, 6), round(speed, 1)
            ))

    df = pd.DataFrame(rows, columns=[
        "driver_id", "order_id", "timestamp", "lat", "lon", "speed_kph"
    ])
    return df


def main():
    depots = gen_depots()
    customers = gen_customers()
    orders = gen_orders(customers, depots)
    telemetry = gen_gps_telemetry(orders, customers, depots)

    depots.to_csv(RAW_DIR / "depots.csv", index=False)
    customers.to_csv(RAW_DIR / "customers.csv", index=False)
    orders.to_csv(RAW_DIR / "orders.csv", index=False)
    telemetry.to_csv(RAW_DIR / "gps_telemetry.csv", index=False)

    print(f"Depots:     {len(depots):>6} -> {RAW_DIR/'depots.csv'}")
    print(f"Customers:  {len(customers):>6} -> {RAW_DIR/'customers.csv'}")
    print(f"Orders:     {len(orders):>6} -> {RAW_DIR/'orders.csv'}")
    print(f"GPS pings:  {len(telemetry):>6} -> {RAW_DIR/'gps_telemetry.csv'}")


if __name__ == "__main__":
    main()
