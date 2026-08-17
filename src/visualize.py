"""
visualize.py
-------------
Generates static PNG visuals (for the README / repo preview) that mirror
what the interactive Power BI dashboard shows: the delivery-zone map,
congestion bottlenecks, an example optimized route, and the K-Means
elbow curve.

Outputs (assets/):
    zones_map.png
    bottlenecks_map.png
    optimized_route_example.png
    kmeans_elbow.png
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point

from config import RAW_DIR, PROCESSED_DIR, ASSETS_DIR

PALETTE = plt.get_cmap("tab10")


def plot_zones_map():
    customers = pd.read_csv(PROCESSED_DIR / "customer_clusters.csv")
    centroids = pd.read_csv(PROCESSED_DIR / "zone_centroids.csv")
    depots = pd.read_csv(RAW_DIR / "depots.csv")

    fig, ax = plt.subplots(figsize=(9, 8))
    zones = sorted(customers["zone_id"].unique())
    for i, z in enumerate(zones):
        sub = customers[customers["zone_id"] == z]
        ax.scatter(sub["lon"], sub["lat"], s=18, color=PALETTE(i % 10), label=z, alpha=0.8)

    ax.scatter(centroids["centroid_lon"], centroids["centroid_lat"],
               marker="X", s=180, color="black", label="Zone centroid", zorder=5)
    ax.scatter(depots["lon"], depots["lat"], marker="s", s=160,
               color="red", edgecolor="white", linewidth=1.2, label="Depot", zorder=6)

    ax.set_title("Delivery Zones — K-Means Clustering", fontsize=14, fontweight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.legend(bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8, ncol=1)
    fig.tight_layout()
    fig.savefig(ASSETS_DIR / "zones_map.png", dpi=150)
    plt.close(fig)


def plot_bottlenecks_map():
    telemetry = pd.read_csv(RAW_DIR / "gps_telemetry.csv")
    stats = pd.read_csv(PROCESSED_DIR / "zone_speed_stats.csv")
    bottlenecks = pd.read_csv(PROCESSED_DIR / "bottlenecks.csv")

    # Re-derive cell centroids in lat/lon for plotting by rejoining pings->cells
    gdf = gpd.GeoDataFrame(
        telemetry,
        geometry=[Point(xy) for xy in zip(telemetry["lon"], telemetry["lat"])],
        crs="EPSG:4326",
    )
    gdf_m = gdf.to_crs(epsg=3857)

    from geospatial_analysis import build_grid, assign_cells
    gdf["x_m"], gdf["y_m"] = gdf_m.geometry.x, gdf_m.geometry.y
    grid = build_grid(gdf)
    joined = assign_cells(gdf, grid)

    cell_latlon = (
        joined.groupby("cell_id")[["lat", "lon"]].mean().reset_index()
    )
    stats = stats.merge(cell_latlon, on="cell_id", how="left")
    bottleneck_ids = set(bottlenecks["cell_id"])

    fig, ax = plt.subplots(figsize=(9, 8))
    normal = stats[~stats["cell_id"].isin(bottleneck_ids)]
    hot = stats[stats["cell_id"].isin(bottleneck_ids)]

    sc = ax.scatter(normal["lon"], normal["lat"], c=normal["avg_speed_kph"],
                     cmap="Greens", s=60, edgecolor="grey", linewidth=0.3, label="Normal flow")
    ax.scatter(hot["lon"], hot["lat"], c="red", s=90, marker="^",
               edgecolor="black", linewidth=0.5, label="Bottleneck zone", zorder=5)

    cbar = fig.colorbar(sc, ax=ax)
    cbar.set_label("Avg speed (kph)")
    ax.set_title("Congestion Bottleneck Zones", fontsize=14, fontweight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.legend(loc="upper left", fontsize=9)
    fig.tight_layout()
    fig.savefig(ASSETS_DIR / "bottlenecks_map.png", dpi=150)
    plt.close(fig)


def plot_optimized_route_example():
    routes = pd.read_csv(PROCESSED_DIR / "optimized_routes.csv")
    summary = pd.read_csv(PROCESSED_DIR / "route_summary.csv")

    # Pick the zone with the most stops as the showcase example
    zone_id = summary.sort_values("n_stops", ascending=False).iloc[0]["zone_id"]
    route = routes[routes["zone_id"] == zone_id].sort_values("stop_seq")
    stats_row = summary[summary["zone_id"] == zone_id].iloc[0]

    fig, ax = plt.subplots(figsize=(8, 7))
    ax.plot(route["lon"], route["lat"], "-o", color="#2563eb", markersize=6,
            linewidth=1.6, zorder=3)
    depot_row = route.iloc[0]
    ax.scatter([depot_row["lon"]], [depot_row["lat"]], marker="s", s=180,
               color="red", edgecolor="white", linewidth=1.2, label="Depot", zorder=5)

    for i, row in route.iterrows():
        if row["customer_id"] != "DEPOT":
            ax.annotate(str(int(row["stop_seq"])), (row["lon"], row["lat"]),
                        fontsize=7, xytext=(3, 3), textcoords="offset points")

    ax.set_title(
        f"Optimized Route Example — Zone {zone_id}\n"
        f"{stats_row['naive_minutes']:.0f} min -> {stats_row['optimized_minutes']:.0f} min "
        f"({stats_row['pct_time_improvement']:.0f}% faster)",
        fontsize=12, fontweight="bold"
    )
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.legend(loc="best", fontsize=9)
    fig.tight_layout()
    fig.savefig(ASSETS_DIR / "optimized_route_example.png", dpi=150)
    plt.close(fig)


def plot_kmeans_elbow():
    elbow = pd.read_csv(PROCESSED_DIR / "cluster_elbow.csv")

    fig, ax1 = plt.subplots(figsize=(7, 5))
    ax1.plot(elbow["k"], elbow["inertia"], "-o", color="#2563eb", label="Inertia")
    ax1.set_xlabel("Number of clusters (k)")
    ax1.set_ylabel("Inertia", color="#2563eb")
    ax1.tick_params(axis="y", labelcolor="#2563eb")

    ax2 = ax1.twinx()
    ax2.plot(elbow["k"], elbow["silhouette"], "-s", color="#dc2626", label="Silhouette")
    ax2.set_ylabel("Silhouette score", color="#dc2626")
    ax2.tick_params(axis="y", labelcolor="#dc2626")

    ax1.set_title("K-Means: Elbow & Silhouette Analysis", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ASSETS_DIR / "kmeans_elbow.png", dpi=150)
    plt.close(fig)


def main():
    plot_zones_map()
    print(f"Wrote {ASSETS_DIR / 'zones_map.png'}")
    plot_bottlenecks_map()
    print(f"Wrote {ASSETS_DIR / 'bottlenecks_map.png'}")
    plot_optimized_route_example()
    print(f"Wrote {ASSETS_DIR / 'optimized_route_example.png'}")
    plot_kmeans_elbow()
    print(f"Wrote {ASSETS_DIR / 'kmeans_elbow.png'}")


if __name__ == "__main__":
    main()
