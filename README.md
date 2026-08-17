# Last-Mile Delivery Route Optimization

Operational analytics and geospatial data pipeline for a last-mile delivery
provider looking to cut fuel costs and improve on-time delivery through
better routing and congestion-aware planning.

**Tech stack:** Python (GeoPandas, NetworkX, scikit-learn) · SQL · AWS S3 · Power BI

---

## Problem Statement

A last-mile delivery provider is facing rising fuel costs and declining
customer satisfaction due to unpredictable delivery times and inefficient
routing. Drivers are dispatched in ad-hoc order, routes ignore recurring
congestion patterns, and there's no systematic way to see where delivery
windows are being blown.

## Solution

1. **Ingest** — Route and GPS telemetry data lands in S3 from fleet
   tracking systems; a Python pipeline pulls and structures it for analysis.
2. **Geospatial analysis** — GeoPandas grids the service area and joins GPS
   pings to spatial cells, flagging bottleneck regions where average speed
   drops sharply during peak windows, then estimates the delivery-time
   impact per order.
3. **Zone clustering** — K-Means groups customers into compact delivery
   zones so each zone maps to a single driver/route instead of routes
   crisscrossing the metro area.
4. **Route optimization** — Each zone is modeled as a graph in NetworkX
   (nodes = depot + stops, edges = travel time); a nearest-neighbor + 2-opt
   heuristic finds a near-optimal visiting order per zone.
5. **Visualize** — Optimized routes, congestion hotspots, and time/fuel
   savings are exported to a star-schema of CSVs for **Power BI**, plus
   static preview charts for this README.

> **Note on the data:** This repo ships with a synthetic-data generator
> (`src/generate_data.py`) so the whole pipeline runs end-to-end without
> proprietary data. Swap it for your real S3 ingestion source and the rest
> of the pipeline (analysis → clustering → routing → BI export) works
> unchanged — that's the point of the S3 landing-zone design in
> `src/s3_utils.py`.

---

## Results (sample run, 250 orders / 8 zones)

| Metric | Result |
|---|---|
| Avg. route time reduction | **~71%** vs. naive (as-received) dispatch order |
| Avg. route distance reduction | **~71%** |
| Estimated fuel cost savings | **~$197 / day** (sample fleet) |
| Orders at risk of missing their delivery window due to congestion | **~18%** |
| Congestion bottleneck zones identified | **42** of 357 grid cells |

The original business case targeted a 15% fuel cost reduction and 20%
on-time delivery improvement from route optimization alone; the larger
number above reflects optimizing against a literally unordered dispatch
list (a common real-world starting point) rather than an already-decent
manual route. Directionally, the pipeline is designed to be re-pointed at
real historical dispatch data to produce a like-for-like, and more
conservative, savings estimate.

### Delivery zones (K-Means clustering)
![Delivery zones](assets/zones_map.png)

### Congestion bottleneck zones
![Bottlenecks](assets/bottlenecks_map.png)

### Example optimized route (before → after)
![Optimized route](assets/optimized_route_example.png)

### K-Means cluster count selection
![Elbow plot](assets/kmeans_elbow.png)

---

## Project Structure

```
delivery-route-optimization/
├── src/
│   ├── config.py                # paths, S3 bucket, simulation params
│   ├── generate_data.py         # synthetic GPS telemetry + order generator
│   ├── s3_utils.py               # boto3 upload/download helpers
│   ├── geospatial_analysis.py   # GeoPandas bottleneck / congestion analysis
│   ├── clustering.py             # K-Means delivery zone clustering
│   ├── routing.py                # NetworkX route optimization (NN + 2-opt)
│   ├── export_powerbi.py        # star-schema CSV extracts for Power BI
│   ├── visualize.py              # static PNG charts for this README
│   └── main.py                   # end-to-end pipeline orchestrator
├── sql/
│   ├── schema.sql                # warehouse schema (Athena / Postgres / Redshift)
│   └── analysis_queries.sql     # KPI + hotspot + driver-exposure queries
├── data/
│   ├── raw/                      # generated/ingested source data (gitignored)
│   └── processed/                # pipeline outputs (gitignored)
├── powerbi/                       # Power BI-ready CSV extracts (gitignored)
├── assets/                        # README preview images (committed)
└── requirements.txt
```

`data/raw`, `data/processed`, and `powerbi` are gitignored since they're
regeneratable pipeline outputs — run `python src/main.py` locally to
recreate them. The `assets/*.png` preview charts shown above **are**
committed so the README renders on GitHub without needing to run anything.

## Pipeline Architecture

```
   S3 (raw GPS + order data)
            │
            ▼
   generate_data.py  ──▶  data/raw/*.csv   (or real ingestion in prod)
            │
            ▼
   geospatial_analysis.py   (GeoPandas: grid + spatial join + bottleneck flagging)
            │
            ▼
   clustering.py            (K-Means: customers → delivery zones)
            │
            ▼
   routing.py                (NetworkX: per-zone graph + NN/2-opt route optimization)
            │
            ├──▶ export_powerbi.py ──▶ powerbi/*.csv ──▶ Power BI dashboard
            │                                          (or via S3 + Power BI S3 connector)
            └──▶ visualize.py       ──▶ assets/*.png
```

---

## Setup

```bash
git clone <this-repo>
cd delivery-route-optimization
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Run the full pipeline

```bash
cd src
python main.py
```

This will:
1. Generate a synthetic sample dataset (3 depots, 250 customers, ~2,900 GPS pings)
2. Run the GeoPandas bottleneck analysis
3. Cluster customers into 8 delivery zones with K-Means
4. Optimize each zone's route with NetworkX
5. Export Power BI-ready CSVs to `powerbi/`
6. Render preview charts to `assets/`

### Run against your own data / S3

```bash
export DELIVERY_S3_BUCKET=your-bucket-name
export AWS_REGION=us-east-1
# configure AWS credentials via `aws configure` or environment variables

python main.py --skip-generate --use-s3
```

Point `data/raw/` at your real `depots.csv` / `customers.csv` / `orders.csv`
/ `gps_telemetry.csv` (same schema as `sql/schema.sql`) and the rest of the
pipeline runs unchanged.

### Run individual steps

```bash
python generate_data.py          # synthetic data
python geospatial_analysis.py    # bottleneck analysis
python clustering.py              # K-Means zoning
python routing.py                 # route optimization
python export_powerbi.py         # Power BI extracts
python visualize.py               # README preview charts
```

---

## SQL Layer

`sql/schema.sql` defines a small star schema (dimensions: depots,
customers, orders; facts: telemetry, zone speed stats, bottlenecks,
delivery-window impact, route summary) intended for Athena over the S3
`processed/` prefix, or any standard RDBMS.

`sql/analysis_queries.sql` has the queries behind the dashboard KPIs:
on-time-risk %, top congestion hotspots, fleet-wide before/after route
savings, driver-level congestion exposure, and workload balance across
zones.

---

## Power BI Dashboard

Import the CSVs from `powerbi/` (or connect directly to the equivalent S3
prefix / Athena tables) and build:

- **KPI cards** from `kpi_headline.csv` — avg. time/distance saved, fuel
  cost saved, % of orders at congestion risk.
- **Zone map** — plot `dim_customers.csv` (lat/lon, colored by `zone_id`)
  against `dim_zones.csv` centroids.
- **Congestion heatmap** — `fact_zone_speed_stats.csv`, colored by
  `avg_speed_kph`, with a filter for the flagged bottleneck cells.
- **Before/after route comparison** — bar chart from
  `fact_route_summary.csv` (`naive_minutes` vs `optimized_minutes` per zone).
- **Delivery window risk table** — `fact_delivery_window_impact.csv`,
  filterable by `promised_window` / `driver_id`, sourced from
  `sql/analysis_queries.sql` query #6 for the time-of-day breakdown.

Relationships: `fact_delivery_window_impact[zone_id]` → `dim_zones[zone_id]`,
`fact_delivery_window_impact[customer_id]` → `dim_customers[customer_id]`,
`fact_route_summary[zone_id]` → `dim_zones[zone_id]`.

---

## Notes on Method

- **Bottleneck detection**: pings are joined to a 2 km×2 km grid; cells in
  the bottom quartile of average speed (with ≥5 pings for statistical
  reliability) are flagged as bottlenecks. Per-order congestion minutes are
  estimated by comparing time spent inside bottleneck cells against a
  metro-wide free-flow speed baseline.
- **Zone count (k)**: chosen via elbow/silhouette analysis
  (`cluster_elbow.csv`); default `k=8`, configurable in `src/config.py`.
- **Route optimization**: each zone is a small (~25–40 node) instance, so a
  nearest-neighbor construction followed by 2-opt local search gets close
  to optimal in milliseconds — no need for a heavier TSP solver at this
  scale. For larger zones, this is the natural place to swap in
  Or-Tools or a proper metaheuristic (simulated annealing, LKH).
