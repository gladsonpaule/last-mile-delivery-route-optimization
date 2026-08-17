"""
clustering.py
--------------
Groups customer delivery locations into compact geographic zones using
K-Means, so each zone can be assigned to a single driver/route instead of
routes crisscrossing the whole metro area. Also determines the best number
of clusters via a simple elbow/silhouette check.

Outputs (data/processed/):
    customer_clusters.csv     customer_id, lat, lon, zone_id
    zone_centroids.csv        zone_id, centroid_lat, centroid_lon, n_customers
    cluster_elbow.csv         inertia per k, for the elbow chart in Power BI
"""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

from config import RAW_DIR, PROCESSED_DIR, NUM_ZONES, RANDOM_SEED


def load_customers() -> pd.DataFrame:
    return pd.read_csv(RAW_DIR / "customers.csv")


def find_best_k(coords: np.ndarray, k_range=range(3, 13)) -> pd.DataFrame:
    rows = []
    for k in k_range:
        km = KMeans(n_clusters=k, random_state=RANDOM_SEED, n_init=10)
        labels = km.fit_predict(coords)
        sil = silhouette_score(coords, labels) if k > 1 else np.nan
        rows.append({"k": k, "inertia": km.inertia_, "silhouette": sil})
    return pd.DataFrame(rows)


def cluster_customers(customers: pd.DataFrame, k: int = NUM_ZONES):
    coords = customers[["lat", "lon"]].to_numpy()
    km = KMeans(n_clusters=k, random_state=RANDOM_SEED, n_init=10)
    labels = km.fit_predict(coords)

    customers = customers.copy()
    customers["zone_id"] = [f"Z{i+1:02d}" for i in labels]

    centroids = pd.DataFrame(km.cluster_centers_, columns=["centroid_lat", "centroid_lon"])
    centroids["zone_id"] = [f"Z{i+1:02d}" for i in range(k)]
    counts = customers["zone_id"].value_counts().rename("n_customers")
    centroids = centroids.merge(counts, left_on="zone_id", right_index=True)

    return customers, centroids[["zone_id", "centroid_lat", "centroid_lon", "n_customers"]]


def main():
    customers = load_customers()
    coords = customers[["lat", "lon"]].to_numpy()

    print("Evaluating cluster count (elbow/silhouette)...")
    elbow_df = find_best_k(coords)
    elbow_df.to_csv(PROCESSED_DIR / "cluster_elbow.csv", index=False)

    print(f"Clustering customers into {NUM_ZONES} delivery zones with K-Means...")
    customers_clustered, centroids = cluster_customers(customers, k=NUM_ZONES)

    customers_clustered.to_csv(PROCESSED_DIR / "customer_clusters.csv", index=False)
    centroids.to_csv(PROCESSED_DIR / "zone_centroids.csv", index=False)

    print(centroids.to_string(index=False))
    print(f"Outputs written to {PROCESSED_DIR}")

    return customers_clustered, centroids


if __name__ == "__main__":
    main()
