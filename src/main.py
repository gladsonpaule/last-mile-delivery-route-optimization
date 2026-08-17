"""
main.py
--------
End-to-end pipeline orchestrator:

    1. generate_data      -> simulate raw GPS telemetry + order data
                              (skip this if real data already sits in
                              data/raw/ or in S3)
    2. s3_utils            -> sync raw data to/from S3 (skipped gracefully
                              if no AWS credentials are configured)
    3. geospatial_analysis -> GeoPandas bottleneck / congestion analysis
    4. clustering           -> K-Means delivery zone clustering
    5. routing              -> NetworkX route optimization per zone
    6. export_powerbi      -> assemble star-schema CSV extracts for Power BI
    7. visualize            -> render static PNG previews for the README

Run:
    python src/main.py
    python src/main.py --skip-generate      # use existing data/raw files
    python src/main.py --use-s3             # sync with S3 if configured
"""
import argparse
import time

import generate_data
import geospatial_analysis
import clustering
import routing
import export_powerbi
import visualize
import s3_utils

from config import RAW_DIR, PROCESSED_DIR


def step(name, fn, *args, **kwargs):
    print(f"\n{'='*70}\nSTEP: {name}\n{'='*70}")
    t0 = time.time()
    result = fn(*args, **kwargs)
    print(f"[{name}] done in {time.time() - t0:.1f}s")
    return result


def main():
    parser = argparse.ArgumentParser(description="Last-mile delivery optimization pipeline")
    parser.add_argument("--skip-generate", action="store_true",
                         help="Skip synthetic data generation; use existing data/raw files")
    parser.add_argument("--use-s3", action="store_true",
                         help="Upload raw data and processed outputs to S3 if credentials are available")
    args = parser.parse_args()

    if not args.skip_generate:
        step("Generate synthetic raw data", generate_data.main)
    else:
        print("Skipping data generation, using existing files in data/raw/")

    if args.use_s3:
        if step("Check S3 availability", s3_utils.is_s3_available):
            step("Upload raw telemetry to S3", s3_utils.upload_raw_telemetry, RAW_DIR)
        else:
            print("Continuing with local data only.")

    step("Geospatial bottleneck analysis (GeoPandas)", geospatial_analysis.main)
    step("K-Means delivery zone clustering", clustering.main)
    step("NetworkX route optimization", routing.main)
    step("Export Power BI extracts", export_powerbi.main)
    step("Render static visualization assets", visualize.main)

    if args.use_s3 and s3_utils.is_s3_available():
        step("Upload processed outputs to S3", s3_utils.upload_processed_outputs, PROCESSED_DIR)

    print("\nPipeline complete.")
    print(f" Raw data:        {RAW_DIR}")
    print(f" Processed data:  {PROCESSED_DIR}")
    print(f" Power BI CSVs:   {PROCESSED_DIR.parent.parent / 'powerbi'}")
    print(f" Visual assets:   {PROCESSED_DIR.parent.parent / 'assets'}")


if __name__ == "__main__":
    main()
