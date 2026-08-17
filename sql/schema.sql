-- =============================================================================
-- schema.sql
-- Warehouse schema for the last-mile delivery optimization project.
-- Designed to be loaded via Athena (querying the S3 processed/ prefix
-- directly) or any standard RDBMS (Postgres/MySQL/Redshift) for BI access.
-- =============================================================================

CREATE TABLE IF NOT EXISTS depots (
    depot_id        VARCHAR(10)     PRIMARY KEY,
    name            VARCHAR(100)    NOT NULL,
    lat             DECIMAL(9,6)    NOT NULL,
    lon             DECIMAL(9,6)    NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id     VARCHAR(10)     PRIMARY KEY,
    lat             DECIMAL(9,6)    NOT NULL,
    lon             DECIMAL(9,6)    NOT NULL,
    delivery_window VARCHAR(20)     NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id        VARCHAR(10)     PRIMARY KEY,
    customer_id     VARCHAR(10)     NOT NULL REFERENCES customers(customer_id),
    depot_id        VARCHAR(10)     NOT NULL REFERENCES depots(depot_id),
    driver_id       VARCHAR(10)     NOT NULL,
    order_date      DATE            NOT NULL,
    promised_window VARCHAR(20)     NOT NULL
);

CREATE TABLE IF NOT EXISTS gps_telemetry (
    ping_id         BIGINT          GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    driver_id       VARCHAR(10)     NOT NULL,
    order_id        VARCHAR(10)     NOT NULL REFERENCES orders(order_id),
    ts              TIMESTAMP       NOT NULL,
    lat             DECIMAL(9,6)    NOT NULL,
    lon             DECIMAL(9,6)    NOT NULL,
    speed_kph        DECIMAL(5,1)    NOT NULL
);

-- ---------------------------------------------------------------------------
-- Analytical / derived tables — populated by the Python pipeline
-- (geospatial_analysis.py, clustering.py, routing.py) and pushed to S3 /
-- the warehouse for Power BI to consume directly.
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS zone_speed_stats (
    cell_id             INT             PRIMARY KEY,
    avg_speed_kph        DECIMAL(5,1),
    min_speed_kph         DECIMAL(5,1),
    ping_count          INT,
    rush_avg_speed_kph    DECIMAL(5,1),
    congestion_ratio    DECIMAL(5,3)
);

CREATE TABLE IF NOT EXISTS bottlenecks (
    cell_id             INT             PRIMARY KEY REFERENCES zone_speed_stats(cell_id),
    avg_speed_kph        DECIMAL(5,1),
    is_bottleneck       BOOLEAN
);

CREATE TABLE IF NOT EXISTS delivery_window_impact (
    order_id                   VARCHAR(10) PRIMARY KEY REFERENCES orders(order_id),
    driver_id                  VARCHAR(10),
    total_minutes              DECIMAL(6,1),
    congestion_minutes_lost    DECIMAL(6,1),
    pct_in_bottleneck          DECIMAL(5,1)
);

CREATE TABLE IF NOT EXISTS customer_clusters (
    customer_id     VARCHAR(10)     PRIMARY KEY REFERENCES customers(customer_id),
    zone_id         VARCHAR(5)      NOT NULL
);

CREATE TABLE IF NOT EXISTS zone_centroids (
    zone_id         VARCHAR(5)      PRIMARY KEY,
    centroid_lat    DECIMAL(9,6),
    centroid_lon    DECIMAL(9,6),
    n_customers     INT
);

CREATE TABLE IF NOT EXISTS optimized_routes (
    zone_id         VARCHAR(5)      NOT NULL REFERENCES zone_centroids(zone_id),
    stop_seq        INT             NOT NULL,
    customer_id     VARCHAR(10)     NOT NULL,
    lat             DECIMAL(9,6),
    lon             DECIMAL(9,6),
    PRIMARY KEY (zone_id, stop_seq)
);

CREATE TABLE IF NOT EXISTS route_summary (
    zone_id                     VARCHAR(5)  PRIMARY KEY REFERENCES zone_centroids(zone_id),
    n_stops                     INT,
    naive_minutes                DECIMAL(7,1),
    optimized_minutes           DECIMAL(7,1),
    pct_time_improvement        DECIMAL(5,1),
    naive_km                     DECIMAL(7,1),
    optimized_km                 DECIMAL(7,1),
    pct_distance_improvement    DECIMAL(5,1),
    est_fuel_cost_saved_usd     DECIMAL(8,2)
);

-- Helpful indexes for common BI filter patterns
CREATE INDEX IF NOT EXISTS idx_orders_driver ON orders(driver_id);
CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date);
CREATE INDEX IF NOT EXISTS idx_telemetry_order ON gps_telemetry(order_id);
CREATE INDEX IF NOT EXISTS idx_telemetry_ts ON gps_telemetry(ts);
