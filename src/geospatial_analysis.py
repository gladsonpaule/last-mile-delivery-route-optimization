"""
geospatial_analysis.py
------------------------
Uses GeoPandas to turn raw GPS pings into a spatial dataset, grid the
service area into analysis cells, and flag "bottleneck" regions where
average speed drops sharply relative to the metro-wide baseline —
i.e. congestion pockets that are eating into delivery windows.

Outputs (data/processed/):
    telemetry_geo.parquet     full ping-level GeoDataFrame (for reuse)
    zone_speed_stats.csv       grid-cell level avg speed / ping counts
    bottlenecks.csv            grid cells flagged as bottlenecks
    delivery_window_impact.csv estimated added minutes per order from
                                congestion exposure
"""
import geopandas as gpd
import pandas as pd
import numpy as np
from shapely.geometry import Point, box

from config import RAW_DIR, PROCESSED_DIR, CITY_CENTER_LAT

GRID_CELL_KM = 2.0
BOTTLENECK_SPEED_PCTL = 0.25  # cells in the bottom quartile of avg speed


def load_telemetry() -> gpd.GeoDataFrame:
    df = pd.read_csv(RAW_DIR / "gps_telemetry.csv", parse_dates=["timestamp"])
    geometry = [Point(xy) for xy in zip(df["lon"], df["lat"])]
    gdf = gpd.GeoDataFrame(df, geometry=geometry, crs="EPSG:4326")
    # Project to a metric CRS (meters) so grid math is in real distance units.
    gdf_m = gdf.to_crs(epsg=3857)
    gdf["x_m"] = gdf_m.geometry.x
    gdf["y_m"] = gdf_m.geometry.y
    return gdf


def build_grid(gdf: gpd.GeoDataFrame, cell_km: float = GRID_CELL_KM) -> gpd.GeoDataFrame:
    """Overlay a square analysis grid on the bounding box of all pings."""
    cell_m = cell_km * 1000
    minx, miny, maxx, maxy = gdf["x_m"].min(), gdf["y_m"].min(), gdf["x_m"].max(), gdf["y_m"].max()

    xs = np.arange(minx, maxx + cell_m, cell_m)
    ys = np.arange(miny, maxy + cell_m, cell_m)

    cells = []
    cell_id = 0
    for x in xs[:-1]:
        for y in ys[:-1]:
            cells.append({"cell_id": cell_id, "geometry": box(x, y, x + cell_m, y + cell_m)})
            cell_id += 1

    grid = gpd.GeoDataFrame(cells, crs="EPSG:3857")
    return grid


def assign_cells(gdf: gpd.GeoDataFrame, grid: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    pts = gpd.GeoDataFrame(
        gdf.drop(columns="geometry"),
        geometry=gpd.points_from_xy(gdf["x_m"], gdf["y_m"]),
        crs="EPSG:3857",
    )
    joined = gpd.sjoin(pts, grid, how="left", predicate="within")
    return joined


def compute_zone_speed_stats(joined: gpd.GeoDataFrame) -> pd.DataFrame:
    joined["hour"] = joined["timestamp"].dt.hour
    joined["is_rush"] = joined["hour"].isin([7, 8, 9, 16, 17, 18])

    stats = (
        joined.groupby("cell_id")
        .agg(
            avg_speed_kph=("speed_kph", "mean"),
            min_speed_kph=("speed_kph", "min"),
            ping_count=("speed_kph", "size"),
            rush_avg_speed_kph=("speed_kph", lambda s: s[joined.loc[s.index, "is_rush"]].mean()),
        )
        .reset_index()
    )
    stats["congestion_ratio"] = 1 - (stats["rush_avg_speed_kph"] / stats["avg_speed_kph"])
    return stats.dropna(subset=["avg_speed_kph"])


def flag_bottlenecks(stats: pd.DataFrame) -> pd.DataFrame:
    # Only consider cells with a meaningful sample size
    reliable = stats[stats["ping_count"] >= 5].copy()
    threshold = reliable["avg_speed_kph"].quantile(BOTTLENECK_SPEED_PCTL)
    reliable["is_bottleneck"] = reliable["avg_speed_kph"] <= threshold
    bottlenecks = reliable[reliable["is_bottleneck"]].sort_values("avg_speed_kph")
    return bottlenecks


def estimate_delivery_window_impact(joined: gpd.GeoDataFrame, bottleneck_cells: set) -> pd.DataFrame:
    """
    For each order, estimate minutes lost to congestion by comparing the
    time spent inside flagged bottleneck cells against a free-flow speed
    baseline (metro-wide median non-rush speed).
    """
    free_flow_speed = joined.loc[~joined["is_rush"], "speed_kph"].median()

    joined["in_bottleneck"] = joined["cell_id"].isin(bottleneck_cells)
    joined_sorted = joined.sort_values(["order_id", "timestamp"])
    joined_sorted["next_ts"] = joined_sorted.groupby("order_id")["timestamp"].shift(-1)
    joined_sorted["segment_minutes"] = (
        (joined_sorted["next_ts"] - joined_sorted["timestamp"]).dt.total_seconds() / 60
    )
    joined_sorted["segment_minutes"] = joined_sorted["segment_minutes"].fillna(0).clip(lower=0)

    def lost_minutes(row):
        if not row["in_bottleneck"] or row["speed_kph"] <= 0:
            return 0.0
        expected_minutes = row["segment_minutes"] * (row["speed_kph"] / free_flow_speed)
        return max(row["segment_minutes"] - expected_minutes, 0.0)

    joined_sorted["lost_minutes"] = joined_sorted.apply(lost_minutes, axis=1)

    impact = (
        joined_sorted.groupby("order_id")
        .agg(
            driver_id=("driver_id", "first"),
            total_minutes=("segment_minutes", "sum"),
            congestion_minutes_lost=("lost_minutes", "sum"),
            pct_in_bottleneck=("in_bottleneck", "mean"),
        )
        .reset_index()
    )
    impact["pct_in_bottleneck"] = (impact["pct_in_bottleneck"] * 100).round(1)
    impact["congestion_minutes_lost"] = impact["congestion_minutes_lost"].round(1)
    return impact


def main():
    print("Loading GPS telemetry...")
    gdf = load_telemetry()

    print("Building analysis grid...")
    grid = build_grid(gdf)

    print("Spatially joining pings to grid cells...")
    joined = assign_cells(gdf, grid)

    print("Computing per-zone speed statistics...")
    stats = compute_zone_speed_stats(joined)

    print("Flagging bottleneck zones...")
    bottlenecks = flag_bottlenecks(stats)

    print("Estimating per-order delivery-window impact...")
    impact = estimate_delivery_window_impact(joined, set(bottlenecks["cell_id"]))

    stats.to_csv(PROCESSED_DIR / "zone_speed_stats.csv", index=False)
    bottlenecks.to_csv(PROCESSED_DIR / "bottlenecks.csv", index=False)
    impact.to_csv(PROCESSED_DIR / "delivery_window_impact.csv", index=False)

    print(f"Zones analyzed:        {len(stats)}")
    print(f"Bottleneck zones:      {len(bottlenecks)} "
          f"(bottom {int(BOTTLENECK_SPEED_PCTL*100)}% by avg speed)")
    print(f"Avg congestion minutes lost / order: {impact['congestion_minutes_lost'].mean():.1f}")
    print(f"Outputs written to {PROCESSED_DIR}")

    return stats, bottlenecks, impact


if __name__ == "__main__":
    main()
