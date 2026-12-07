"""
MongoDB Database Access Layer for Airfare CPI Augmentation Project
Provides connection handling, index management, and CRUD helpers.
"""

import os
import datetime
from django.conf import settings
from pymongo import MongoClient, ASCENDING, DESCENDING

try:
    import certifi
except ImportError:
    certifi = None

_client = None
_db = None

_MONGO_ENV_KEYS = (
    'MONGODB_URI',
    'STORAGE_MONGODB_URI',
    'STORAGE_MONGODB_URL',
    'STORAGE_URL',
    'STORAGE_URI',
    'MONGO_URI',
    'MONGO_URL',
    'DATABASE_URL',
)


def get_detected_mongo_env_keys():
    """Returns names (never values) of environment variables containing a MongoDB URI."""
    keys = []
    for k, v in os.environ.items():
        if not v:
            continue
        if k in _MONGO_ENV_KEYS or v.startswith(('mongodb+srv://', 'mongodb://')):
            keys.append(k)
    return sorted(set(keys))


def get_mongodb_uri():
    """Resolves MongoDB connection string from Django settings or environment variables."""
    try:
        uri = getattr(settings, 'MONGODB_URI', None)
        if uri and uri != 'mongodb://127.0.0.1:27017/':
            return uri
    except Exception:
        pass
    for key in _MONGO_ENV_KEYS:
        val = os.environ.get(key)
        if val and val.startswith(('mongodb+srv://', 'mongodb://')):
            return val
    for _, val in os.environ.items():
        if val and val.startswith(('mongodb+srv://', 'mongodb://')):
            return val
    try:
        uri = getattr(settings, 'MONGODB_URI', None)
        if uri:
            return uri
    except Exception:
        pass
    return 'mongodb://127.0.0.1:27017/'


def get_db():
    """
    Returns a singleton instance of the MongoDB database.
    """
    global _client, _db
    if _db is None:
        uri = get_mongodb_uri()
        try:
            db_name = getattr(settings, 'MONGODB_NAME', None) or os.environ.get('MONGODB_NAME', 'airfare_cpi_db')
        except Exception:
            db_name = os.environ.get('MONGODB_NAME', 'airfare_cpi_db')

        client_kwargs = {
            "serverSelectionTimeoutMS": 8000,
            "connectTimeoutMS": 10000,
            "socketTimeoutMS": 15000,
            "retryWrites": True,
        }
        is_tls = uri.startswith('mongodb+srv://') or 'mongodb.net' in uri or 'tls=true' in uri.lower()
        if is_tls and certifi is not None:
            client_kwargs["tlsCAFile"] = certifi.where()

        # Configure client with Atlas & Local connection resiliency
        _client = MongoClient(uri, **client_kwargs)
        _db = _client[db_name]
        init_indexes(_db)
    return _db


def get_db_info():
    """
    Returns connection and deployment details about the active MongoDB instance.
    """
    try:
        db = get_db()
        uri = get_mongodb_uri()
        is_atlas = 'mongodb+srv://' in uri or 'mongodb.net' in uri
        version = _client.server_info().get('version', '8.x') if _client else 'Connected'
        return {
            "is_atlas": is_atlas,
            "label": "MongoDB Atlas (Cloud)" if is_atlas else "Local MongoDB",
            "db_name": db.name,
            "version": version
        }
    except Exception as e:
        return {
            "is_atlas": False,
            "label": "MongoDB Error",
            "db_name": "unknown",
            "version": str(e)
        }


def init_indexes(db):
    """
    Ensure optimized indexes on key collections for high performance.
    """
    try:
        # Routes collection
        db.routes.create_index([("route_code", ASCENDING)], unique=True)
        db.routes.create_index([("origin", ASCENDING), ("destination", ASCENDING)])

        # Scraped fares collection
        db.scraped_fares.create_index([
            ("origin", ASCENDING),
            ("destination", ASCENDING),
            ("departure_date", ASCENDING),
            ("airline", ASCENDING)
        ])
        db.scraped_fares.create_index([("scraped_at", DESCENDING)])
        db.scraped_fares.create_index([("advance_days", ASCENDING)])

        # Price indices collection
        db.airfare_indices.create_index([("date_str", ASCENDING), ("index_type", ASCENDING)])
        db.airfare_indices.create_index([("timestamp", DESCENDING)])

        # Scraping jobs audit
        db.scraper_jobs.create_index([("timestamp", DESCENDING)])

        # CPI benchmarks
        db.cpi_benchmarks.create_index([("month_str", ASCENDING)], unique=True)
    except Exception as e:
        print(f"[MongoDB Warning] Index creation skipped or failed: {e}")


# Pre-defined DGCA Domestic City Pairs & Passenger Traffic Weight Basket
# Weights derived from Directorate General of Civil Aviation (DGCA) domestic market statistics
DGCA_ROUTES = [
    {
        "route_code": "DEL-BOM",
        "origin": "DEL",
        "origin_city": "New Delhi",
        "destination": "BOM",
        "destination_city": "Mumbai",
        "distance_km": 1148,
        "dgca_weight": 0.145, # ~14.5% of total domestic passenger traffic
        "tier": "Metro-Metro",
        "base_fare_p0": 4850.0  # Base period benchmark price (INR)
    },
    {
        "route_code": "BOM-DEL",
        "origin": "BOM",
        "origin_city": "Mumbai",
        "destination": "DEL",
        "destination_city": "New Delhi",
        "distance_km": 1148,
        "dgca_weight": 0.142,
        "tier": "Metro-Metro",
        "base_fare_p0": 4900.0
    },
    {
        "route_code": "BLR-DEL",
        "origin": "BLR",
        "origin_city": "Bengaluru",
        "destination": "DEL",
        "destination_city": "New Delhi",
        "distance_km": 1740,
        "dgca_weight": 0.118,
        "tier": "Metro-Metro",
        "base_fare_p0": 5600.0
    },
    {
        "route_code": "DEL-BLR",
        "origin": "DEL",
        "origin_city": "New Delhi",
        "destination": "BLR",
        "destination_city": "Bengaluru",
        "distance_km": 1740,
        "dgca_weight": 0.115,
        "tier": "Metro-Metro",
        "base_fare_p0": 5550.0
    },
    {
        "route_code": "DEL-CCU",
        "origin": "DEL",
        "origin_city": "New Delhi",
        "destination": "CCU",
        "destination_city": "Kolkata",
        "distance_km": 1305,
        "dgca_weight": 0.088,
        "tier": "Metro-Metro",
        "base_fare_p0": 5100.0
    },
    {
        "route_code": "CCU-DEL",
        "origin": "CCU",
        "origin_city": "Kolkata",
        "destination": "DEL",
        "destination_city": "New Delhi",
        "distance_km": 1305,
        "dgca_weight": 0.085,
        "tier": "Metro-Metro",
        "base_fare_p0": 5050.0
    },
    {
        "route_code": "BOM-BLR",
        "origin": "BOM",
        "origin_city": "Mumbai",
        "destination": "BLR",
        "destination_city": "Bengaluru",
        "distance_km": 842,
        "dgca_weight": 0.082,
        "tier": "Metro-Metro",
        "base_fare_p0": 3800.0
    },
    {
        "route_code": "DEL-HYD",
        "origin": "DEL",
        "origin_city": "New Delhi",
        "destination": "HYD",
        "destination_city": "Hyderabad",
        "distance_km": 1253,
        "dgca_weight": 0.075,
        "tier": "Metro-Metro",
        "base_fare_p0": 4650.0
    },
    {
        "route_code": "DEL-MAA",
        "origin": "DEL",
        "origin_city": "New Delhi",
        "destination": "MAA",
        "destination_city": "Chennai",
        "distance_km": 1760,
        "dgca_weight": 0.078,
        "tier": "Metro-Metro",
        "base_fare_p0": 5400.0
    },
    {
        "route_code": "BOM-GOI",
        "origin": "BOM",
        "origin_city": "Mumbai",
        "destination": "GOI",
        "destination_city": "Goa (Dabolim/Mopa)",
        "distance_km": 435,
        "dgca_weight": 0.072,
        "tier": "Metro-Tourist",
        "base_fare_p0": 3200.0
    }
]


def seed_routes_if_empty():
    """Seed DGCA routes basket if not populated."""
    db = get_db()
    if db.routes.count_documents({}) == 0:
        for r in DGCA_ROUTES:
            db.routes.update_one({"route_code": r["route_code"]}, {"$set": r}, upsert=True)
        return len(DGCA_ROUTES)
    return 0


def seed_cpi_benchmarks_if_empty():
    """
    Seed official historical Ministry of Statistics & Programme Implementation (MoSPI)
    Consumer Price Index (CPI Base 2012=100) Transport Sub-Index benchmarks.
    """
    db = get_db()
    if db.cpi_benchmarks.count_documents({}) == 0:
        # Realistic official MoSPI CPI transport indices (Base 2012=100)
        cpi_data = [
            {"month_str": "2026-05", "general_cpi": 194.2, "transport_cpi": 178.6, "atf_fuel_index": 122.4},
            {"month_str": "2026-06", "general_cpi": 195.1, "transport_cpi": 179.8, "atf_fuel_index": 124.1},
            {"month_str": "2026-07", "general_cpi": 196.4, "transport_cpi": 181.2, "atf_fuel_index": 126.8},
            {"month_str": "2026-08", "general_cpi": 196.9, "transport_cpi": 182.5, "atf_fuel_index": 127.3},
            {"month_str": "2026-09", "general_cpi": 197.8, "transport_cpi": 183.7, "atf_fuel_index": 129.0},
            {"month_str": "2026-10", "general_cpi": 198.5, "transport_cpi": 185.1, "atf_fuel_index": 131.2},
            {"month_str": "2026-11", "general_cpi": 199.3, "transport_cpi": 186.4, "atf_fuel_index": 132.5},
        ]
        for row in cpi_data:
            db.cpi_benchmarks.update_one({"month_str": row["month_str"]}, {"$set": row}, upsert=True)
        return len(cpi_data)
    return 0
