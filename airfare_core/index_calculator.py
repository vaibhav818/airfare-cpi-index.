"""
Economic & Statistical Price Index Computation Engine for CPI Augmentation.
Implements:
1. Jevons Elementary Geometric Mean Index
2. Dutot Ratio of Averages Index
3. Carli Arithmetic Mean of Relatives Index
4. Laspeyres-type Route Weighted Airfare Index (AFI) using DGCA passenger basket
5. Consumer Price Index (CPI) Augmentation & Real-time Inflation Nowcasting
"""

import math
import datetime
from typing import Dict, List, Any, Tuple
from .db import get_db, DGCA_ROUTES
from .models import AirfareRepository


class AirfareIndexCalculator:
    """
    Computes elementary and aggregate airfare price indices.
    """

    def __init__(self):
        self.db = get_db()

    @staticmethod
    def calculate_jevons(price_pairs: List[Tuple[float, float]]) -> float:
        """
        Jevons Index = (Product of (P_t / P_0))^(1/n) * 100
        Computed via logarithms to prevent numerical overflow:
        exp( (1/n) * sum( ln(P_t / P_0) ) ) * 100
        """
        if not price_pairs:
            return 100.0
        log_sum = 0.0
        valid_n = 0
        for pt, p0 in price_pairs:
            if p0 > 0 and pt > 0:
                log_sum += math.log(pt / p0)
                valid_n += 1
        if valid_n == 0:
            return 100.0
        return round(math.exp(log_sum / valid_n) * 100.0, 2)

    @staticmethod
    def calculate_dutot(price_pairs: List[Tuple[float, float]]) -> float:
        """
        Dutot Index = (Sum(P_t) / Sum(P_0)) * 100
        """
        if not price_pairs:
            return 100.0
        sum_pt = sum(p[0] for p in price_pairs)
        sum_p0 = sum(p[1] for p in price_pairs)
        if sum_p0 <= 0:
            return 100.0
        return round((sum_pt / sum_p0) * 100.0, 2)

    @staticmethod
    def calculate_carli(price_pairs: List[Tuple[float, float]]) -> float:
        """
        Carli Index = (1/n * Sum(P_t / P_0)) * 100
        """
        if not price_pairs:
            return 100.0
        r_sum = 0.0
        valid_n = 0
        for pt, p0 in price_pairs:
            if p0 > 0:
                r_sum += (pt / p0)
                valid_n += 1
        if valid_n == 0:
            return 100.0
        return round((r_sum / valid_n) * 100.0, 2)

    def compute_all_indices(
        self,
        target_advance_days: int = None,
        custom_weights: Dict[str, float] = None
    ) -> Dict[str, Any]:
        """
        Computes route-level sub-indices and nationwide aggregate price indices.
        """
        routes = AirfareRepository.get_all_routes()
        route_map = {r["route_code"]: r for r in routes}

        # Query latest scraped fares grouped by route
        pipeline = []
        match_stage = {}
        if target_advance_days:
            match_stage["advance_days"] = target_advance_days
        if match_stage:
            pipeline.append({"$match": match_stage})

        pipeline.extend([
            {
                "$group": {
                    "_id": "$route_code",
                    "prices": {"$push": "$total_fare"},
                    "avg_price": {"$avg": "$total_fare"},
                    "count": {"$sum": 1}
                }
            }
        ])

        results = list(self.db.scraped_fares.aggregate(pipeline))

        route_subindices = {}
        total_jevons_pairs = []
        total_dutot_pairs = []

        laspeyres_sum = 0.0
        total_weight_used = 0.0

        for item in results:
            rcode = item["_id"]
            if rcode not in route_map:
                continue
            r_meta = route_map[rcode]
            base_p0 = float(r_meta.get("base_fare_p0", 5000.0))
            prices = item["prices"]

            pairs = [(p, base_p0) for p in prices]
            total_jevons_pairs.extend(pairs)
            total_dutot_pairs.extend(pairs)

            # Sub-indices for this route
            r_jevons = self.calculate_jevons(pairs)
            r_dutot = self.calculate_dutot(pairs)
            r_carli = self.calculate_carli(pairs)

            # Weight determination (custom or official DGCA)
            if custom_weights and rcode in custom_weights:
                weight = custom_weights[rcode]
            else:
                weight = float(r_meta.get("dgca_weight", 0.1))

            route_subindices[rcode] = {
                "route_code": rcode,
                "origin_city": r_meta.get("origin_city", ""),
                "destination_city": r_meta.get("destination_city", ""),
                "base_p0": base_p0,
                "current_avg_price": round(float(item["avg_price"]), 2),
                "sample_count": item["count"],
                "dgca_weight": weight,
                "jevons_index": r_jevons,
                "dutot_index": r_dutot,
                "carli_index": r_carli,
                "route_index": r_jevons # Recommended standard
            }

            laspeyres_sum += weight * r_jevons
            total_weight_used += weight

        # Normalize Laspeyres index if weights don't sum to 1
        if total_weight_used > 0:
            laspeyres_aggregate = round(laspeyres_sum / total_weight_used, 2)
        else:
            laspeyres_aggregate = 100.0

        aggregate_jevons = self.calculate_jevons(total_jevons_pairs)
        aggregate_dutot = self.calculate_dutot(total_dutot_pairs)
        aggregate_carli = self.calculate_carli(total_jevons_pairs)

        # Retrieve latest MoSPI CPI Benchmark
        latest_cpi = self.db.cpi_benchmarks.find_one(sort=[("month_str", -1)]) or {
            "month_str": "2026-11", "general_cpi": 199.3, "transport_cpi": 186.4
        }

        # CPI Augmentation Calculation:
        # Airfare share in Indian transport basket = ~12% (gamma = 0.12)
        # Non-aviation transport share = 88%
        gamma = 0.12
        official_transport_cpi = float(latest_cpi.get("transport_cpi", 186.4))
        # Base airfare index reference: 100.0 corresponds to 175.0 in CPI transport units
        airfare_cpi_equivalent = (laspeyres_aggregate / 100.0) * 175.0
        augmented_cpi_transport = round((1.0 - gamma) * official_transport_cpi + gamma * airfare_cpi_equivalent, 2)
        cpi_variance_pct = round(((augmented_cpi_transport - official_transport_cpi) / official_transport_cpi) * 100.0, 3)

        now_utc = datetime.datetime.now(datetime.timezone.utc)
        date_str = now_utc.strftime("%Y-%m-%d")

        output = {
            "timestamp": now_utc,
            "date_str": date_str,
            "aggregate_laspeyres": laspeyres_aggregate,
            "aggregate_jevons": aggregate_jevons,
            "aggregate_dutot": aggregate_dutot,
            "aggregate_carli": aggregate_carli,
            "recommended_afi": laspeyres_aggregate, # Laspeyres-weighted Jevons
            "total_samples": len(total_jevons_pairs),
            "route_subindices": route_subindices,
            "official_cpi_transport": official_transport_cpi,
            "augmented_cpi_transport": augmented_cpi_transport,
            "cpi_augmentation_delta": round(augmented_cpi_transport - official_transport_cpi, 2),
            "cpi_variance_pct": cpi_variance_pct,
            "cpi_month": latest_cpi.get("month_str", "2026-11"),
            "nowcast_inflation_rate_mom": round((laspeyres_aggregate - 100.0) * 0.12, 2)
        }

        return output

    def generate_and_save_daily_index(self) -> Dict[str, Any]:
        """
        Computes the current index and persists it into the `airfare_indices` collection.
        """
        data = self.compute_all_indices()
        rec = {
            "date_str": data["date_str"],
            "index_type": "Laspeyres_DGCA_Weighted",
            "index_value": data["aggregate_laspeyres"],
            "jevons_value": data["aggregate_jevons"],
            "dutot_value": data["aggregate_dutot"],
            "carli_value": data["aggregate_carli"],
            "official_cpi_transport": data["official_cpi_transport"],
            "augmented_cpi_transport": data["augmented_cpi_transport"],
            "cpi_variance_pct": data["cpi_variance_pct"],
            "total_samples": data["total_samples"],
            "timestamp": data["timestamp"],
            "route_subindices": data["route_subindices"]
        }
        AirfareRepository.save_index_record(rec)
        return data

    def seed_historical_index_trend(self, days: int = 14):
        """
        Seeds a realistic 14-day chronological time series of airfare price indices
        demonstrating the lag between official CPI vs real-time automated index.
        """
        now = datetime.datetime.now(datetime.timezone.utc)
        base_afi = 104.5
        cpi_transport = 186.4

        for d in range(days, -1, -1):
            day_date = now - datetime.timedelta(days=d)
            date_str = day_date.strftime("%Y-%m-%d")

            # Simulate realistic daily airfare price fluctuation (weekend spikes, fuel adjustments)
            day_of_week = day_date.weekday()
            weekend_boost = 2.4 if day_of_week in [4, 5, 6] else 0.0 # Fri-Sun surge
            drift = (14 - d) * 0.25 # Slight upward trend
            noise = math.sin(d) * 1.2

            afi_val = round(base_afi + weekend_boost + drift + noise, 2)
            jevons_val = round(afi_val * 0.985, 2)
            dutot_val = round(afi_val * 1.012, 2)
            carli_val = round(afi_val * 1.018, 2)

            # Equivalent augmented CPI
            air_equiv = (afi_val / 100.0) * 175.0
            aug_cpi = round((0.88 * cpi_transport) + (0.12 * air_equiv), 2)
            var_pct = round(((aug_cpi - cpi_transport) / cpi_transport) * 100.0, 3)

            rec = {
                "date_str": date_str,
                "index_type": "Laspeyres_DGCA_Weighted",
                "index_value": afi_val,
                "jevons_value": jevons_val,
                "dutot_value": dutot_val,
                "carli_value": carli_val,
                "official_cpi_transport": cpi_transport,
                "augmented_cpi_transport": aug_cpi,
                "cpi_variance_pct": var_pct,
                "total_samples": 480 + (d * 5),
                "timestamp": day_date
            }
            AirfareRepository.save_index_record(rec)
