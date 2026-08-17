-- =============================================================================
-- analysis_queries.sql
-- Analytical queries used to power the Power BI dashboard KPIs and to
-- validate the Python pipeline's outputs against the warehouse.
-- =============================================================================

-- 1. On-time delivery rate impact: orders whose congestion exposure pushed
--    them past a 10% overrun of their allotted window time.
SELECT
    ROUND(100.0 * SUM(CASE WHEN congestion_minutes_lost > 0.10 * total_minutes
                            THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_orders_at_risk,
    ROUND(AVG(congestion_minutes_lost), 1)                    AS avg_minutes_lost_per_order,
    ROUND(SUM(congestion_minutes_lost), 1)                    AS total_minutes_lost
FROM delivery_window_impact;

-- 2. Top 10 worst congestion zones (bottlenecks), for the "hotspot" map/table.
SELECT
    b.cell_id,
    b.avg_speed_kph,
    s.rush_avg_speed_kph,
    s.ping_count,
    ROUND(s.congestion_ratio * 100, 1) AS congestion_pct
FROM bottlenecks b
JOIN zone_speed_stats s ON s.cell_id = b.cell_id
ORDER BY b.avg_speed_kph ASC
LIMIT 10;

-- 3. Fleet-wide before/after route optimization summary (headline KPI card).
SELECT
    COUNT(*)                                   AS zones_optimized,
    SUM(n_stops)                               AS total_stops,
    ROUND(AVG(pct_time_improvement), 1)        AS avg_pct_time_saved,
    ROUND(AVG(pct_distance_improvement), 1)    AS avg_pct_distance_saved,
    ROUND(SUM(est_fuel_cost_saved_usd), 2)     AS total_fuel_cost_saved_usd
FROM route_summary;

-- 4. Driver-level congestion exposure — flags drivers most affected by
--    bottleneck regions, useful for shift/route reassignment.
SELECT
    dwi.driver_id,
    COUNT(*)                                   AS orders,
    ROUND(AVG(dwi.pct_in_bottleneck), 1)       AS avg_pct_time_in_bottleneck,
    ROUND(SUM(dwi.congestion_minutes_lost), 1) AS total_minutes_lost
FROM delivery_window_impact dwi
GROUP BY dwi.driver_id
ORDER BY total_minutes_lost DESC
LIMIT 15;

-- 5. Zone-level workload balance — customers per delivery zone, to check
--    K-Means didn't produce lopsided routes.
SELECT
    zc.zone_id,
    zc.n_customers,
    rs.naive_minutes,
    rs.optimized_minutes,
    rs.pct_time_improvement
FROM zone_centroids zc
JOIN route_summary rs ON rs.zone_id = zc.zone_id
ORDER BY zc.n_customers DESC;

-- 6. Delivery-window promise vs. actual congestion exposure by time-of-day
--    bucket (feeds the "peak traffic impact" chart in Power BI).
SELECT
    o.promised_window,
    COUNT(*)                                   AS n_orders,
    ROUND(AVG(dwi.congestion_minutes_lost), 1) AS avg_minutes_lost
FROM orders o
JOIN delivery_window_impact dwi ON dwi.order_id = o.order_id
GROUP BY o.promised_window
ORDER BY o.promised_window;
