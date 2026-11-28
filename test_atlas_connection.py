"""
MongoDB Atlas Connection & Seeding Diagnostic Utility.
Run this script to test your Atlas connection string and seed data into MongoDB Atlas:
    python test_atlas_connection.py "<your_atlas_connection_string>"
"""

import sys
import os

if len(sys.argv) > 1:
    atlas_uri = sys.argv[1].strip()
    os.environ["MONGODB_URI"] = atlas_uri
    print(f"[*] Testing connection with provided Atlas URI: {atlas_uri[:25]}... (credentials masked)")

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'airfare_index_project.settings')

try:
    import django
    django.setup()
    from airfare_core.db import get_db, get_db_info, seed_routes_if_empty, seed_cpi_benchmarks_if_empty
    from airfare_core.scraper import AirfareScraperPipeline
    from airfare_core.index_calculator import AirfareIndexCalculator

    db = get_db()
    info = get_db_info()

    print("\n" + "="*60)
    print("  MONGODB CONNECTION TEST REPORT")
    print("="*60)
    print(f"  Target Deployment : {info['label']}")
    print(f"  Database Name     : {info['db_name']}")
    print(f"  Server Version    : {info['version']}")
    print("="*60)

    # Seed routes and CPI
    r_count = seed_routes_if_empty()
    cpi_count = seed_cpi_benchmarks_if_empty()
    print(f"[+] Verified DGCA Routes Basket (Count: {db.routes.count_documents({})})")
    print(f"[+] Verified MoSPI CPI Benchmarks (Count: {db.cpi_benchmarks.count_documents({})})")

    # Check fares
    current_fares = db.scraped_fares.count_documents({})
    print(f"[+] Current Scraped Flight Observations in Atlas: {current_fares}")

    if current_fares == 0:
        print("[*] Empty collection detected. Seeding initial flight observation batch...")
        scraper = AirfareScraperPipeline()
        job = scraper.run_pipeline(job_tag="atlas_initial_seed")
        print(f"[+] Ingested {job['records_inserted']} flights across {job['routes_count']} routes.")

        calc = AirfareIndexCalculator()
        calc.seed_historical_index_trend(days=14)
        latest = calc.generate_and_save_daily_index()
        print(f"[+] Calculated Atlas Airfare Index: {latest['aggregate_laspeyres']} | Augmented CPI: {latest['augmented_cpi_transport']}")

    print("\n>>> SUCCESS: MongoDB Atlas is fully connected, indexed, and ready! <<<\n")

except Exception as e:
    print(f"\n[!] Connection Failed: {e}")
    print("\nTroubleshooting tips for MongoDB Atlas:")
    print("1. In MongoDB Atlas Dashboard -> Network Access: Add IP Address -> 'Allow Access from Anywhere' (0.0.0.0/0).")
    print("2. In MongoDB Atlas Dashboard -> Database Access: Ensure Database User username and password are correct.")
    print("3. Ensure password doesn't contain unescaped special characters (e.g. '@' should be '%40').\n")
    sys.exit(1)
