import requests
import gspread
from google.oauth2.service_account import Credentials
import json
import time
from datetime import datetime

# ============================================================
#   CONFIGURATION
# ============================================================

SERVICE_ACCOUNT_FILE = r"C:\Users\LENOVO\Desktop\dwarka_art\credentials.json"
SHEET_NAME           = "dwarka_leads"

# ============================================================
#   GOOGLE SHEETS SETUP
# ============================================================

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]

HEADERS = [
    "Company Name", "City", "State", "Phone",
    "Email", "Website", "Category", "Rating",
    "Address", "Status", "Added On"
]

def connect_sheet():
    creds  = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    client = gspread.authorize(creds)
    sheet  = client.open(SHEET_NAME).sheet1
    existing = sheet.get_all_values()
    if not existing:
        sheet.append_row(HEADERS)
        print("✅ Headers add kar diye sheet mein")
    return sheet


def get_existing_companies(sheet):
    records = sheet.get_all_records()
    return set(r["Company Name"].lower().strip() for r in records if r.get("Company Name"))


def save_leads(sheet, leads):
    existing = get_existing_companies(sheet)
    added    = 0
    skipped  = 0
    today    = datetime.now().strftime("%d-%m-%Y %H:%M")

    for lead in leads:
        name = lead.get("name", "").strip()
        if not name:
            continue
        if name.lower() in existing:
            print(f"  ⏭  Duplicate skip: {name}")
            skipped += 1
            continue

        row = [
            name,
            lead.get("city", ""),
            lead.get("state", ""),
            lead.get("phone", "") or "",
            "",
            lead.get("website", "") or "",
            lead.get("category", ""),
            lead.get("rating", "") or "",
            lead.get("address", "") or "",
            "Not Contacted",
            today
        ]
        sheet.append_row(row)
        existing.add(name.lower())
        added += 1
        print(f"  ✅ Saved: {name} ({lead.get('city', '')})")
        time.sleep(0.3)

    return added, skipped


# ============================================================
#   GOOGLE PLACES API
# ============================================================

INDUSTRY_KEYWORDS = {
    "1": ("all",       ["hotel resort", "landscaping company", "architecture firm", "garden center", "real estate developer", "municipal contractor"]),
    "2": ("hotel",     ["5 star hotel", "resort", "boutique hotel", "luxury hotel"]),
    "3": ("landscape", ["landscaping company", "garden designer", "landscape architect"]),
    "4": ("architect", ["architecture firm", "interior designer", "architectural consultant"]),
    "5": ("garden",    ["garden center", "plant nursery", "outdoor furniture shop"]),
    "6": ("builder",   ["real estate developer", "construction company", "builder"]),
    "7": ("govt",      ["municipal contractor", "government contractor", "PWD contractor"]),
}


def search_places(api_key, query, city, max_results=20):
    url    = "https://maps.googleapis.com/maps/api/place/textsearch/json"
    leads  = []
    params = {
        "query" : f"{query} in {city} India",
        "key"   : api_key,
        "region": "in",
    }

    while len(leads) < max_results:
        resp = requests.get(url, params=params)
        data = resp.json()

        if data.get("status") not in ("OK", "ZERO_RESULTS"):
            print(f"  ⚠️  API Error: {data.get('status')} — {data.get('error_message', '')}")
            break

        for place in data.get("results", []):
            if len(leads) >= max_results:
                break

            place_id = place.get("place_id")
            detail   = get_place_details(api_key, place_id)
            address  = place.get("formatted_address", "")
            city_out, state_out = extract_city_state(address)

            lead = {
                "name"    : place.get("name", ""),
                "address" : address,
                "city"    : city_out or city,
                "state"   : state_out or "",
                "phone"   : detail.get("phone", ""),
                "website" : detail.get("website", ""),
                "rating"  : str(place.get("rating", "")),
                "category": query,
            }
            leads.append(lead)
            print(f"  📍 Found: {lead['name']} — {lead['city']}")
            time.sleep(0.2)

        next_token = data.get("next_page_token")
        if not next_token or len(leads) >= max_results:
            break

        time.sleep(2)
        params = {"pagetoken": next_token, "key": api_key}

    return leads


def get_place_details(api_key, place_id):
    url    = "https://maps.googleapis.com/maps/api/place/details/json"
    params = {
        "place_id": place_id,
        "fields"  : "formatted_phone_number,website",
        "key"     : api_key,
    }
    resp   = requests.get(url, params=params)
    result = resp.json().get("result", {})
    return {
        "phone"  : result.get("formatted_phone_number", ""),
        "website": result.get("website", ""),
    }


def extract_city_state(address):
    parts = [p.strip() for p in address.split(",")]
    city  = ""
    state = ""
    if len(parts) >= 4:
        city  = parts[-4]
        state = parts[-3]
        if any(char.isdigit() for char in state):
            state = parts[-2] if len(parts) >= 2 else ""
    elif len(parts) >= 2:
        city = parts[-2]
    return city, state


# ============================================================
#   MAIN MENU
# ============================================================

def main():
    print("=" * 55)
    print("   NISH CAST IRON — Lead Generation Agent")
    print("   Powered by Google Places API")
    print("=" * 55)

    # API Key har baar user se lo
    print("\n🔑 Apni Google Places API Key daalo:")
    print("   (console.cloud.google.com > APIs > Credentials)")
    api_key = input("API Key: ").strip()
    if not api_key:
        print("❌ API Key nahi di. Bahar nikal raha hoon.")
        return

    # Sheet connect karo
    print("\n📊 Google Sheet se connect ho raha hoon...")
    try:
        sheet = connect_sheet()
        print(f"✅ Connected: '{SHEET_NAME}'")
    except Exception as e:
        print(f"❌ Sheet connect nahi hui: {e}")
        return

    while True:
        print("\n" + "-" * 40)
        print("Kya karna hai?")
        print("  1. Naye leads generate karo")
        print("  2. Sheet summary dekho")
        print("  3. Bahar niklo")
        print("-" * 40)

        choice = input("Option chuno (1/2/3): ").strip()

        if choice == "1":
            city = input("\nCity ka naam likho (e.g. Mumbai): ").strip() or "Mumbai"

            print("\nIndustry chuno:")
            print("  1. Sab (all categories)")
            print("  2. Hotels & resorts")
            print("  3. Landscaping companies")
            print("  4. Architecture firms")
            print("  5. Garden centers & nurseries")
            print("  6. Builders & developers")
            print("  7. Government contractors")
            ind_choice = input("Option (1-7): ").strip()

            if ind_choice not in INDUSTRY_KEYWORDS:
                print("⚠️  Galat option, 'all' use kar raha hoon")
                ind_choice = "1"

            cat_name, keywords = INDUSTRY_KEYWORDS[ind_choice]

            try:
                count = int(input("Kitne leads chahiye? (10-60): ").strip())
                count = max(10, min(60, count))
            except ValueError:
                count = 20

            all_leads   = []
            per_keyword = max(5, count // len(keywords))

            for kw in keywords:
                if len(all_leads) >= count:
                    break
                print(f"\n🔍 Search kar raha hoon: '{kw}' in {city}...")
                try:
                    found = search_places(api_key, kw, city, per_keyword)
                    all_leads.extend(found)
                except Exception as e:
                    print(f"  ⚠️  Error: {e}")

            # Duplicates hata do
            seen         = set()
            unique_leads = []
            for l in all_leads:
                if l["name"].lower() not in seen:
                    seen.add(l["name"].lower())
                    unique_leads.append(l)

            unique_leads = unique_leads[:count]
            print(f"\n📊 Total {len(unique_leads)} unique leads mile")

            print(f"\n💾 Google Sheet mein save kar raha hoon...")
            added, skipped = save_leads(sheet, unique_leads)
            print(f"\n🎉 Done! {added} nayi leads save hui, {skipped} duplicates skip kiye")

        elif choice == "2":
            records      = sheet.get_all_records()
            total        = len(records)
            with_phone   = sum(1 for r in records if r.get("Phone"))
            with_website = sum(1 for r in records if r.get("Website"))
            contacted    = sum(1 for r in records if r.get("Status") == "Contacted")
            not_cont     = sum(1 for r in records if r.get("Status") == "Not Contacted")

            print(f"\n📊 Sheet Summary — '{SHEET_NAME}'")
            print(f"   Total leads     : {total}")
            print(f"   With phone      : {with_phone}")
            print(f"   With website    : {with_website}")
            print(f"   Contacted       : {contacted}")
            print(f"   Not contacted   : {not_cont}")

        elif choice == "3":
            print("\n👋 Theek hai! Business badao! 🚀")
            break

        else:
            print("⚠️  Galat option. 1, 2 ya 3 likho.")
                                                                                                                                                                                                                        

if __name__ == "__main__":
    main()
