"""
Django Views and REST-style JSON API endpoints for Airfare CPI Augmentation System.
"""

import json
import csv
import datetime
import logging
from html import escape
from django.shortcuts import render
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt

from .db import (
    get_db,
    get_detected_mongo_env_keys,
    seed_routes_if_empty,
    seed_cpi_benchmarks_if_empty,
    get_db_info,
)
from .models import AirfareRepository
from .scraper import AirfareScraperPipeline
from .index_calculator import AirfareIndexCalculator

logger = logging.getLogger(__name__)


def get_dashboard_context():
    """
    Assembles real-time analytics data from MongoDB for dashboard rendering.
    Auto-initializes seed data on fresh deployments (e.g. MongoDB Atlas).
    """
    try:
        seed_routes_if_empty()
        seed_cpi_benchmarks_if_empty()

        fares_count = AirfareRepository.get_fares_count()
        if fares_count == 0:
            scraper = AirfareScraperPipeline()
            scraper.run_pipeline(job_tag="cloud_auto_seed")
            calc = AirfareIndexCalculator()
            calc.seed_historical_index_trend(days=14)
            calc.generate_and_save_daily_index()
            fares_count = AirfareRepository.get_fares_count()
    except Exception:
        fares_count = 0

    calc = AirfareIndexCalculator()
    latest_index = calc.compute_all_indices()

    recent_jobs = AirfareRepository.get_recent_jobs(limit=5)
    recent_fares = AirfareRepository.get_recent_fares(limit=10)
    routes = AirfareRepository.get_all_routes()
    index_history = AirfareRepository.get_index_history(limit=14)
    db_info = get_db_info()

    # Indian Standard Time (IST = UTC + 5:30)
    ist_tz = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    ist_now = datetime.datetime.now(ist_tz)

    return {
        "index_data": latest_index,
        "fares_count": fares_count,
        "recent_jobs": recent_jobs,
        "recent_fares": recent_fares,
        "routes": routes,
        "index_history": index_history,
        "db_info": db_info,
        "current_time": ist_now.strftime("%d %b %Y, %I:%M %p IST")
    }


def dashboard_view(request):
    """Main executive intelligence dashboard."""
    try:
        ctx = get_dashboard_context()
        return render(request, "dashboard.html", ctx)
    except Exception as exc:
        logger.exception("Dashboard rendering failed")
        env_keys = ", ".join(get_detected_mongo_env_keys()) or "None detected"
        err_name = escape(type(exc).__name__)
        err_msg = escape(str(exc))
        html = (
            "<!doctype html><html><head><title>IndiAFI Configuration Notice</title>"
            "<style>body{font-family:system-ui,sans-serif;background:#F8F9FA;color:#111827;padding:40px;}"
            ".card{max-width:760px;margin:0 auto;background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:28px;}"
            "code{background:#F3F4F6;padding:2px 6px;border-radius:4px;font-size:13px;}</style></head><body>"
            "<div class='card'><h2>Database Connection Unavailable</h2>"
            "<p>IndiAFI could not connect to MongoDB. Verify your Vercel Environment Variables and Atlas Network Access (<code>0.0.0.0/0</code>).</p>"
            f"<p><strong>Detected MongoDB env keys:</strong> <code>{escape(env_keys)}</code></p>"
            f"<p><strong>Error:</strong> <code>{err_name}: {err_msg}</code></p>"
            "</div></body></html>"
        )
        return HttpResponse(html, status=500)


def health_check_view(request):
    """Lightweight diagnostic endpoint reporting MongoDB connectivity without exposing secrets."""
    env_keys = get_detected_mongo_env_keys()
    try:
        db = get_db()
        db.command("ping")
        info = get_db_info()
        return JsonResponse({
            "status": "ok",
            "db_connected": True,
            "db_label": info.get("label"),
            "db_name": info.get("db_name"),
            "detected_mongo_env_keys": env_keys,
        })
    except Exception as exc:
        logger.exception("Health check failed")
        return JsonResponse({
            "status": "error",
            "db_connected": False,
            "detected_mongo_env_keys": env_keys,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }, status=500)


def fares_table_view(request):
    """Raw scraped flight fares data explorer with filtering."""
    route_filter = request.GET.get("route", "")
    airline_filter = request.GET.get("airline", "")
    portal_filter = request.GET.get("portal", "")

    db = get_db()
    query = {}
    if route_filter:
        query["route_code"] = route_filter.upper()
    if airline_filter:
        query["airline"] = airline_filter
    if portal_filter:
        query["source_portal"] = portal_filter

    total_matching = db.scraped_fares.count_documents(query)
    fares = list(db.scraped_fares.find(query, {"_id": 0}).sort("scraped_at", -1).limit(100))

    routes = AirfareRepository.get_all_routes()
    airlines = ["IndiGo", "Air India", "Akasa Air", "SpiceJet", "Air India Express"]
    portals = ["MakeMyTrip", "EaseMyTrip", "Yatra", "IndiGo Direct", "Air India Direct"]

    return render(request, "fares_table.html", {
        "fares": fares,
        "total_count": total_matching,
        "routes": routes,
        "airlines": airlines,
        "portals": portals,
        "selected_route": route_filter,
        "selected_airline": airline_filter,
        "selected_portal": portal_filter
    })


def simulator_view(request):
    """Economic Index Simulator allowing examiners to adjust route weights and formulas."""
    routes = AirfareRepository.get_all_routes()
    calc = AirfareIndexCalculator()
    current_index = calc.compute_all_indices()
    return render(request, "simulator.html", {
        "routes": routes,
        "current_index": current_index
    })


def api_chart_data(request):
    """Returns JSON analytics for Chart.js interactive charts."""
    calc = AirfareIndexCalculator()
    latest_index = calc.compute_all_indices()
    index_history = AirfareRepository.get_index_history(limit=20)
    elasticity_data = AirfareRepository.get_advance_booking_elasticity()
    airline_matrix = AirfareRepository.get_airline_price_matrix()
    route_summary = AirfareRepository.get_route_price_summary()

    # Time series formatting
    trend_labels = [item.get("date_str", "") for item in index_history]
    trend_afi = [item.get("index_value", 100.0) for item in index_history]
    trend_jevons = [item.get("jevons_value", item.get("index_value", 100.0)) for item in index_history]
    trend_official_cpi = [item.get("official_cpi_transport", 186.4) for item in index_history]
    trend_augmented_cpi = [item.get("augmented_cpi_transport", 186.4) for item in index_history]

    # Advance booking elasticity
    adv_labels = [f"{item['advance_days']} Days Prior" for item in elasticity_data]
    adv_fares = [item['avg_fare'] for item in elasticity_data]

    # Airline price matrix
    airline_labels = [item['airline'] for item in airline_matrix]
    airline_avg_fares = [item['avg_fare'] for item in airline_matrix]
    airline_min_fares = [item['min_fare'] for item in airline_matrix]

    # Route relatives
    route_labels = [item['route_code'] for item in route_summary]
    route_relatives = [item.get('price_relative', 100.0) for item in route_summary]
    route_weights = [round(item.get('dgca_weight', 0.1) * 100, 1) for item in route_summary]

    payload = {
        "status": "success",
        "trend": {
            "labels": trend_labels,
            "afi": trend_afi,
            "jevons": trend_jevons,
            "official_cpi": trend_official_cpi,
            "augmented_cpi": trend_augmented_cpi
        },
        "elasticity": {
            "labels": adv_labels,
            "fares": adv_fares
        },
        "airline_matrix": {
            "labels": airline_labels,
            "avg_fares": airline_avg_fares,
            "min_fares": airline_min_fares
        },
        "route_summary": {
            "labels": route_labels,
            "relatives": route_relatives,
            "weights": route_weights
        },
        "kpis": {
            "recommended_afi": latest_index["recommended_afi"],
            "official_cpi": latest_index["official_cpi_transport"],
            "augmented_cpi": latest_index["augmented_cpi_transport"],
            "delta": latest_index["cpi_augmentation_delta"],
            "total_samples": latest_index["total_samples"]
        }
    }
    return JsonResponse(payload)


@csrf_exempt
def api_trigger_scrape(request):
    """Triggers an automated or on-demand scraping execution run."""
    try:
        data = {}
        if request.body:
            try:
                data = json.loads(request.body)
            except Exception:
                pass

        routes = data.get("routes", None)
        windows = data.get("advance_windows", None)

        scraper = AirfareScraperPipeline(use_live_network=True)
        job_result = scraper.run_pipeline(routes=routes, advance_windows=windows, job_tag="manual_trigger")

        # Also recalculate index automatically after scraping
        calc = AirfareIndexCalculator()
        calc.generate_and_save_daily_index()

        return JsonResponse({
            "status": "success",
            "message": f"Scraped {job_result['records_inserted']} flights across {job_result['routes_count']} routes.",
            "job": {
                "job_id": job_result["job_id"],
                "records": job_result["records_inserted"],
                "duration": job_result["duration_seconds"],
                "portals": job_result["portals"],
                "timestamp": job_result["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
            }
        })
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)


@csrf_exempt
def api_simulate_index(request):
    """Calculates index with custom weights submitted by examiner."""
    try:
        weights = {}
        if request.body:
            body = json.loads(request.body)
            weights = body.get("weights", {})
            target_adv = body.get("advance_days", None)
        else:
            target_adv = None

        calc = AirfareIndexCalculator()
        result = calc.compute_all_indices(target_advance_days=target_adv, custom_weights=weights)

        # Convert non-serializable objects
        result["timestamp"] = result["timestamp"].isoformat()
        return JsonResponse({"status": "success", "data": result})
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)


def export_fares_csv(request):
    """Exports raw flight observations from MongoDB to CSV."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="scraped_airfares_india.csv"'

    writer = csv.writer(response)
    writer.writerow([
        "Flight Number", "Airline", "Origin", "Destination", "Route",
        "Departure Date", "Departure Time", "Advance Days",
        "Base Fare (INR)", "Taxes (INR)", "Total Fare (INR)",
        "Portal Source", "Scraped At"
    ])

    db = get_db()
    cursor = db.scraped_fares.find({}, {"_id": 0}).sort("scraped_at", -1).limit(5000)
    for f in cursor:
        writer.writerow([
            f.get("flight_number", ""),
            f.get("airline", ""),
            f.get("origin", ""),
            f.get("destination", ""),
            f.get("route_code", ""),
            f.get("departure_date", ""),
            f.get("departure_time", ""),
            f.get("advance_days", ""),
            f.get("base_fare", ""),
            f.get("taxes_fees", ""),
            f.get("total_fare", ""),
            f.get("source_portal", ""),
            f.get("scraped_at", "")
        ])

    return response
