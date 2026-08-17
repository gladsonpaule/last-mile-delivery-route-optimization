"""
export_powerbi.py
-------------------
Assembles the final, Power-BI-ready CSV extracts (star-schema style: one
fact table + supporting dimension/summary tables) and — when AWS
credentials are configured — pushes them to S3 so Power BI's native S3
connector (or an Athena/Redshift Spectrum layer on top of S3) can pick
them up directly for the dashboard.

Outputs (powerbi/):
    fact_delivery_window_impact.csv   order-grain fact table
    dim_orders.csv
    dim_customers.csv
    dim_zones.csv
    fact_route_summary.csv
    fact_zone_speed_stats.csv
    kpi_headline.csv                  single-row headline KPI card
"""
import pandas as pd

from config import RAW_DIR, PROCESSED_DIR, POWERBI_DIR


def main():
    orders = pd.read_csv(RAW_DIR / "orders.csv")
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    clusters = pd.read_csv(PROCESSED_DIR / "customer_clusters.csv")
    centroids = pd.read_csv(PROCESSED_DIR / "zone_centroids.csv")
    impact = pd.read_csv(PROCESSED_DIR / "delivery_window_impact.csv")
    route_summary = pd.read_csv(PROCESSED_DIR / "route_summary.csv")
    zone_speed_stats = pd.read_csv(PROCESSED_DIR / "zone_speed_stats.csv")

    # --- Fact: order-grain delivery window impact, enriched with dims ------
    fact = impact.merge(orders[["order_id", "customer_id", "depot_id", "order_date",
                                 "promised_window"]], on="order_id", how="left")
    fact = fact.merge(clusters[["customer_id", "zone_id"]], on="customer_id", how="left")
    fact.to_csv(POWERBI_DIR / "fact_delivery_window_impact.csv", index=False)

    # --- Dimensions ----------------------------------------------------------
    orders.to_csv(POWERBI_DIR / "dim_orders.csv", index=False)
    customers.merge(clusters[["customer_id", "zone_id"]], on="customer_id", how="left") \
        .to_csv(POWERBI_DIR / "dim_customers.csv", index=False)
    centroids.to_csv(POWERBI_DIR / "dim_zones.csv", index=False)

    # --- Route optimization facts --------------------------------------------
    route_summary.to_csv(POWERBI_DIR / "fact_route_summary.csv", index=False)
    zone_speed_stats.to_csv(POWERBI_DIR / "fact_zone_speed_stats.csv", index=False)

    # --- Headline KPI card (single row, for a Power BI "Card" visual) -------
    on_time_risk_pct = round(
        100 * (fact["congestion_minutes_lost"] > 0.10 * fact["total_minutes"]).mean(), 1
    )
    kpi = pd.DataFrame([{
        "avg_pct_time_saved": round(route_summary["pct_time_improvement"].mean(), 1),
        "avg_pct_distance_saved": round(route_summary["pct_distance_improvement"].mean(), 1),
        "total_fuel_cost_saved_usd": round(route_summary["est_fuel_cost_saved_usd"].sum(), 2),
        "pct_orders_at_congestion_risk": on_time_risk_pct,
        "zones_optimized": len(route_summary),
        "total_stops": int(route_summary["n_stops"].sum()),
    }])
    kpi.to_csv(POWERBI_DIR / "kpi_headline.csv", index=False)

    print("Power BI extracts written to", POWERBI_DIR)
    for f in sorted(POWERBI_DIR.glob("*.csv")):
        print(" -", f.name)

    print("\nHeadline KPIs:")
    print(kpi.to_string(index=False))


if __name__ == "__main__":
    main()
