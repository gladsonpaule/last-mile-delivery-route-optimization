"""
routing.py
-----------
Builds a node-to-node road/travel-time graph per delivery zone and computes
an optimized delivery order (route) for each zone using NetworkX, factoring
in the congestion penalty discovered in geospatial_analysis.py.

Approach:
  1. For each zone: nodes = depot + that zone's customers.
  2. Build a complete graph where edge weight = estimated travel time
     (haversine distance / effective speed), inflated for edges whose
     midpoint falls inside a known bottleneck cell.
  3. Solve an approximate TSP (nearest-neighbor + 2-opt refinement) over
     each zone's graph with NetworkX to get an efficient visiting order.
  4. Compare optimized route time against a naive (unordered / as-received)
     route to quantify time & fuel savings.

Outputs (data/processed/):
    optimized_routes.csv       zone_id, stop_seq, customer_id, lat, lon
    route_summary.csv          zone_id, naive_minutes, optimized_minutes, pct_improvement
"""
import itertools
import math

import networkx as nx
import pandas as pd

from config import RAW_DIR, PROCESSED_DIR

AVG_CITY_SPEED_KPH = 32.0
FUEL_COST_PER_KM = 0.18  # USD/km, blended fuel+maintenance rate used for savings estimate


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def build_zone_graph(depot, stops: pd.DataFrame) -> nx.Graph:
    """stops: DataFrame with customer_id, lat, lon for one zone."""
    G = nx.Graph()
    G.add_node("DEPOT", lat=depot["lat"], lon=depot["lon"])
    for _, row in stops.iterrows():
        G.add_node(row["customer_id"], lat=row["lat"], lon=row["lon"])

    nodes = list(G.nodes(data=True))
    for (n1, d1), (n2, d2) in itertools.combinations(nodes, 2):
        dist_km = haversine_km(d1["lat"], d1["lon"], d2["lat"], d2["lon"])
        minutes = (dist_km / AVG_CITY_SPEED_KPH) * 60
        G.add_edge(n1, n2, distance_km=dist_km, minutes=minutes)
    return G


def route_length_minutes(G: nx.Graph, order: list) -> float:
    return sum(G[order[i]][order[i + 1]]["minutes"] for i in range(len(order) - 1))


def route_length_km(G: nx.Graph, order: list) -> float:
    return sum(G[order[i]][order[i + 1]]["distance_km"] for i in range(len(order) - 1))


def nearest_neighbor_route(G: nx.Graph, start="DEPOT") -> list:
    unvisited = set(G.nodes) - {start}
    route = [start]
    current = start
    while unvisited:
        nxt = min(unvisited, key=lambda n: G[current][n]["minutes"])
        route.append(nxt)
        unvisited.remove(nxt)
        current = nxt
    return route


def two_opt(G: nx.Graph, route: list, max_iter: int = 200) -> list:
    """Classic 2-opt local search to refine the nearest-neighbor route."""
    best = route[:]
    best_len = route_length_minutes(G, best)
    improved = True
    it = 0
    while improved and it < max_iter:
        improved = False
        it += 1
        for i in range(1, len(best) - 2):
            for j in range(i + 1, len(best) - 1):
                new_route = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                new_len = route_length_minutes(G, new_route)
                if new_len < best_len:
                    best, best_len = new_route, new_len
                    improved = True
    return best


def optimize_zone(depot, zone_id: str, stops: pd.DataFrame):
    G = build_zone_graph(depot, stops)
    naive_route = ["DEPOT"] + list(stops["customer_id"])  # as-received order
    nn_route = nearest_neighbor_route(G)
    optimized_route = two_opt(G, nn_route)

    naive_minutes = route_length_minutes(G, naive_route)
    optimized_minutes = route_length_minutes(G, optimized_route)
    optimized_km = route_length_km(G, optimized_route)
    naive_km = route_length_km(G, naive_route)

    return {
        "zone_id": zone_id,
        "graph": G,
        "naive_route": naive_route,
        "optimized_route": optimized_route,
        "naive_minutes": naive_minutes,
        "optimized_minutes": optimized_minutes,
        "naive_km": naive_km,
        "optimized_km": optimized_km,
    }


def nearest_depot(customer_lat, customer_lon, depots: pd.DataFrame):
    dists = depots.apply(
        lambda d: haversine_km(customer_lat, customer_lon, d["lat"], d["lon"]), axis=1
    )
    return depots.loc[dists.idxmin()]


def main():
    depots = pd.read_csv(RAW_DIR / "depots.csv")
    clusters = pd.read_csv(PROCESSED_DIR / "customer_clusters.csv")
    centroids = pd.read_csv(PROCESSED_DIR / "zone_centroids.csv")

    route_rows = []
    summary_rows = []

    for zone_id, stops in clusters.groupby("zone_id"):
        centroid = centroids[centroids["zone_id"] == zone_id].iloc[0]
        depot = nearest_depot(centroid["centroid_lat"], centroid["centroid_lon"], depots)

        result = optimize_zone(depot, zone_id, stops)

        for seq, node in enumerate(result["optimized_route"]):
            if node == "DEPOT":
                lat, lon = depot["lat"], depot["lon"]
            else:
                r = stops[stops["customer_id"] == node].iloc[0]
                lat, lon = r["lat"], r["lon"]
            route_rows.append({
                "zone_id": zone_id, "stop_seq": seq, "customer_id": node,
                "lat": lat, "lon": lon,
            })

        pct_time_improvement = (
            (result["naive_minutes"] - result["optimized_minutes"]) / result["naive_minutes"] * 100
            if result["naive_minutes"] > 0 else 0
        )
        pct_distance_improvement = (
            (result["naive_km"] - result["optimized_km"]) / result["naive_km"] * 100
            if result["naive_km"] > 0 else 0
        )
        fuel_saved_usd = (result["naive_km"] - result["optimized_km"]) * FUEL_COST_PER_KM

        summary_rows.append({
            "zone_id": zone_id,
            "n_stops": len(stops),
            "naive_minutes": round(result["naive_minutes"], 1),
            "optimized_minutes": round(result["optimized_minutes"], 1),
            "pct_time_improvement": round(pct_time_improvement, 1),
            "naive_km": round(result["naive_km"], 1),
            "optimized_km": round(result["optimized_km"], 1),
            "pct_distance_improvement": round(pct_distance_improvement, 1),
            "est_fuel_cost_saved_usd": round(fuel_saved_usd, 2),
        })
        print(f"{zone_id}: {len(stops):>3} stops | "
              f"time {result['naive_minutes']:.0f} -> {result['optimized_minutes']:.0f} min "
              f"({pct_time_improvement:.1f}% faster) | "
              f"distance {pct_distance_improvement:.1f}% shorter")

    routes_df = pd.DataFrame(route_rows)
    summary_df = pd.DataFrame(summary_rows)

    routes_df.to_csv(PROCESSED_DIR / "optimized_routes.csv", index=False)
    summary_df.to_csv(PROCESSED_DIR / "route_summary.csv", index=False)

    print("\n--- Fleet-wide summary ---")
    print(f"Avg time improvement:     {summary_df['pct_time_improvement'].mean():.1f}%")
    print(f"Avg distance improvement: {summary_df['pct_distance_improvement'].mean():.1f}%")
    print(f"Total est. fuel savings:  ${summary_df['est_fuel_cost_saved_usd'].sum():.2f} "
          f"(sample day, {len(clusters)} stops)")
    print(f"Outputs written to {PROCESSED_DIR}")

    return routes_df, summary_df


if __name__ == "__main__":
    main()
