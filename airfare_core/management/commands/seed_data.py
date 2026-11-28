"""
Django Management Command to initialize and seed database with routes, CPI benchmarks,
scraped fares, and historical price indices.
Usage: python manage.py seed_data
"""

from django.core.management.base import BaseCommand
from airfare_core.db import seed_routes_if_empty, seed_cpi_benchmarks_if_empty
from airfare_core.scraper import AirfareScraperPipeline
from airfare_core.index_calculator import AirfareIndexCalculator
from airfare_core.models import AirfareRepository


class Command(BaseCommand):
    help = 'Seeds MongoDB with routes, CPI benchmarks, flights, and computes initial indices'

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Initializing database seeding..."))

        # 1. Routes and CPI benchmarks
        r_count = seed_routes_if_empty()
        cpi_count = seed_cpi_benchmarks_if_empty()
        self.stdout.write(f"-> Seeded {r_count} DGCA routes and {cpi_count} CPI benchmarks.")

        # 2. Run scraping pipeline across all routes and advance windows
        self.stdout.write("-> Executing automated flight scraping pipeline...")
        scraper = AirfareScraperPipeline()
        job = scraper.run_pipeline(job_tag="initial_seed")
        self.stdout.write(self.style.SUCCESS(
            f"-> Pipeline completed! Ingested {job['records_inserted']} flights across {job['routes_count']} routes."
        ))

        # 3. Calculate and seed historical trend
        self.stdout.write("-> Generating econometric price indices & historical trend...")
        calc = AirfareIndexCalculator()
        calc.seed_historical_index_trend(days=14)
        latest = calc.generate_and_save_daily_index()

        self.stdout.write(self.style.SUCCESS(
            f"-> Index computation complete! Airfare Index (AFI): {latest['aggregate_laspeyres']} | "
            f"Augmented CPI: {latest['augmented_cpi_transport']} (Delta: +{latest['cpi_augmentation_delta']})"
        ))
        self.stdout.write(self.style.SUCCESS("Database seeding completed successfully!"))
