"""
Data Models and Aggregation Repositories for MongoDB
Encapsulates MongoDB documents, validation, and advanced analytical queries.
"""

import datetime
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Any
from .db import get_db


@dataclass
class Route:
    route_code: str
    origin: str
    origin_city: str
    destination: str
    destination_city: str
    distance_km: int
    dgca_weight: float
    tier: str
    base_fare_p0: float

    @classmethod
    def from_dict(cls, data: dict) -> 'Route':
        return cls(
            route_code=data.get('route_code', ''),
            origin=data.get('origin', ''),
            origin_city=data.get('origin_city', ''),
            destination=data.get('destination', ''),
            destination_city=data.get('destination_city', ''),
            distance_km=int(data.get('distance_km', 0)),
            dgca_weight=float(data.get('dgca_weight', 0.0)),
            tier=data.get('tier', 'Metro-Metro'),
            base_fare_p0=float(data.get('base_fare_p0', 5000.0))
        )

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScrapedFare:
    airline: str
    flight_number: str
    origin: str
    destination: str
    route_code: str
    departure_date: str  # YYYY-MM-DD
    departure_time: str  # HH:MM
    arrival_time: str    # HH:MM
    advance_days: int    # 1, 3, 7, 15, 30
    base_fare: float
    taxes_fees: float
    total_fare: float
    cabin_class: str     # Economy
    source_portal: str   # MakeMyTrip, EaseMyTrip, Yatra, IndiGoDirect
    scraped_at: datetime.datetime

    def to_dict(self) -> dict:
        d = asdict(self)
        if isinstance(d['scraped_at'], datetime.datetime):
            d['scraped_at_iso'] = d['scraped_at'].isoformat()
        return d


class AirfareRepository:
    """
    Data Access Object (DAO) for flight fares, routes, indices, and audit logs.
    """

    @staticmethod
    def get_all_routes() -> List[dict]:
        db = get_db()
        return list(db.routes.find({}, {"_id": 0}))

    @staticmethod
    def get_route(route_code: str) -> Optional[dict]:
        db = get_db()
        return db.routes.find_one({"route_code": route_code.upper()}, {"_id": 0})

    @staticmethod
    def insert_fare(fare: ScrapedFare) -> str:
        db = get_db()
        doc = fare.to_dict()
        result = db.scraped_fares.insert_one(doc)
        return str(result.inserted_id)

    @staticmethod
    def insert_fares_bulk(fares: List[dict]) -> int:
        db = get_db()
        if not fares:
            return 0
        result = db.scraped_fares.insert_many(fares)
        return len(result.inserted_ids)

    @staticmethod
    def get_fares_count() -> int:
        db = get_db()
        return db.scraped_fares.count_documents({})

    @staticmethod
    def get_recent_fares(limit: int = 50, route: Optional[str] = None, airline: Optional[str] = None) -> List[dict]:
        db = get_db()
        query = {}
        if route:
            query["route_code"] = route.upper()
        if airline:
            query["airline"] = airline
        cursor = db.scraped_fares.find(query, {"_id": 0}).sort("scraped_at", -1).limit(limit)
        return list(cursor)

    @staticmethod
    def get_airline_price_matrix() -> List[dict]:
        """
        MongoDB Aggregation pipeline to calculate average, minimum, and count of fares per airline.
        """
        db = get_db()
        pipeline = [
            {
                "$group": {
                    "_id": "$airline",
                    "avg_fare": {"$avg": "$total_fare"},
                    "min_fare": {"$min": "$total_fare"},
                    "max_fare": {"$max": "$total_fare"},
                    "flight_count": {"$sum": 1}
                }
            },
            {
                "$project": {
                    "airline": "$_id",
                    "avg_fare": {"$round": ["$avg_fare", 2]},
                    "min_fare": {"$round": ["$min_fare", 2]},
                    "max_fare": {"$round": ["$max_fare", 2]},
                    "flight_count": 1,
                    "_id": 0
                }
            },
            {"$sort": {"flight_count": -1}}
        ]
        return list(db.scraped_fares.aggregate(pipeline))

    @staticmethod
    def get_advance_booking_elasticity() -> List[dict]:
        """
        MongoDB Aggregation pipeline: Average fare by advance booking window (1, 3, 7, 15, 30 days).
        Demonstrates price dynamic yield management.
        """
        db = get_db()
        pipeline = [
            {
                "$group": {
                    "_id": "$advance_days",
                    "avg_fare": {"$avg": "$total_fare"},
                    "sample_size": {"$sum": 1}
                }
            },
            {
                "$project": {
                    "advance_days": "$_id",
                    "avg_fare": {"$round": ["$avg_fare", 2]},
                    "sample_size": 1,
                    "_id": 0
                }
            },
            {"$sort": {"advance_days": 1}}
        ]
        return list(db.scraped_fares.aggregate(pipeline))

    @staticmethod
    def get_route_price_summary() -> List[dict]:
        """
        MongoDB Aggregation pipeline: Current average fare per route vs Base Fare P0.
        """
        db = get_db()
        pipeline = [
            {
                "$group": {
                    "_id": "$route_code",
                    "current_avg_fare": {"$avg": "$total_fare"},
                    "min_fare": {"$min": "$total_fare"},
                    "max_fare": {"$max": "$total_fare"},
                    "sample_size": {"$sum": 1}
                }
            },
            {
                "$lookup": {
                    "from": "routes",
                    "localField": "_id",
                    "foreignField": "route_code",
                    "as": "route_info"
                }
            },
            {"$unwind": "$route_info"},
            {
                "$project": {
                    "route_code": "$_id",
                    "origin_city": "$route_info.origin_city",
                    "destination_city": "$route_info.destination_city",
                    "dgca_weight": "$route_info.dgca_weight",
                    "base_fare_p0": "$route_info.base_fare_p0",
                    "current_avg_fare": {"$round": ["$current_avg_fare", 2]},
                    "min_fare": {"$round": ["$min_fare", 2]},
                    "price_relative": {
                        "$round": [
                            {"$multiply": [{"$divide": ["$current_avg_fare", "$route_info.base_fare_p0"]}, 100]},
                            2
                        ]
                    },
                    "sample_size": 1,
                    "_id": 0
                }
            },
            {"$sort": {"dgca_weight": -1}}
        ]
        return list(db.scraped_fares.aggregate(pipeline))

    @staticmethod
    def log_scraping_job(job_data: dict) -> str:
        db = get_db()
        result = db.scraper_jobs.insert_one(job_data)
        return str(result.inserted_id)

    @staticmethod
    def get_recent_jobs(limit: int = 10) -> List[dict]:
        db = get_db()
        cursor = db.scraper_jobs.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit)
        return list(cursor)

    @staticmethod
    def save_index_record(record: dict) -> str:
        db = get_db()
        db.airfare_indices.update_one(
            {"date_str": record["date_str"], "index_type": record["index_type"]},
            {"$set": record},
            upsert=True
        )
        return record["date_str"]

    @staticmethod
    def get_index_history(limit: int = 30) -> List[dict]:
        db = get_db()
        cursor = db.airfare_indices.find({}, {"_id": 0}).sort("date_str", 1).limit(limit)
        return list(cursor)

    @staticmethod
    def get_cpi_benchmarks() -> List[dict]:
        db = get_db()
        cursor = db.cpi_benchmarks.find({}, {"_id": 0}).sort("month_str", 1)
        return list(cursor)
