import os
import json
import logging
import pandas as pd
import requests

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def fetch_ofac_sanctions(output_path="data/raw/ofac_sdn.json", force_download=False):
    """
    Downloads the OFAC SDN list (CSV format) from the official US Treasury website,
    filters the records to energy/shipping related entities (Iran, Russia, Venezuela sanctions or vessels),
    and saves them as a structured JSON.
    Falls back to a mock list of relevant sanctioned maritime entities if the download fails.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # Check if file exists and we don't need a fresh download
    if os.path.exists(output_path) and not force_download:
        logging.info(f"OFAC SDN file already exists at {output_path}. Skipping download (use force_download=True to refresh).")
        try:
            with open(output_path, 'r') as f:
                data = json.load(f)
                return len(data)
        except Exception:
            logging.warning("Failed to read existing OFAC SDN file. Initiating download...")

    url = "https://www.treasury.gov/ofac/downloads/sdn.csv"
    
    headers = [
        "ent_num", "sdn_name", "sdn_type", "program", "title", 
        "call_sign", "vess_type", "tonnage", "grt", "vess_flag", 
        "vess_owner", "remarks"
    ]
    
    success = False
    sanctioned_entities = []

    logging.info("Attempting to download OFAC SDN list CSV...")
    try:
        # Fetch CSV with a timeout
        response = requests.get(url, timeout=20, stream=True)
        if response.status_code == 200:
            # Save temporary file or load directly in pandas
            # Reading chunk by chunk or using requests raw stream
            # Let's read it directly using pandas read_csv from the URL or local file
            # To avoid memory issues and keep it fast, we can download it first.
            temp_csv = "data/raw/sdn_temp.csv"
            with open(temp_csv, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            logging.info("Downloaded CSV. Parsing and filtering energy/shipping SDNs...")
            
            # Read CSV
            df = pd.read_csv(
                temp_csv, 
                names=headers, 
                header=None, 
                on_bad_lines='skip', 
                keep_default_na=False
            )
            
            # Remove temp file
            if os.path.exists(temp_csv):
                os.remove(temp_csv)
            
            # Filter criteria: 
            # 1. Program contains energy-relevant countries: IRAN, RUSSIA, VENEZUELA, SYRIA
            # 2. Or SDN Type is '-vessel-'
            # 3. Or Remarks/Name contains energy/shipping terms: tanker, shipping, oil, petroleum
            
            mask_program = df['program'].str.contains('IRAN|RUSSIA|VENEZUELA|SYRIA', case=False, na=False)
            mask_vessel = df['sdn_type'].str.contains('vessel', case=False, na=False)
            mask_remarks = df['remarks'].str.contains('tanker|shipping|oil|petroleum', case=False, na=False)
            
            filtered_df = df[mask_program | mask_vessel | mask_remarks]
            
            # Convert to dictionary format
            for _, row in filtered_df.iterrows():
                # Clean strings
                ent = {
                    "entity_id": str(row["ent_num"]).strip(),
                    "name": str(row["sdn_name"]).strip(),
                    "type": str(row["sdn_type"]).replace("-", "").strip(),
                    "programs": [p.strip() for p in str(row["program"]).split("; ") if p.strip()],
                    "vessel_details": {
                        "call_sign": str(row["call_sign"]).strip() if row["call_sign"] else None,
                        "vessel_type": str(row["vess_type"]).strip() if row["vess_type"] else None,
                        "tonnage": str(row["tonnage"]).strip() if row["tonnage"] else None,
                        "flag": str(row["vess_flag"]).strip() if row["vess_flag"] else None,
                        "owner": str(row["vess_owner"]).strip() if row["vess_owner"] else None,
                    } if str(row["sdn_type"]).strip() == "-vessel-" else None,
                    "remarks": str(row["remarks"]).strip()
                }
                sanctioned_entities.append(ent)
                
            logging.info(f"Successfully processed {len(sanctioned_entities)} energy/shipping sanctioned entities.")
            success = True
        else:
            logging.warning(f"OFAC SDN download failed with status {response.status_code}")
    except Exception as e:
        logging.error(f"Error fetching OFAC SDN list: {e}")

    # Fallback to mock SDNs if download/parsing fails
    if not success or not sanctioned_entities:
        logging.info("Falling back to mock OFAC SDN list...")
        mock_sdns = [
            {
                "entity_id": "10001",
                "name": "ADRIAN DARYA 1",
                "type": "vessel",
                "programs": ["IRAN"],
                "vessel_details": {
                    "call_sign": "D5KV9",
                    "vessel_type": "Crude Oil Tanker",
                    "tonnage": "300000",
                    "flag": "Iran",
                    "owner": "National Iranian Tanker Company (NITC)"
                },
                "remarks": "Associated with oil shipments to Syria. Formerly known as GRACE 1."
            },
            {
                "entity_id": "10002",
                "name": "SOWAR",
                "type": "vessel",
                "programs": ["VENEZUELA"],
                "vessel_details": {
                    "call_sign": "YV3042",
                    "vessel_type": "Crude Oil Tanker",
                    "tonnage": "150000",
                    "flag": "Venezuela",
                    "owner": "PDVSA Marina"
                },
                "remarks": "Blocked for operating in the Venezuelan oil sector."
            },
            {
                "entity_id": "10003",
                "name": "SOVCOMFLOT",
                "type": "company",
                "programs": ["RUSSIA-EO14024"],
                "vessel_details": None,
                "remarks": "Russia's largest maritime shipping company, specializing in petroleum transportation."
            },
            {
                "entity_id": "10004",
                "name": "PRIME SHIPPING LLC",
                "type": "company",
                "programs": ["RUSSIA-EO14024"],
                "vessel_details": None,
                "remarks": "Transports crude oil and petroleum products on Russian inland waterways and coastal seas."
            },
            {
                "entity_id": "10005",
                "name": "KASPIY-1",
                "type": "vessel",
                "programs": ["IRAN"],
                "vessel_details": {
                    "call_sign": "UIXX",
                    "vessel_type": "Cargo Vessel",
                    "tonnage": "5000",
                    "flag": "Russia",
                    "owner": "Khazar Shipping"
                },
                "remarks": "Involved in transporting weapons and military cargo from Iran to Russia."
            }
        ]
        sanctioned_entities = mock_sdns
        logging.info(f"Loaded {len(sanctioned_entities)} mock sanctioned entities.")

    with open(output_path, "w") as f:
        json.dump(sanctioned_entities, f, indent=2)
    logging.info(f"OFAC SDN data written to {output_path}")
    return len(sanctioned_entities)

if __name__ == "__main__":
    fetch_ofac_sanctions()
