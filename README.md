# Energy Supply Chain Resilience AI (Indian Crude Oil Imports)

This is a hackathon prototype designed to assess geopolitical risks and simulate supply chain disruption scenarios for Indian crude oil imports. 

India imports ~85% of its crude oil, making its economy highly sensitive to maritime transit corridor disruptions (e.g., Strait of Hormuz, Bab-el-Mandeb/Red Sea, Malacca Strait). This application combines real-time data ingestion, LLM-based geopolitical risk scoring, and economic simulation to provide actionable insights for decision-makers.

---

## System Architecture

```mermaid
graph TD
    A[Data Ingestion] -->|Raw Data| B[(data/raw/)]
    
    subgraph Core Modules
        B --> C[Geopolitical Risk Intelligence Agent]
        B --> D[Disruption Scenario Modeller]
    end
    
    C -->|Risk Scores & News Analysis| E[Streamlit Dashboard]
    D -->|Impact Projections: Run Rates, Prices, GDP| E
    
    E -->|Interactive Assumptions| D
```

### Core Modules

1. **Geopolitical Risk Intelligence Agent (`agents/`)**:
   - Scores transit corridor risks (Strait of Hormuz, Bab-el-Mandeb, etc.) by combining GDELT news events and global oil price signals.
   - Summarizes active threats using LLMs.

2. **Disruption Scenario Modeller (`scenarios/`)**:
   - Simulates physical transit closures (e.g., Hormuz closure, Red Sea suspension).
   - Computes downstream economic impact on:
     - **Refinery Run Rates** (India's refining output)
     - **Domestic Fuel Prices** (Petrol/Diesel retail hikes)
     - **Macroeconomic Growth (GDP)**
   - Utilizes explicit, editable parameters (e.g., Strategic Petroleum Reserve release rates, price elasticity coefficients) controllable via the UI.

3. **Data Ingestion Pipeline (`ingestion/`)**:
   - Pulls crude oil price history (Brent/WTI).
   - Collects recent geopolitical news matching corridor keywords from GDELT.
   - Downloads OFAC SDN sanctions list.

4. **Interactive Dashboard (`dashboard/`)**:
   - Streamlit interface displaying corridor risk maps, current price feeds, historical trends, scenario configurations, and impact charts.

---

## Directory Structure

```text
energy_supply_chain_resilience/
├── agents/                  # Geopolitical Risk Intelligence Agent
├── scenarios/               # Disruption Scenario Modeller
├── ingestion/               # Data Ingestion Pipeline (EIA, GDELT, OFAC)
├── dashboard/               # Streamlit Dashboard UI
├── data/                    # Data Storage (Raw and Processed)
│   └── raw/                 # Raw ingested JSONs
├── tests/                   # Test Suite
├── run_ingestion.py         # Script to trigger ingestion
├── requirements.txt         # Project dependencies
└── README.md                # This file
```

---

## Setup & Installation

1. **Clone/Set up project directory**:
   ```bash
   cd C:\Users\ADMIN\.gemini\antigravity\scratch\energy_supply_chain_resilience
   ```

2. **Create virtual environment & install dependencies**:
   ```bash
   python -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Run Ingestion Pipeline**:
   ```bash
   python run_ingestion.py
   ```

4. **Launch Dashboard**:
   ```bash
   streamlit run dashboard/app.py
   ```
