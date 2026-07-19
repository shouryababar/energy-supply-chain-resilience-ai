import os
import json
import logging
import yaml

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Named constant as requested
# NOTE: This elasticity coefficient (-0.05) is a simplifying assumption.
# In reality, short-run price elasticity of oil demand is highly inelastic and complex,
# varying dynamically based on global spare production capacity, storage inventory levels,
# and geopolitical premiums. We use a constant value here for demonstration purposes.
ELASTICITY = -0.05

class DisruptionScenarioModeller:
    def __init__(self, assumptions_path="config/assumptions.yaml", prices_path="data/raw/brent_prices.json"):
        self.assumptions_path = assumptions_path
        self.prices_path = prices_path
        self.assumptions = self.load_assumptions()
        self.base_price = self.load_baseline_price()
        
    def load_assumptions(self):
        """Loads assumptions from assumptions.yaml, falls back to defaults if not found."""
        defaults = {
            "global_baseline_supply_mbpd": 100.0,
            "global_elasticity": ELASTICITY,  # Use the named constant by default
            "india_import_baseline_mbpd": 5.0,
            "usd_to_inr_exchange_rate": 83.50,
            "liters_per_barrel": 159.0,
            "refinery_processing_cost_inr": 4.50,
            "dealer_commission_petrol_inr": 3.80,
            "dealer_commission_diesel_inr": 2.60,
            "excise_duty_petrol_inr": 19.90,
            "excise_duty_diesel_inr": 15.80,
            "vat_rate_petrol": 0.20,
            "vat_rate_diesel": 0.16,
            "price_pass_through_factor": 0.90,
            "hormuz_import_share": 0.60,
            "red_sea_import_share": 0.20,
            "cape_reroute_shipping_premium": 8.50,
            "spr_total_capacity_mb": 39.0,
            "spr_max_release_rate_mbpd": 1.20,
            "refinery_flexibility_factor": 0.05
        }
        
        if not os.path.exists(self.assumptions_path):
            logging.warning(f"Assumptions file not found at {self.assumptions_path}. Using hardcoded defaults.")
            return defaults
            
        try:
            with open(self.assumptions_path, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
                if loaded:
                    # Update defaults with loaded parameters
                    defaults.update(loaded)
                    logging.info(f"Successfully loaded assumptions from {self.assumptions_path}")
        except Exception as e:
            logging.error(f"Error loading assumptions YAML: {e}. Using defaults.")
            
        return defaults

    def load_baseline_price(self):
        """Loads the most recent Brent price from ingestion, defaulting to $80/bbl."""
        if not os.path.exists(self.prices_path):
            logging.warning(f"Brent prices file not found at {self.prices_path}. Defaulting base price to $80.00/bbl.")
            return 80.00
            
        try:
            with open(self.prices_path, "r") as f:
                data = json.load(f)
            if data:
                # Get the last record's price
                return float(data[-1]["price"])
        except Exception as e:
            logging.error(f"Error reading baseline price: {e}")
            
        return 80.00

    def compute_retail_price(self, crude_price, fuel_type="petrol"):
        """
        Computes Indian retail fuel price in INR/liter based on crude price.
        Formula:
        Base cost = (Crude Price * Exchange Rate) / 159 + refinery_processing_cost
        Pre-Tax Retail = Base Cost * pass_through + excise_duty + dealer_commission
        Retail Price = Pre-Tax Retail * (1 + VAT Rate)
        """
        ex_rate = self.assumptions["usd_to_inr_exchange_rate"]
        liters = self.assumptions["liters_per_barrel"]
        proc_cost = self.assumptions["refinery_processing_cost_inr"]
        pass_through = self.assumptions["price_pass_through_factor"]
        
        # Determine fuel-specific parameters
        if fuel_type.lower() == "petrol":
            excise = self.assumptions["excise_duty_petrol_inr"]
            commission = self.assumptions["dealer_commission_petrol_inr"]
            vat_rate = self.assumptions["vat_rate_petrol"]
        else:
            excise = self.assumptions["excise_duty_diesel_inr"]
            commission = self.assumptions["dealer_commission_diesel_inr"]
            vat_rate = self.assumptions["vat_rate_diesel"]
            
        # Cost build-up calculation
        raw_cost_per_liter = (crude_price * ex_rate) / liters
        base_cost = raw_cost_per_liter + proc_cost
        
        # Apply pass through logic (government buffers or passes some oil price change)
        pre_tax = (base_cost * pass_through) + excise + commission
        retail = pre_tax * (1 + vat_rate)
        
        return round(retail, 2)

    def run_scenario(self, scenario_name, custom_overrides=None):
        """
        Computes the impact of a scenario on Brent price, retail fuel, and refinery run rate.
        Supports overrides for testing and custom simulations.
        """
        params = self.assumptions.copy()
        if custom_overrides:
            params.update(custom_overrides)
            
        elasticity = params["global_elasticity"]
        global_baseline = params["global_baseline_supply_mbpd"]
        india_baseline = params["india_import_baseline_mbpd"]
        
        # Default scenario configurations
        # volume_reduction_global (mbpd), transit_premium ($/bbl), india_shortfall_raw (mbpd)
        if scenario_name == 'Hormuz Partial Closure':
            # Strait of Hormuz handles ~20 mbpd of global crude. A 30% closure is a 6.0 mbpd drop.
            vol_red_global = 6.0  
            transit_premium = 0.0
            # India imports 60% through Hormuz. A 30% drop is 18% of total imports.
            india_shortfall_raw = india_baseline * params["hormuz_import_share"] * 0.30
        elif scenario_name == 'Red Sea Suspension':
            # Rerouting delays tankers (+14 days). Temporary global supply pinch (~1.5% global drop).
            vol_red_global = 1.5
            # Adds direct shipping freight/insurance premium
            transit_premium = params["cape_reroute_shipping_premium"]
            # India imports 20% through Red Sea, delayed in transit.
            india_shortfall_raw = india_baseline * params["red_sea_import_share"]
        elif scenario_name == 'OPEC+ Emergency Cut':
            # Direct global output reduction of 2 mbpd
            vol_red_global = 2.0
            transit_premium = 0.0
            # India shortfall is proportional to global cut
            india_shortfall_raw = india_baseline * (vol_red_global / global_baseline)
        else:
            # Custom or base scenario
            vol_red_global = 0.0
            transit_premium = 0.0
            india_shortfall_raw = 0.0

        # 1. Brent Price Delta Calculation
        # Percentage reduction in global supply
        pct_supply_reduction = (vol_red_global / global_baseline) * 100
        
        # Price change: % dPrice = % dSupply / Elasticity
        # Example: 6% drop / -0.05 elasticity = 120% increase!
        if pct_supply_reduction > 0 and elasticity != 0:
            pct_price_change = (-pct_supply_reduction) / elasticity
            brent_delta = self.base_price * (pct_price_change / 100.0)
        else:
            brent_delta = 0.0
            
        # Add any cost-push transit premium (freight/insurance hike)
        brent_delta += transit_premium
        scenario_brent_price = self.base_price + brent_delta
        
        # 2. India Retail Fuel Price Impact
        base_petrol = self.compute_retail_price(self.base_price, "petrol")
        scen_petrol = self.compute_retail_price(scenario_brent_price, "petrol")
        petrol_delta = scen_petrol - base_petrol
        
        base_diesel = self.compute_retail_price(self.base_price, "diesel")
        scen_diesel = self.compute_retail_price(scenario_brent_price, "diesel")
        diesel_delta = scen_diesel - base_diesel

        # 3. Refinery Run-Rate Stress Estimate
        # Mitigation 1: Strategic Petroleum Reserve Release
        spr_release = min(india_shortfall_raw, params["spr_max_release_rate_mbpd"])
        
        # Mitigation 2: Refinery Blending/Substitution flexibility
        refinery_flexibility = india_baseline * params["refinery_flexibility_factor"]
        
        # Net Shortfall after mitigations
        net_shortfall = max(0.0, india_shortfall_raw - spr_release)
        unresolved_shortfall = max(0.0, net_shortfall - refinery_flexibility)
        
        # Run rate stress (percentage of normal operations)
        run_rate_pct = (1.0 - (unresolved_shortfall / india_baseline)) * 100.0
        run_rate_pct = round(max(0.0, min(100.0, run_rate_pct)), 1)
        
        return {
            "scenario": scenario_name,
            "inputs": {
                "global_supply_reduction_mbpd": vol_red_global,
                "transit_premium_usd": transit_premium,
                "india_raw_shortfall_mbpd": round(india_shortfall_raw, 2)
            },
            "brent_crude": {
                "base_price": round(self.base_price, 2),
                "scenario_price": round(scenario_brent_price, 2),
                "delta": round(brent_delta, 2)
            },
            "retail_impact": {
                "petrol_base": base_petrol,
                "petrol_scenario": scen_petrol,
                "petrol_delta": round(petrol_delta, 2),
                "diesel_base": base_diesel,
                "diesel_scenario": scen_diesel,
                "diesel_delta": round(diesel_delta, 2)
            },
            "refinery_stress": {
                "spr_release_mbpd": round(spr_release, 2),
                "flexibility_mbpd": round(refinery_flexibility, 2),
                "net_shortfall_mbpd": round(unresolved_shortfall, 2),
                "run_rate_percent": run_rate_pct
            }
        }

    def simulate_all(self):
        """Simulates all 3 presets and returns a combined dictionary."""
        presets = ['Hormuz Partial Closure', 'Red Sea Suspension', 'OPEC+ Emergency Cut']
        results = {}
        for preset in presets:
            results[preset] = self.run_scenario(preset)
        return results

if __name__ == "__main__":
    modeller = DisruptionScenarioModeller()
    all_results = modeller.simulate_all()
    
    # Save to processed directory
    output_dir = "data/processed"
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "scenario_results.json")
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)
        
    logging.info(f"Scenario results saved to {output_path}")
    print(json.dumps(all_results, indent=2))
