import os
import json
import pytest
from agents.risk_agent import (
    compute_price_signals,
    format_news_articles,
    rule_based_fallback_scorer,
    run_risk_agent
)

@pytest.fixture
def sample_data_setup(tmp_path):
    """Creates temporary JSON files with mock price and news data."""
    prices_file = tmp_path / "brent_prices.json"
    news_file = tmp_path / "geopolitical_news.json"
    
    # 5 days of rising price data (easy to calculate volatility/trend)
    prices_data = [
        {"date": "2026-07-01", "price": 75.0, "source": "Mock"},
        {"date": "2026-07-02", "price": 76.0, "source": "Mock"},
        {"date": "2026-07-03", "price": 75.5, "source": "Mock"},
        {"date": "2026-07-04", "price": 77.0, "source": "Mock"},
        {"date": "2026-07-05", "price": 79.5, "source": "Mock"} # last day, price trend is positive
    ]
    
    news_data = [
        {"title": "Hormuz Strait traffic slows down due to checks", "date": "2026-07-05", "domain": "reuters.com"},
        {"title": "Red Sea shipping rates increase amidst Houthi threats", "date": "2026-07-05", "domain": "bloomberg.com"}
    ]
    
    with open(prices_file, "w") as f:
        json.dump(prices_data, f)
        
    with open(news_file, "w") as f:
        json.dump(news_data, f)
        
    return str(prices_file), str(news_file)

def test_compute_price_signals(sample_data_setup):
    prices_file, _ = sample_data_setup
    summary, metrics = compute_price_signals(prices_file)
    
    assert "Current Brent Crude Spot Price: $79.50" in summary
    assert metrics["current_price"] == 79.5
    assert metrics["pct_change_7d"] > 0
    assert "volatility_14d" in metrics

def test_format_news_articles(sample_data_setup):
    _, news_file = sample_data_setup
    summary = format_news_articles(news_file)
    
    assert "Hormuz Strait traffic" in summary
    assert "Red Sea shipping rates" in summary
    assert "reuters.com" in summary

def test_rule_based_fallback_scorer(sample_data_setup):
    _, news_file = sample_data_setup
    metrics = {
        "current_price": 79.5,
        "pct_change_7d": 6.0,
        "pct_change_14d": 6.0,
        "volatility_14d": 2.1
    }
    scores = rule_based_fallback_scorer(news_file, metrics)
    
    assert len(scores) == 4
    corridors = [item["corridor"] for item in scores]
    assert "Strait of Hormuz" in corridors
    assert "Red Sea/Bab-el-Mandeb" in corridors
    
    # Strait of Hormuz has keyword match + price trend + volatility boost
    hormuz_item = next(item for item in scores if item["corridor"] == "Strait of Hormuz")
    assert hormuz_item["score"] > 20  # Base (15) + Match (15) + Volatility (3) + Trend (8) = 41
    assert any("Hormuz Strait" in signal for signal in hormuz_item["top_signals"])

def test_run_risk_agent_fallback(sample_data_setup, tmp_path):
    prices_file, news_file = sample_data_setup
    out_file = tmp_path / "corridor_risks.json"
    
    # Run the risk agent forcing fallback (api_key=None and environment cleared)
    count = run_risk_agent(
        api_key=None,
        news_path=news_file,
        prices_path=prices_file,
        output_path=str(out_file)
    )
    
    assert count == 4
    assert os.path.exists(out_file)
    with open(out_file, "r") as f:
        data = json.load(f)
        assert len(data) == 4
        assert data[0]["corridor"] == "Strait of Hormuz"
        assert "score" in data[0]
        assert "justification" in data[0]
        assert "top_signals" in data[0]
