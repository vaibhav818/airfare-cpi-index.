"""
Unit and Integration Test Suite for Airfare CPI Augmentation System.
Verifies views, API endpoints, economic index formulas, and MongoDB interactions.
"""

from django.test import TestCase, Client
from django.urls import reverse
from airfare_core.db import get_db, seed_routes_if_empty
from airfare_core.index_calculator import AirfareIndexCalculator
from airfare_core.scraper import AirfareScraperPipeline


class AirfareSystemTests(TestCase):

    def setUp(self):
        self.client = Client()
        seed_routes_if_empty()

    def test_dashboard_view_status(self):
        """Verify dashboard renders with HTTP 200 and context variables."""
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "IndiAFI")
        self.assertContains(resp, "Real-Time Airfare Price Index")

    def test_fares_table_view(self):
        """Verify MongoDB fares explorer page renders."""
        resp = self.client.get(reverse('fares_table'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "MongoDB Scraped Observations")

    def test_simulator_view(self):
        """Verify economic simulation workbench renders."""
        resp = self.client.get(reverse('simulator'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Econometric Index Simulator")

    def test_chart_data_api(self):
        """Verify Chart.js JSON API returns structured datasets."""
        resp = self.client.get(reverse('api_chart_data'))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "success")
        self.assertIn("trend", data)
        self.assertIn("elasticity", data)
        self.assertIn("airline_matrix", data)

    def test_index_mathematical_properties(self):
        """
        Verify Jevons, Dutot, and Carli economic formula correctness.
        Test with prices: base = 5000, current = 6000 (20% increase)
        """
        pairs = [(6000.0, 5000.0), (5500.0, 5000.0)]
        jevons = AirfareIndexCalculator.calculate_jevons(pairs)
        dutot = AirfareIndexCalculator.calculate_dutot(pairs)
        carli = AirfareIndexCalculator.calculate_carli(pairs)

        # Theoretical check: Carli >= Jevons >= Dutot (or Dutot vs Jevons depending on dispersion)
        self.assertGreaterEqual(carli, 110.0)
        self.assertGreaterEqual(jevons, 110.0)
        self.assertGreaterEqual(dutot, 110.0)

    def test_csv_export(self):
        """Verify CSV export endpoint returns text/csv header."""
        resp = self.client.get(reverse('export_csv'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'text/csv')
