import os
import json
import logging
import numpy as np
import pandas as pd
import google.generativeai as genai

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def load_prompt_template(prompt_path="prompts/risk_scoring_prompt.txt"):
    """Loads the risk scoring prompt template from the filesystem."""
    if not os.path.exists(prompt_path):
        # Default prompt if file not found (fallback)
        logging.warning(f"Prompt template not found at {prompt_path}. Using inline default.")
        return """
Analyze the news and prices to assess short-term risk for maritime corridors.
Price signals: {price_signals}
News articles: {news_articles}
Output JSON format array of: {{corridor, score, justification, top_signals}}
        """
    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read()

def compute_price_signals(prices_path="data/raw/brent_prices.json"):
    """
    Computes statistical indicators from raw Brent price history.
    Returns a text summary and raw dictionary of indicators.
    """
    if not os.path.exists(prices_path):
        logging.warning(f"Brent prices file not found at {prices_path}. Using default price signals.")
        return "No recent price data available. Defaulting Brent Crude price to $78.00/bbl with low volatility.", {}
        
    try:
        with open(prices_path, "r") as f:
            data = json.load(f)
            
        if not data:
            return "Empty price dataset. Defaulting Brent Crude price to $78.00/bbl with low volatility.", {}

        df = pd.DataFrame(data)
        df['date'] = pd.to_datetime(df['date'])
        df = df.sort_values('date').reset_index(drop=True)
        
        # Calculate key metrics
        current_price = df.iloc[-1]['price']
        
        # 7-day change
        p_7d_ago = df.iloc[-8]['price'] if len(df) >= 8 else df.iloc[0]['price']
        pct_change_7d = ((current_price - p_7d_ago) / p_7d_ago) * 100
        
        # 14-day change
        p_14d_ago = df.iloc[-15]['price'] if len(df) >= 15 else df.iloc[0]['price']
        pct_change_14d = ((current_price - p_14d_ago) / p_14d_ago) * 100
        
        # 14-day daily volatility
        df['pct_change'] = df['price'].pct_change()
        vol_14d = df['pct_change'].tail(14).std() * 100 if len(df) >= 14 else df['pct_change'].std() * 100
        if pd.isna(vol_14d):
            vol_14d = 1.0  # fallback
            
        # Summary text
        summary = (
            f"Current Brent Crude Spot Price: ${current_price:.2f}/bbl. "
            f"7-day price change: {pct_change_7d:+.2f}%. "
            f"14-day price change: {pct_change_14d:+.2f}%. "
            f"14-day daily price volatility: {vol_14d:.2f}%."
        )
        
        metrics = {
            "current_price": float(current_price),
            "pct_change_7d": float(pct_change_7d),
            "pct_change_14d": float(pct_change_14d),
            "volatility_14d": float(vol_14d)
        }
        return summary, metrics
        
    except Exception as e:
        logging.error(f"Error computing price signals: {e}")
        return "Error analyzing price feed. Defaulting Brent Crude price to $78.00/bbl.", {}

def format_news_articles(news_path="data/raw/geopolitical_news.json"):
    """Formats news items into a text list for the LLM."""
    if not os.path.exists(news_path):
        return "No recent news articles ingested."
        
    try:
        with open(news_path, "r", encoding="utf-8") as f:
            articles = json.load(f)
            
        if not articles:
            return "No news items available."
            
        formatted_list = []
        for i, art in enumerate(articles, 1):
            formatted_list.append(
                f"{i}. Date: {art.get('date', 'Unknown')}\n"
                f"   Title: {art.get('title', '')}\n"
                f"   Source: {art.get('domain', 'Unknown')}\n"
            )
        return "\n".join(formatted_list)
    except Exception as e:
        logging.error(f"Error formatting news articles: {e}")
        return "Error reading news feed."

def rule_based_fallback_scorer(news_path, price_metrics):
    """
    Rule-based risk scoring fallback when Gemini API is unavailable/not configured.
    Scores based on news keywords and price movements.
    """
    logging.info("Executing rule-based risk scoring fallback...")
    
    # Load news
    articles = []
    if os.path.exists(news_path):
        try:
            with open(news_path, "r", encoding="utf-8") as f:
                articles = json.load(f)
        except Exception as e:
            logging.error(f"Failed to read news in fallback: {e}")

    # Default baseline scores (normal conditions)
    scores = {
        "Strait of Hormuz": {"base": 15, "keywords": ["hormuz", "persian gulf", "iran", "nitc", "tanker"], "matches": [], "max_score": 90},
        "Red Sea/Bab-el-Mandeb": {"base": 20, "keywords": ["red sea", "bab-el-mandeb", "houthi", "yemen", "freight", "suezmax"], "matches": [], "max_score": 95},
        "Suez Canal": {"base": 10, "keywords": ["suez canal", "egypt", "evergreen", "blockage", "canal"], "matches": [], "max_score": 85},
        "OPEC+ Supply": {"base": 15, "keywords": ["opec", "opec+", "saudi", "cut", "quota", "output"], "matches": [], "max_score": 80}
    }
    
    # Volatility impact multiplier
    vol_factor = price_metrics.get("volatility_14d", 1.0)
    price_trend_7d = price_metrics.get("pct_change_7d", 0.0)
    
    # 1. Match news keywords
    for art in articles:
        title = art.get("title", "").lower()
        for corridor, config in scores.items():
            for kw in config["keywords"]:
                if kw in title:
                    config["matches"].append(art.get("title"))
                    break # count once per article

    # 2. Compute final scores
    result = []
    for corridor, config in scores.items():
        match_count = len(config["matches"])
        
        # Calculate score: base + 15 points per matching news article
        score = config["base"] + (match_count * 15)
        
        # Add price volatility premium: if volatility > 1.5%, add up to 10 points
        if vol_factor > 1.5:
            score += min(10, int((vol_factor - 1.5) * 5))
            
        # Add price trend premium: if Brent went up 3%+, add 8 points
        if price_trend_7d > 3.0:
            score += 8
            
        # Cap at maximum allowable risk score
        final_score = min(config["max_score"], max(5, score))
        
        # Determine signals
        signals = config["matches"][:3]
        if price_trend_7d > 3.0:
            signals.append(f"Brent Crude price surged {price_trend_7d:+.1f}% in the last week.")
        elif vol_factor > 1.5:
            signals.append(f"Brent price volatility elevated ({vol_factor:.2f}% daily SD).")
            
        if not signals:
            signals = ["No immediate critical disruption alerts found. Baseline conditions apply."]

        # Generate standard justification
        if final_score <= 20:
            justification = f"Baseline risk level. Corridor operations are normal with no active threats in recent news. Oil market volatility is stable."
        elif final_score <= 50:
            justification = f"Elevated risk due to {match_count} relevant news mentions and market fluctuations. Precautionary monitoring recommended."
        else:
            justification = f"High risk corridor. Active threats identified in recent headlines. Brent price indicators support elevated threat level."

        result.append({
            "corridor": corridor,
            "score": final_score,
            "justification": justification,
            "top_signals": signals
        })
        
    return result

def run_risk_agent(api_key=None, model_name="gemini-1.5-flash", prompt_path="prompts/risk_scoring_prompt.txt",
                   news_path="data/raw/geopolitical_news.json", prices_path="data/raw/brent_prices.json",
                   output_path="data/processed/corridor_risks.json"):
    """
    Aggregates news + prices, loads prompt template, calls Gemini LLM,
    and saves risk score JSON to data/processed/corridor_risks.json.
    Falls back to a rule-based algorithm if API key is missing or call fails.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # 1. Prepare inputs
    price_summary, price_metrics = compute_price_signals(prices_path)
    news_summary = format_news_articles(news_path)
    
    # 2. Check API Key
    api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    success = False
    scores_data = []

    if api_key:
        logging.info("Attempting to run risk assessment using Gemini LLM...")
        try:
            # Configure LLM
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel(model_name)
            
            # Formulate prompt
            template = load_prompt_template(prompt_path)
            prompt = template.format(price_signals=price_summary, news_articles=news_summary)
            
            # Call API with JSON config
            response = model.generate_content(
                prompt,
                generation_config=genai.GenerationConfig(
                    response_mime_type="application/json"
                ),
                timeout=20
            )
            
            # Parse output
            text_response = response.text.strip()
            # Clean up potential markdown formatting block if model ignored prompt instruction
            if text_response.startswith("```"):
                lines = text_response.split("\n")
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines[-1].startswith("```"):
                    lines = lines[:-1]
                text_response = "\n".join(lines).strip()
                
            scores_data = json.loads(text_response)
            logging.info("Successfully fetched risk assessment from Gemini LLM.")
            success = True
            
        except Exception as e:
            logging.error(f"Gemini LLM call failed or returned invalid JSON: {e}")
            
    # 3. Fallback if needed
    if not success:
        scores_data = rule_based_fallback_scorer(news_path, price_metrics)

    # 4. Save processed scores
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(scores_data, f, indent=2)
        logging.info(f"Corridor risk scores written to {output_path}")
        return len(scores_data)
    except Exception as e:
        logging.error(f"Failed to write corridor risks file: {e}")
        return 0

if __name__ == "__main__":
    run_risk_agent()
