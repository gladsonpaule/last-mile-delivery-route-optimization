"""
Shared configuration for the last-mile delivery optimization project.
"""
import os
from pathlib import Path

# ---- Paths -------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
POWERBI_DIR = ROOT_DIR / "powerbi"
ASSETS_DIR = ROOT_DIR / "assets"

for d in (RAW_DIR, PROCESSED_DIR, POWERBI_DIR, ASSETS_DIR):
    d.mkdir(parents=True, exist_ok=True)

# ---- AWS S3 --------------------------------------------------------------
S3_BUCKET = os.environ.get("DELIVERY_S3_BUCKET", "last-mile-telemetry-bucket")
S3_RAW_PREFIX = "raw/gps-telemetry/"
S3_PROCESSED_PREFIX = "processed/routes/"
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")

# ---- Simulation parameters ----------------------------------------------
# Base city center (synthetic metro area, coordinates only used as an anchor
# for generating a realistic, non-proprietary sample dataset).
CITY_CENTER_LAT = 41.8781
CITY_CENTER_LON = -87.6298
CITY_RADIUS_KM = 18

NUM_DEPOTS = 3
NUM_CUSTOMERS = 250
NUM_DRIVERS = 25
NUM_ZONES = 8  # K for K-Means delivery-zone clustering

RANDOM_SEED = 42
