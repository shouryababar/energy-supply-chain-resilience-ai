import os
import json
import pytest
from ingestion.eia_prices import fetch_brent_prices
from ingestion.gdelt_news import fetch_gdelt_news
from ingestion.ofac_sanctions import fetch_ofac_sanctions

@pytest.fixture
def temp_data_dir(tmp_path):
    """Fixture to provide temporary paths for output files."""
    return tmp_path

def test_fetch_brent_prices(temp_data_dir):
    out_file = os.path.join(temp_data_dir, "brent_prices.json")
    # Run with default settings (should trigger Yahoo Finance or Synthetic)
    count = fetch_brent_prices(output_path=out_file)
    assert count > 0
    assert os.path.exists(out_file)
    with open(out_file, "r") as f:
        data = json.load(f)
        assert len(data) == count
        assert "date" in data[0]
        assert "price" in data[0]
        assert "source" in data[0]

def test_fetch_gdelt_news(temp_data_dir):
    out_file = os.path.join(temp_data_dir, "geopolitical_news.json")
    count = fetch_gdelt_news(output_path=out_file)
    assert count > 0
    assert os.path.exists(out_file)
    with open(out_file, "r") as f:
        data = json.load(f)
        assert len(data) == count
        assert "title" in data[0]
        assert "url" in data[0]
        assert "date" in data[0]

def test_fetch_ofac_sanctions(temp_data_dir):
    out_file = os.path.join(temp_data_dir, "ofac_sdn.json")
    # For testing, we can force mock by checking fallback or just running it.
    # Since downloading the real CSV takes 15s+, we will just let it use cached/mock if already exists 
    # or run normal. To speed up tests, we will pass force_download=False.
    count = fetch_ofac_sanctions(output_path=out_file, force_download=False)
    assert count > 0
    assert os.path.exists(out_file)
    with open(out_file, "r") as f:
        data = json.load(f)
        assert len(data) == count
        assert "entity_id" in data[0]
        assert "name" in data[0]
        assert "type" in data[0]
