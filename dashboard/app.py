import os
import json
import yaml
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scenarios.scenario_model import DisruptionScenarioModeller
from scenarios.procurement_orchestrator import AdaptiveProcurementOrchestrator

# Configure page settings
st.set_page_config(
    page_title="Energy Supply Chain Resilience AI",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom high-contrast CSS for projector viewing
st.markdown("""
<style>
    .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 1.5rem;
    }
    .metric-card {
        background-color: #f8f9fa;
        border: 2px solid #e9ecef;
        border-radius: 8px;
        padding: 15px;
        text-align: center;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    .metric-value {
        font-size: 2.2rem;
        font-weight: 800;
        margin: 5px 0;
    }
    .metric-label {
        font-size: 0.95rem;
        color: #495057;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .news-card {
        border-left: 5px solid #007bff;
        background-color: #f8f9fa;
        padding: 12px;
        margin-bottom: 10px;
        border-radius: 0 6px 6px 0;
    }
    .news-title {
        font-weight: bold;
        font-size: 1rem;
        color: #1a1a1a;
        margin-bottom: 4px;
    }
    .news-meta {
        font-size: 0.85rem;
        color: #6c757d;
    }
</style>
""", unsafe_allow_html=True)

# Define paths
ASSUMPTIONS_PATH = "config/assumptions.yaml"
PRICES_PATH = "data/raw/brent_prices.json"
RISK_PATH = "data/processed/corridor_risks.json"
NEWS_PATH = "data/raw/geopolitical_news.json"
OFAC_PATH = "data/raw/ofac_sdn.json"

# Helper to load YAML assumptions
def load_yaml_assumptions():
    defaults = {
        "global_baseline_supply_mbpd": 100.0,
        "global_elasticity": -0.05,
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
    if os.path.exists(ASSUMPTIONS_PATH):
        try:
            with open(ASSUMPTIONS_PATH, 'r') as f:
                loaded = yaml.safe_load(f)
                if loaded:
                    defaults.update(loaded)
        except Exception as e:
            st.error(f"Error loading assumptions.yaml: {e}")
    return defaults

# Load active assumptions into session state
if "assumptions" not in st.session_state:
    st.session_state.assumptions = load_yaml_assumptions()

# Load processed corridor risks
def load_corridor_risks():
    if os.path.exists(RISK_PATH):
        try:
            with open(RISK_PATH, 'r') as f:
                return json.load(f)
        except Exception:
            pass
    # Fallback default risks if file doesn't exist yet
    return [
        {"corridor": "Strait of Hormuz", "score": 15, "justification": "Baseline conditions.", "top_signals": []},
        {"corridor": "Red Sea/Bab-el-Mandeb", "score": 20, "justification": "Baseline conditions.", "top_signals": []},
        {"corridor": "Suez Canal", "score": 10, "justification": "Baseline conditions.", "top_signals": []},
        {"corridor": "OPEC+ Supply", "score": 15, "justification": "Baseline conditions.", "top_signals": []}
    ]

# Title header block
st.title("⚡ Energy Supply Chain Resilience AI")
st.markdown("##### *Indian Crude Oil Imports: Geopolitical Risk Intelligence & Scenario Simulation Modeller*")
st.write("---")

# ==========================================
# SIDEBAR - TUNABLE ECONOMIC ASSUMPTIONS
# ==========================================
st.sidebar.header("⚙️ Tunable Model Assumptions")
st.sidebar.write("Parameters defendable in demo judging. Edit values below to recalculate simulations.")

# Global settings
st.sidebar.subheader("Global Market")
g_elasticity = st.sidebar.slider("Price Elasticity Coefficient", -0.20, -0.01, float(st.session_state.assumptions["global_elasticity"]), 0.01, 
                               help="Standard microeconomics formula: % change in price = % change in supply / elasticity. Cited as a simplifying assumption.")
g_supply = st.sidebar.number_input("Global Supply Baseline (mbpd)", 80.0, 120.0, float(st.session_state.assumptions["global_baseline_supply_mbpd"]), 1.0)

# Indian baseline setting
st.sidebar.subheader("India Settings")
ind_imports = st.sidebar.number_input("India Import Baseline (mbpd)", 1.0, 10.0, float(st.session_state.assumptions["india_import_baseline_mbpd"]), 0.5)
ex_rate = st.sidebar.number_input("Exchange Rate (USD to INR)", 60.0, 100.0, float(st.session_state.assumptions["usd_to_inr_exchange_rate"]), 0.5)

# Strategic Reserves
st.sidebar.subheader("Strategic Reserves (SPR)")
spr_release = st.sidebar.slider("Max SPR Drawdown (mbpd)", 0.1, 3.0, float(st.session_state.assumptions["spr_max_release_rate_mbpd"]), 0.1)
refinery_flex = st.sidebar.slider("Refinery Flex Factor (%)", 1, 20, int(st.session_state.assumptions["refinery_flexibility_factor"] * 100), 1) / 100.0

# Procurement Optimizer Weights
st.sidebar.subheader("Procurement Optimization Weights")
w_price = st.sidebar.slider("Price Weight", 0.0, 1.0, 0.40, 0.05)
w_avail = st.sidebar.slider("Availability Weight", 0.0, 1.0, 0.30, 0.05)
w_compat = st.sidebar.slider("Compatibility Weight", 0.0, 1.0, 0.30, 0.05)

total_w = w_price + w_avail + w_compat
if total_w > 0:
    w_price /= total_w
    w_avail /= total_w
    w_compat /= total_w
else:
    w_price, w_avail, w_compat = 0.40, 0.30, 0.30


# Update session state with sidebar changes
st.session_state.assumptions.update({
    "global_elasticity": g_elasticity,
    "global_baseline_supply_mbpd": g_supply,
    "india_import_baseline_mbpd": ind_imports,
    "usd_to_inr_exchange_rate": ex_rate,
    "spr_max_release_rate_mbpd": spr_release,
    "refinery_flexibility_factor": refinery_flex
})


# ==========================================
# ROW 1: LIVE RISK GAUGES (CORRIDORS)
# ==========================================
st.subheader("🌐 Transit Corridor Geopolitical Risk Indicators")
risks = load_corridor_risks()

cols = st.columns(4)
for i, item in enumerate(risks):
    with cols[i]:
        score = item["score"]
        # Set border color based on score severity
        if score <= 25:
            color = "#28a745" # Green
            level = "Low Risk"
        elif score <= 50:
            color = "#ffc107" # Yellow
            level = "Elevated"
        elif score <= 75:
            color = "#fd7e14" # Orange
            level = "High Risk"
        else:
            color = "#dc3545" # Red
            level = "Critical"
            
        # Draw metric card using HTML
        st.markdown(f"""
        <div class="metric-card" style="border-top: 6px solid {color};">
            <div class="metric-label">{item['corridor']}</div>
            <div class="metric-value" style="color: {color};">{score}</div>
            <div style="font-weight: bold; font-size: 0.85rem; color: #495057;">{level}</div>
        </div>
        """, unsafe_allow_html=True)
        
        # Expandable justification box
        with st.expander("Details & Signals", expanded=False):
            st.caption(item["justification"])
            if item.get("top_signals"):
                st.write("**Top Signals:**")
                for sig in item["top_signals"]:
                    st.write(f"- {sig}")

st.write("---")

# ==========================================
# ROW 2: DISRUPTION SCENARIO MODELLER
# ==========================================
st.subheader("📊 Disruption Scenario Modeller")

# Initialize scenario engine
modeller = DisruptionScenarioModeller(prices_path=PRICES_PATH)
# Dynamically pass current session state overrides
base_price = modeller.base_price

# Layout: Dropdown selection + summary metrics side-by-side
col_select, col_meta = st.columns([1, 2])
with col_select:
    scenario = st.selectbox(
        "Select Disruption Scenario Preset",
        ['Hormuz Partial Closure', 'Red Sea Suspension', 'OPEC+ Emergency Cut', 'Custom (Tunable in Sidebar)']
    )
    
    # Custom values setup if selected
    if scenario == 'Custom (Tunable in Sidebar)':
        # Create input sliders for custom simulation values
        custom_supply_drop = st.slider("Global Supply Reduction (mbpd)", 0.0, 15.0, 3.0, 0.5)
        custom_premium = st.slider("Additional Freight Premium ($/bbl)", 0.0, 25.0, 5.0, 1.0)
        custom_shortfall_share = st.slider("India Direct Import Pinch (mbpd)", 0.0, 4.0, 1.0, 0.1)
        
        custom_overrides = {
            "global_supply_reduction_mbpd": custom_supply_drop,
            "transit_premium_usd": custom_premium,
            "india_raw_shortfall_mbpd": custom_shortfall_share
        }
        # Run modeller dynamically
        res = modeller.run_scenario('Custom', custom_overrides={**st.session_state.assumptions, **custom_overrides})
    else:
        # Run standard presets using overrides in session state
        res = modeller.run_scenario(scenario, custom_overrides=st.session_state.assumptions)

with col_meta:
    # Display disruption metrics
    inputs = res["inputs"]
    m_cols = st.columns(3)
    m_cols[0].metric(
        "Global Supply Impact",
        f"- {inputs.get('global_supply_reduction_mbpd', 0.0)} mbpd",
        help="Volume of crude removed from global circulation."
    )
    m_cols[1].metric(
        "Shipping Cost Premium",
        f"+ ${inputs.get('transit_premium_usd', 0.0):.2f}/bbl",
        help="Freight and war insurance surcharge added to transit."
    )
    m_cols[2].metric(
        "India Gross Supply Shortfall",
        f"{res['inputs']['india_raw_shortfall_mbpd']} mbpd",
        help="Direct import deficit before Strategic Petroleum Reserve releases."
    )

# Display scenario charts: Brent price and refinery stress side by side
col_chart1, col_chart2 = st.columns(2)

with col_chart1:
    # Brent Price & Retail Fuel Price chart
    prices_df = pd.DataFrame({
        "Metric": ["Brent Crude ($/bbl)", "Retail Petrol (₹/L)", "Retail Diesel (₹/L)"],
        "Baseline": [
            res["brent_crude"]["base_price"],
            res["retail_impact"]["petrol_base"],
            res["retail_impact"]["diesel_base"]
        ],
        "Scenario": [
            res["brent_crude"]["scenario_price"],
            res["retail_impact"]["petrol_scenario"],
            res["retail_impact"]["diesel_scenario"]
        ]
    })
    
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=prices_df["Metric"],
        y=prices_df["Baseline"],
        name='Baseline',
        marker_color='#6c757d'
    ))
    fig.add_trace(go.Bar(
        x=prices_df["Metric"],
        y=prices_df["Scenario"],
        name='Scenario Projection',
        marker_color='#dc3545'
    ))
    fig.update_layout(
        title="Price Projections (Before vs. After Disruption)",
        barmode='group',
        xaxis_title="",
        yaxis_title="Value (USD or INR)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=40, b=20, l=40, r=20),
        height=320
    )
    st.plotly_chart(fig, use_container_width=True)

with col_chart2:
    # Refinery Run-rate and SPR drawdown gauge
    stress = res["refinery_stress"]
    run_rate = stress["run_rate_percent"]
    
    # Simple gauge for Refinery capacity
    fig_gauge = go.Figure(go.Indicator(
        mode = "gauge+number",
        value = run_rate,
        domain = {'x': [0, 1], 'y': [0, 1]},
        title = {'text': "Refinery Run Rate Capacity (%)", 'font': {'size': 18}},
        gauge = {
            'axis': {'range': [0, 100], 'tickwidth': 1, 'tickcolor': "black"},
            'bar': {'color': "#dc3545" if run_rate < 95 else "#28a745"},
            'bgcolor': "white",
            'borderwidth': 2,
            'bordercolor': "gray",
            'steps': [
                {'range': [0, 90], 'color': '#f8d7da'},
                {'range': [90, 95], 'color': '#fff3cd'},
                {'range': [95, 100], 'color': '#d4edda'}
            ],
            'threshold': {
                'line': {'color': "red", 'width': 4},
                'thickness': 0.75,
                'value': 95
            }
        }
    ))
    
    fig_gauge.update_layout(
        height=260,
        margin=dict(t=40, b=10, l=40, r=40)
    )
    st.plotly_chart(fig_gauge, use_container_width=True)
    
    # Detailed refinery mitigation breakdown
    st.markdown(f"""
    **Operational Mitigation Breakdown:**
    * **Strategic Petroleum Reserve Drawdown:** `{stress['spr_release_mbpd']}` mbpd (out of max `{spr_release}` mbpd release capacity)
    * **Native Refinery Substitution Flexibility:** `{stress['flexibility_mbpd']}` mbpd
    * **Net Unresolved Shortfall:** `{stress['net_shortfall_mbpd']}` mbpd
    """)

st.write("---")

# ==========================================
# ROW 3: ADAPTIVE PROCUREMENT ORCHESTRATOR
# ==========================================
st.subheader("🎯 Adaptive Procurement Orchestrator (Decision Support)")
st.markdown("Ranks alternative crude sources based on dynamic tanker availability, price projections, and refinery grade compatibility under the active scenario.")

orchestrator = AdaptiveProcurementOrchestrator()
rankings = orchestrator.rank_sources(scenario, res["brent_crude"]["scenario_price"], w_price, w_avail, w_compat)

col_rank_chart, col_rank_table = st.columns([1, 1])

with col_rank_chart:
    # Build beautiful horizontal bar chart for rankings total score
    df_rankings = pd.DataFrame(rankings)
    df_rankings_sorted = df_rankings.sort_values("total_score", ascending=True)
    
    fig_rank = px.bar(
        df_rankings_sorted,
        y="source",
        x="total_score",
        text="total_score",
        orientation="h",
        labels={"source": "Crude Source", "total_score": "Total Weighted Score"},
        color="total_score",
        color_continuous_scale="RdYlGn"
    )
    fig_rank.update_traces(texttemplate='%{text}', textposition='outside')
    fig_rank.update_layout(
        title="Procurement Source Suitability Score",
        margin=dict(t=40, b=10, l=40, r=40),
        height=280,
        coloraxis_showscale=False
    )
    st.plotly_chart(fig_rank, use_container_width=True)

with col_rank_table:
    # Display the results table
    # Format and present as a beautiful table
    display_df = df_rankings.copy()
    display_df = display_df.rename(columns={
        "source": "Crude Source Grade",
        "price_usd": "Proj. Price ($/bbl)",
        "availability_pct": "Tanker Avail. (%)",
        "compatibility_pct": "Grade Compat. (%)",
        "total_score": "Suitability Score"
    })
    
    st.markdown("##### Source Suitability Metrics")
    st.dataframe(
        display_df[["Crude Source Grade", "Proj. Price ($/bbl)", "Tanker Avail. (%)", "Grade Compat. (%)", "Suitability Score"]],
        column_config={
            "Crude Source Grade": st.column_config.TextColumn("Crude Grade", width="medium"),
            "Proj. Price ($/bbl)": st.column_config.NumberColumn("Proj. Price ($/bbl)", format="$%.2f"),
            "Tanker Avail. (%)": st.column_config.NumberColumn("Tanker Avail. (%)", format="%d%%"),
            "Grade Compat. (%)": st.column_config.NumberColumn("Grade Compat. (%)", format="%d%%"),
            "Suitability Score": st.column_config.NumberColumn("Suitability Score", format="%.1f")
        },
        hide_index=True,
        use_container_width=True,
        height=200
    )

st.write("---")


# ==========================================
# ROW 3: LIVE NEWS FEED & SANCTIONS DATABASE
# ==========================================
st.subheader("📰 Live Intelligence Feed & Sanction Registry")

col_news, col_sanctions = st.columns([1, 1])

with col_news:
    st.markdown("#### Geopolitical Risk News Signals")
    if os.path.exists(NEWS_PATH):
        try:
            with open(NEWS_PATH, 'r', encoding="utf-8") as f:
                articles = json.load(f)
            
            # Show news cards
            for art in articles[:5]:  # show top 5
                st.markdown(f"""
                <div class="news-card">
                    <div class="news-title">{art['title']}</div>
                    <div class="news-meta">Domain: {art['domain']} | Published: {art['date']}</div>
                </div>
                """, unsafe_allow_html=True)
        except Exception as e:
            st.error(f"Error rendering news articles: {e}")
    else:
        st.info("No news data found. Run ingestion script to retrieve GDELT alerts.")

with col_sanctions:
    st.markdown("#### OFAC Sanctions Database Explorer")
    if os.path.exists(OFAC_PATH):
        try:
            with open(OFAC_PATH, 'r', encoding="utf-8") as f:
                sdn_list = json.load(f)
            
            # Create a searchable UI
            search_query = st.text_input("🔍 Search sanctioned vessels, shippers, or programs (e.g. NITC, Iran)", "")
            
            # Convert to DF for clean table display
            df_sdn = pd.DataFrame(sdn_list)
            if not df_sdn.empty:
                # Add columns for display
                df_sdn['programs_str'] = df_sdn['programs'].apply(lambda x: ", ".join(x) if isinstance(x, list) else x)
                
                # Filter based on search query
                if search_query:
                    mask = (
                        df_sdn['name'].str.contains(search_query, case=False, na=False) |
                        df_sdn['remarks'].str.contains(search_query, case=False, na=False) |
                        df_sdn['programs_str'].str.contains(search_query, case=False, na=False)
                    )
                    filtered = df_sdn[mask]
                else:
                    filtered = df_sdn.head(100) # show top 100 by default
                
                st.markdown(f"Displaying {len(filtered)} matching entities (out of {len(df_sdn)}):")
                st.dataframe(
                    filtered[['name', 'type', 'programs_str', 'remarks']],
                    column_config={
                        "name": "SDN Entity Name",
                        "type": "Entity Type",
                        "programs_str": "Sanction Program(s)",
                        "remarks": "Official Remarks"
                    },
                    hide_index=True,
                    use_container_width=True,
                    height=240
                )
        except Exception as e:
            st.error(f"Error rendering sanctions list: {e}")
    else:
        st.info("No sanctions data found. Run ingestion script to download OFAC SDN dataset.")
