import os
import time
import json
import logging
from datetime import datetime
from ingestion.eia_prices import fetch_brent_prices
from ingestion.gdelt_news import fetch_gdelt_news
from ingestion.ofac_sanctions import fetch_ofac_sanctions

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def run_pipeline():
    """
    Runs the entire ingestion pipeline:
    1. Brent crude prices
    2. GDELT geopolitical news
    3. OFAC SDN list
    Writes a summary metadata file to data/raw/ingestion_summary.json.
    """
    logging.info("==================================================")
    logging.info("Starting Energy Supply Chain Resilience Ingestion")
    logging.info("==================================================")
    
    start_time = time.time()
    summary = {
        "timestamp": datetime.now().isoformat(),
        "stages": {}
    }
    
    # 1. Brent prices
    logging.info("[Stage 1/3] Fetching Brent Crude Prices...")
    try:
        price_count = fetch_brent_prices()
        summary["stages"]["brent_prices"] = {
            "status": "success" if price_count > 0 else "failed",
            "records_count": price_count,
            "file": "data/raw/brent_prices.json"
        }
    except Exception as e:
        logging.error(f"Stage 1 failed: {e}")
        summary["stages"]["brent_prices"] = {
            "status": "failed",
            "error": str(e),
            "records_count": 0
        }

    # 2. GDELT news
    logging.info("[Stage 2/3] Fetching Geopolitical News from GDELT...")
    try:
        news_count = fetch_gdelt_news()
        summary["stages"]["geopolitical_news"] = {
            "status": "success" if news_count > 0 else "failed",
            "records_count": news_count,
            "file": "data/raw/geopolitical_news.json"
        }
    except Exception as e:
        logging.error(f"Stage 2 failed: {e}")
        summary["stages"]["geopolitical_news"] = {
            "status": "failed",
            "error": str(e),
            "records_count": 0
        }

    # 3. OFAC SDN list
    logging.info("[Stage 3/3] Fetching OFAC SDN Sanctions List...")
    try:
        # For demo purposes, we will default to force_download=False to run fast, 
        # but the function will check if it already exists.
        sanctions_count = fetch_ofac_sanctions(force_download=False)
        summary["stages"]["ofac_sanctions"] = {
            "status": "success" if sanctions_count > 0 else "failed",
            "records_count": sanctions_count,
            "file": "data/raw/ofac_sdn.json"
        }
    except Exception as e:
        logging.error(f"Stage 3 failed: {e}")
        summary["stages"]["ofac_sanctions"] = {
            "status": "failed",
            "error": str(e),
            "records_count": 0
        }

    duration = time.time() - start_time
    summary["duration_seconds"] = round(duration, 2)
    
    # Save pipeline summary
    summary_path = "data/raw/ingestion_summary.json"
    os.makedirs(os.path.dirname(summary_path), exist_ok=True)
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)
        
    logging.info("==================================================")
    logging.info("Ingestion Pipeline Execution Complete!")
    logging.info(f"Total Duration: {summary['duration_seconds']} seconds")
    logging.info("Summary of stages:")
    for stage, details in summary["stages"].items():
        status_symbol = "✓" if details["status"] == "success" else "✗"
        logging.info(f"  {status_symbol} {stage}: {details['status']} ({details['records_count']} records)")
    logging.info("==================================================")

if __name__ == "__main__":
    run_pipeline()
