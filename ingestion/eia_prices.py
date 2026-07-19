import os
import json
import logging
from datetime import datetime, timedelta
import pandas as pd
import requests

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def fetch_brent_prices(api_key=None, output_path="data/raw/brent_prices.json"):
    """
    Fetches Brent Crude price history.
    Tries EIA API if api_key (or environment variable EIA_API_KEY) is available.
    Falls back to Yahoo Finance (BZ=F) if EIA fails or is unavailable.
    Falls back to generating synthetic daily price data if both fail.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    api_key = api_key or os.getenv("EIA_API_KEY")
    success = False
    price_data = []

    # 1. Try EIA API
    if api_key:
        logging.info("Attempting to fetch Brent crude prices from EIA API...")
        try:
            # Weekly Brent spot price series ID: PET.RBRTE.W (v2 URL format)
            # Daily spot price: PET.RBRTE.D
            url = "https://api.eia.gov/v2/petroleum/pri/spt/data/"
            params = {
                "api_key": api_key,
                "frequency": "daily",
                "data[0]": "value",
                "facets[series][]": "RBRTE",
                "sort[0][column]": "period",
                "sort[0][direction]": "desc",
                "length": 1000  # limit to last 1000 days
            }
            
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                data = response.json()
                # Parse EIA v2 JSON response structure
                if "response" in data and "data" in data["response"]:
                    records = data["response"]["data"]
                    for record in records:
                        period = record.get("period")  # typically YYYY-MM-DD
                        value = record.get("value")
                        if period and value is not None:
                            price_data.append({
                                "date": period,
                                "price": float(value),
                                "source": "EIA"
                            })
                    if price_data:
                        # Sort by date ascending
                        price_data.sort(key=lambda x: x["date"])
                        logging.info(f"Successfully fetched {len(price_data)} records from EIA API.")
                        success = True
            else:
                logging.warning(f"EIA API request failed with status code {response.status_code}: {response.text}")
        except Exception as e:
            logging.error(f"Error calling EIA API: {e}")

    # 2. Try Yahoo Finance Fallback
    if not success:
        logging.info("Attempting to fetch Brent crude prices from Yahoo Finance fallback...")
        try:
            import yfinance as yf
            # BZ=F is the symbol for Brent Crude Oil Futures on Yahoo Finance
            ticker = yf.Ticker("BZ=F")
            # Fetch last 2 years of daily data
            df = ticker.history(period="2y")
            if not df.empty:
                df = df.reset_index()
                # Format date to YYYY-MM-DD
                df['Date'] = df['Date'].dt.strftime('%Y-%m-%d')
                for _, row in df.iterrows():
                    price_data.append({
                        "date": row['Date'],
                        "price": float(row['Close']),
                        "source": "YahooFinance"
                    })
                logging.info(f"Successfully fetched {len(price_data)} records from Yahoo Finance.")
                success = True
        except Exception as e:
            logging.error(f"Error fetching from Yahoo Finance: {e}")

    # 3. Try Synthetic Data Generator as absolute fallback (ensures demo safety)
    if not success:
        logging.warning("Both EIA API and Yahoo Finance failed. Generating synthetic Brent prices for demo...")
        try:
            # Generate daily prices for last 365 days
            start_date = datetime.now() - timedelta(days=365)
            import numpy as np
            np.random.seed(42)
            
            current_price = 78.50  # starting price
            dates = [ (start_date + timedelta(days=i)).strftime('%Y-%m-%d') for i in range(365) ]
            
            for date in dates:
                # Random walk simulation
                change = np.random.normal(0, 1.2)  # daily volatility
                current_price = max(40.0, current_price + change)  # floor at $40
                price_data.append({
                    "date": date,
                    "price": round(float(current_price), 2),
                    "source": "Synthetic"
                })
            logging.info(f"Generated {len(price_data)} synthetic Brent price records.")
            success = True
        except Exception as e:
            logging.error(f"Error generating synthetic data: {e}")

    # Save to file
    if price_data:
        # Save as structured JSON
        with open(output_path, "w") as f:
            json.dump(price_data, f, indent=2)
        logging.info(f"Price data written to {output_path}")
        return len(price_data)
    else:
        logging.error("Failed to fetch or generate any price data.")
        return 0

if __name__ == "__main__":
    fetch_brent_prices()
