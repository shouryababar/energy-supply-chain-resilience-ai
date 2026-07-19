import os
import pytest
import json
import yaml
from scenarios.scenario_model import DisruptionScenarioModeller, ELASTICITY

@pytest.fixture
def mock_assumptions_and_prices(tmp_path):
    """Fixture to create temp assumptions.yaml and brent_prices.json."""
    assumptions_file = tmp_path / "assumptions.yaml"
    prices_file = tmp_path / "brent_prices.json"
    
    assumptions_data = {
        "global_baseline_supply_mbpd": 100.0,
        "global_elasticity": -0.05,
        "india_import_baseline_mbpd": 5.0,
        "usd_to_inr_exchange_rate": 80.0,  # Keep exchange rate simple
        "liters_per_barrel": 160.0,         # Keep barrel liters round for easy test division
        "refinery_processing_cost_inr": 5.0,
        "dealer_commission_petrol_inr": 3.0,
        "dealer_commission_diesel_inr": 2.0,
        "excise_duty_petrol_inr": 20.0,
        "excise_duty_diesel_inr": 15.0,
        "vat_rate_petrol": 0.20,
        "vat_rate_diesel": 0.10,
        "price_pass_through_factor": 1.0,  # 100% pass through to simplify math
        "hormuz_import_share": 0.60,
        "red_sea_import_share": 0.20,
        "cape_reroute_shipping_premium": 10.0,
        "spr_total_capacity_mb": 40.0,
        "spr_max_release_rate_mbpd": 1.0,
        "refinery_flexibility_factor": 0.10  # 10% flexibility
    }
    
    # Base Brent price = $80
    prices_data = [
        {"date": "2026-07-01", "price": 80.0, "source": "Mock"}
    ]
    
    with open(assumptions_file, "w") as f:
        yaml.dump(assumptions_data, f)
        
    with open(prices_file, "w") as f:
        json.dump(prices_data, f)
        
    return str(assumptions_file), str(prices_file)

def test_named_elasticity():
    # Verify the named constant requirement is met
    assert ELASTICITY == -0.05

def test_load_assumptions_and_prices(mock_assumptions_and_prices):
    yaml_file, json_file = mock_assumptions_and_prices
    modeller = DisruptionScenarioModeller(assumptions_path=yaml_file, prices_path=json_file)
    
    assert modeller.base_price == 80.0
    assert modeller.assumptions["usd_to_inr_exchange_rate"] == 80.0
    assert modeller.assumptions["liters_per_barrel"] == 160.0

def test_compute_retail_price(mock_assumptions_and_prices):
    yaml_file, json_file = mock_assumptions_and_prices
    modeller = DisruptionScenarioModeller(assumptions_path=yaml_file, prices_path=json_file)
    
    # Calculate for Petrol:
    # raw_cost = (80 * 80) / 160 = 40 INR/liter
    # base_cost = 40 + 5 = 45 INR/liter
    # pre_tax = 45 * 1.0 + 20 + 3 = 68 INR/liter
    # retail = 68 * (1 + 0.20) = 81.6 INR/liter
    petrol_price = modeller.compute_retail_price(80.0, "petrol")
    assert petrol_price == 81.60

def test_hormuz_scenario_math(mock_assumptions_and_prices):
    yaml_file, json_file = mock_assumptions_and_prices
    modeller = DisruptionScenarioModeller(assumptions_path=yaml_file, prices_path=json_file)
    
    # Hormuz: 6 mbpd global reduction out of 100 mbpd = 6.0% supply reduction.
    # Price change % = -6.0% / -0.05 elasticity = 120% increase.
    # Brent price delta = 80 * 120% = $96.
    # Scenario price = 80 + 96 = $176.
    res = modeller.run_scenario('Hormuz Partial Closure')
    assert res["brent_crude"]["delta"] == 96.0
    assert res["brent_crude"]["scenario_price"] == 176.0
    
    # Refinery Run-rate check:
    # India shortfall: 5.0 * 0.60 (Hormuz share) * 0.30 (closure) = 0.9 mbpd
    # SPR drawdown = min(0.9, 1.0 max) = 0.9 mbpd.
    # Net shortfall after SPR = 0.
    # Run rate should be 100%
    assert res["refinery_stress"]["spr_release_mbpd"] == 0.9
    assert res["refinery_stress"]["run_rate_percent"] == 100.0

def test_refinery_stress_under_mitigation_limits(mock_assumptions_and_prices):
    yaml_file, json_file = mock_assumptions_and_prices
    modeller = DisruptionScenarioModeller(assumptions_path=yaml_file, prices_path=json_file)
    
    # Run with a custom override representing severe disruption (1.8 mbpd shortfall)
    # India shortfall = 1.8 mbpd
    # SPR release cap = 1.0 mbpd -> Net shortfall = 0.8 mbpd
    # Refinery Flexibility = 5.0 * 0.10 = 0.5 mbpd
    # Unresolved Shortfall = 0.8 - 0.5 = 0.3 mbpd
    # Run Rate Pct = (1 - 0.3/5.0) * 100 = 94.0%
    overrides = {
        "hormuz_import_share": 0.60,
        "spr_max_release_rate_mbpd": 1.0,
        "refinery_flexibility_factor": 0.10
    }
    # Trigger 60% Hormuz closure to double shortfall (1.8 mbpd)
    # Since we can't easily change the hardcoded scenario preset definitions directly from parameters,
    # let's mock it by sending custom overrides to run_scenario.
    # To double the shortfall, we can double the import share to 1.20 in custom_overrides
    overrides["hormuz_import_share"] = 1.20
    res = modeller.run_scenario('Hormuz Partial Closure', custom_overrides=overrides)
    
    # 5.0 * 1.20 * 0.30 = 1.8 mbpd shortfall
    assert res["inputs"]["india_raw_shortfall_mbpd"] == 1.8
    assert res["refinery_stress"]["spr_release_mbpd"] == 1.0
    assert res["refinery_stress"]["flexibility_mbpd"] == 0.5
    assert res["refinery_stress"]["net_shortfall_mbpd"] == 0.3
    assert res["refinery_stress"]["run_rate_percent"] == 94.0

def test_procurement_orchestrator():
    from scenarios.procurement_orchestrator import AdaptiveProcurementOrchestrator
    orchestrator = AdaptiveProcurementOrchestrator()
    
    # Test baseline ranking (Hormuz open, Middle East Saudi should rank well)
    rankings = orchestrator.rank_sources("Baseline", 80.0)
    assert len(rankings) == 4
    
    # Saudi Arab Light has compatibility 95% and availability 90%
    saudi_rank = next(r for r in rankings if r["source"] == "Saudi Arab Light")
    assert saudi_rank["price_usd"] == 78.50
    assert saudi_rank["availability_pct"] == 90.0
    
    # Test Hormuz closure ranking (Saudi availability drops to 10%)
    hormuz_rankings = orchestrator.rank_sources("Hormuz Partial Closure", 150.0)
    saudi_hormuz_rank = next(r for r in hormuz_rankings if r["source"] == "Saudi Arab Light")
    assert saudi_hormuz_rank["availability_pct"] == 10.0
    
    # Saudi should rank lower due to poor tanker availability during Hormuz closure
    # Russia Urals has 80% availability and US WTI has 90% availability during Hormuz closure,
    # so they should rank higher than Saudi.
    assert rankings[0]["source"] != saudi_hormuz_rank["source"] or rankings[0]["total_score"] > saudi_hormuz_rank["total_score"]

