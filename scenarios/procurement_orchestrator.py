import os
import yaml
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class AdaptiveProcurementOrchestrator:
    def __init__(self, assumptions_path="config/assumptions.yaml"):
        self.assumptions_path = assumptions_path
        self.alternative_crudes = self.load_alternative_crudes()

    def load_alternative_crudes(self):
        """Loads alternative crudes configuration from assumptions.yaml."""
        # Static defaults in case assumptions.yaml load fails
        defaults = {
            "Saudi Arab Light": {
                "price_differential_usd": -1.50,
                "refinery_compatibility": 0.95,
                "availability_baseline": 0.90,
                "availability_hormuz_closure": 0.10,
                "availability_red_sea_suspension": 0.50,
                "availability_opec_cut": 0.60
            },
            "Russia Urals": {
                "price_differential_usd": -6.00,
                "refinery_compatibility": 0.85,
                "availability_baseline": 0.80,
                "availability_hormuz_closure": 0.80,
                "availability_red_sea_suspension": 0.40,
                "availability_opec_cut": 0.80
            },
            "US WTI": {
                "price_differential_usd": -3.00,
                "refinery_compatibility": 0.70,
                "availability_baseline": 0.85,
                "availability_hormuz_closure": 0.90,
                "availability_red_sea_suspension": 0.85,
                "availability_opec_cut": 0.90
            },
            "West Africa Bonny": {
                "price_differential_usd": 1.00,
                "refinery_compatibility": 0.80,
                "availability_baseline": 0.75,
                "availability_hormuz_closure": 0.75,
                "availability_red_sea_suspension": 0.75,
                "availability_opec_cut": 0.75
            }
        }
        
        if not os.path.exists(self.assumptions_path):
            logging.warning(f"Assumptions file not found at {self.assumptions_path} in Orchestrator. Using default crude data.")
            return defaults
            
        try:
            with open(self.assumptions_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                if data and "alternative_crudes" in data:
                    logging.info(f"Successfully loaded alternative crudes from {self.assumptions_path}")
                    return data["alternative_crudes"]
        except Exception as e:
            logging.error(f"Error reading crudes config from YAML: {e}. Using default data.")
            
        return defaults

    def rank_sources(self, scenario_name, scenario_brent_price, weight_price=0.40, weight_avail=0.30, weight_compat=0.30):
        """
        Ranks crude sources based on:
        - Price Score (lower is better, relatively scaled)
        - Tanker Availability Score (dependent on the scenario)
        - Refinery Compatibility Score (static/mocked per grade)
        """
        crude_data = self.alternative_crudes
        
        # 1. Compute absolute prices per crude
        prices = {}
        for name, config in crude_data.items():
            prices[name] = scenario_brent_price + config["price_differential_usd"]
            
        max_price = max(prices.values())
        min_price = min(prices.values())
        price_range = max_price - min_price + 1e-5
        
        # 2. Score each crude source
        rankings = []
        for name, config in crude_data.items():
            # Price Score: cheaper is better, normalized relatively (cheapest gets 100, dearest gets 0)
            price_val = prices[name]
            price_score = 100.0 * (max_price - price_val) / price_range
            
            # Select availability based on scenario name
            if scenario_name == 'Hormuz Partial Closure':
                avail_percentage = config.get("availability_hormuz_closure", 0.50)
            elif scenario_name == 'Red Sea Suspension':
                avail_percentage = config.get("availability_red_sea_suspension", 0.70)
            elif scenario_name == 'OPEC+ Emergency Cut':
                avail_percentage = config.get("availability_opec_cut", 0.75)
            else:
                avail_percentage = config.get("availability_baseline", 0.80)
                
            avail_score = avail_percentage * 100.0
            compat_score = config.get("refinery_compatibility", 0.80) * 100.0
            
            # Weighted total score
            total_score = (weight_price * price_score) + (weight_avail * avail_score) + (weight_compat * compat_score)
            
            rankings.append({
                "source": name,
                "price_usd": round(price_val, 2),
                "price_score": round(price_score, 1),
                "availability_pct": round(avail_percentage * 100, 0),
                "availability_score": round(avail_score, 1),
                "compatibility_pct": round(config.get("refinery_compatibility", 0.80) * 100, 0),
                "compatibility_score": round(compat_score, 1),
                "total_score": round(total_score, 1)
            })
            
        # Sort by total score descending
        rankings.sort(key=lambda x: x["total_score"], reverse=True)
        return rankings

if __name__ == "__main__":
    orchestrator = AdaptiveProcurementOrchestrator()
    print("Baseline rankings at $80 Brent:")
    res = orchestrator.rank_sources("Baseline", 80.0)
    for i, r in enumerate(res, 1):
        print(f"{i}. {r['source']} - Total Score: {r['total_score']} (Price: ${r['price_usd']}, Avail: {r['availability_pct']}%, Compat: {r['compatibility_pct']}%)")
