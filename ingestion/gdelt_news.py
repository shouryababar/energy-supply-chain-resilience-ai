import os
import json
import logging
import requests
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def fetch_gdelt_news(output_path="data/raw/geopolitical_news.json"):
    """
    Queries GDELT DOC API for articles matching energy/geopolitical risk keywords.
    Falls back to a structured set of mock articles if GDELT fails or returns empty.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # Query words
    keywords = ["Hormuz", "Red Sea shipping", "Iran sanctions", "OPEC+"]
    # GDELT DOC API v2 expects standard URL-encoded search terms
    # We construct a query with OR logic
    query_str = ' OR '.join([f'"{kw}"' if ' ' in kw else kw for kw in keywords])
    query = f'({query_str})'
    
    url = "https://api.gdeltproject.org/api/v2/doc/doc"
    params = {
        "query": query,
        "mode": "artlist",
        "format": "json",
        "maxrecords": 50,
        "timespan": "1w"  # past 7 days
    }
    
    success = False
    articles = []

    logging.info(f"Attempting to query GDELT API with query: {query}")
    try:
        response = requests.get(url, params=params, timeout=12)
        if response.status_code == 200:
            data = response.json()
            if "articles" in data and data["articles"]:
                raw_articles = data["articles"]
                for art in raw_articles:
                    # GDELT date format: 20260710T120000Z
                    seen_date_raw = art.get("seendate", "")
                    iso_date = ""
                    try:
                        if seen_date_raw:
                            dt = datetime.strptime(seen_date_raw, "%Y%m%dT%H%M%SZ")
                            iso_date = dt.strftime("%Y-%m-%d %H:%M:%S")
                    except Exception:
                        iso_date = seen_date_raw
                    
                    articles.append({
                        "title": art.get("title", ""),
                        "url": art.get("url", ""),
                        "date": iso_date or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "domain": art.get("domain", ""),
                        "source": "GDELT",
                        "language": art.get("language", "English")
                    })
                
                logging.info(f"Successfully fetched {len(articles)} articles from GDELT.")
                success = True
            else:
                logging.warning("GDELT API returned 200 but articles list was empty.")
        else:
            logging.warning(f"GDELT API request failed with status code {response.status_code}: {response.text}")
    except Exception as e:
        logging.error(f"Error querying GDELT API: {e}")

    # Fallback to Mock news if API fails or returns no records
    if not success or not articles:
        logging.info("Falling back to mock energy/geopolitical news feed...")
        mock_news = [
            {
                "title": "Tensions Escalate in Strait of Hormuz After Tanker Incident",
                "url": "https://www.energyintel.com/tensions-escalate-in-strait-of-hormuz",
                "date": datetime.now().strftime("%Y-%m-%d 10:00:00"),
                "domain": "energyintel.com",
                "source": "MockNewsFeed",
                "language": "English"
            },
            {
                "title": "Red Sea Shipping Costs Surge 45% as Freight Carriers Avoid Bab-el-Mandeb",
                "url": "https://www.reuters.com/red-sea-shipping-costs-surge-45",
                "date": datetime.now().strftime("%Y-%m-%d 08:30:00"),
                "domain": "reuters.com",
                "source": "MockNewsFeed",
                "language": "English"
            },
            {
                "title": "New US Sanctions Target Iran's Oil Shadow Fleet and Trade Networks",
                "url": "https://www.bloomberg.com/new-us-sanctions-target-iran-oil-fleet",
                "date": datetime.now().strftime("%Y-%m-%d 06:15:00"),
                "domain": "bloomberg.com",
                "source": "MockNewsFeed",
                "language": "English"
            },
            {
                "title": "OPEC+ Considers Further Supply Cuts to Defend $80 Crude Price",
                "url": "https://www.spglobal.com/opec-considers-further-supply-cuts",
                "date": datetime.now().strftime("%Y-%m-%d 04:00:00"),
                "domain": "spglobal.com",
                "source": "MockNewsFeed",
                "language": "English"
            },
            {
                "title": "India Increases Oil Purchase from Russian Far East Despite Price Caps",
                "url": "https://www.economictimes.indiatimes.com/india-increases-russian-oil",
                "date": datetime.now().strftime("%Y-%m-%d 02:45:00"),
                "domain": "economictimes.indiatimes.com",
                "source": "MockNewsFeed",
                "language": "English"
            },
            {
                "title": "Insurance Premiums Double for Crude Cargoes Transit in Bab-el-Mandeb Strait",
                "url": "https://www.lloydslist.com/insurance-premiums-double-for-crude",
                "date": datetime.now().strftime("%Y-%m-%d 01:20:00"),
                "domain": "lloydslist.com",
                "source": "MockNewsFeed",
                "language": "English"
            }
        ]
        articles = mock_news
        logging.info(f"Loaded {len(articles)} mock geopolitical news articles.")
        
    with open(output_path, "w") as f:
        json.dump(articles, f, indent=2)
    logging.info(f"News data written to {output_path}")
    return len(articles)

if __name__ == "__main__":
    fetch_gdelt_news()
