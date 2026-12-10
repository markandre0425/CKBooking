"""
test_local_generator.py
Unit and endpoint tests for local Receipt & Authorization generator.
"""

import unittest
import json
from local_generator_app import app
from local_image_engine import (
    parse_chat_booking_text,
    calculate_stay_details,
    generate_receipt_image,
    generate_auth_image
)

class TestLocalGenerator(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_health_endpoint(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        health_data = response.get_json()
        self.assertTrue(health_data.get("receipt_template"))
        self.assertTrue(health_data.get("auth_template"))

    def test_index_page(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"CK Transient Inn", response.data)

    def test_parse_endpoint(self):
        payload = {
            "raw_text": "Guest: Juan Dela Cruz (30) Driver License\nDates: 2026-05-10 to 2026-05-12\nVehicle: Toyota Innova - XYZ 9876\nAmount: 3600\nDP: 1000"
        }
        response = self.client.post("/api/parse", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        parsed_data = response.get_json()
        self.assertEqual(parsed_data["guest"], "Juan Dela Cruz")
        self.assertEqual(parsed_data["checkin"], "2026-05-10")
        self.assertEqual(parsed_data["checkout"], "2026-05-12")
        self.assertEqual(parsed_data["vehicle_model"], "Toyota Innova")
        self.assertEqual(parsed_data["vehicle_plate"], "XYZ 9876")
        self.assertEqual(parsed_data["amount"], 3600)
        self.assertEqual(parsed_data["dp"], 1000)
        self.assertEqual(parsed_data["balance"], 2600)

    def test_calculate_endpoint(self):
        payload = {
            "checkin": "2026-05-01",  # Holiday (Labor Day) -> 1800
            "checkout": "2026-05-03", # 2 nights (May 1-2: Fri holiday + Sat weekend) -> 1800 * 2 = 3600
            "dp": 1000
        }
        response = self.client.post("/api/calculate", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        calc_data = response.get_json()
        self.assertEqual(calc_data["nights"], 2)
        self.assertEqual(calc_data["total_amount"], 3600)
        self.assertEqual(calc_data["balance"], 2600)

    def test_render_receipt_endpoint(self):
        payload = {
            "guest": "Juan Dela Cruz",
            "checkin": "2026-04-10",
            "checkout": "2026-04-12",
            "total_guests": "2",
            "vehicle": "Toyota Vios - ABC 1234",
            "amount": 3600,
            "dp": 1000,
            "balance": 2600,
            "visitors": [
                {"name": "Juan Dela Cruz", "age": "30", "id": "Driver License"},
                {"name": "Maria Dela Cruz", "age": "28", "id": "Passport"}
            ]
        }
        response = self.client.post("/api/render/receipt", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/png")
        self.assertTrue(len(response.data) > 100000)

    def test_render_authorization_endpoint(self):
        payload = {
            "guest": "Juan Dela Cruz",
            "checkin": "2026-04-10",
            "checkout": "2026-04-12",
            "vehicle_model": "Toyota Vios",
            "vehicle_plate": "ABC 1234",
            "visitors": [
                {"name": "Juan Dela Cruz", "age": "30", "id": "Driver License"},
                {"name": "Maria Dela Cruz", "age": "28", "id": "Passport"}
            ]
        }
        response = self.client.post("/api/render/authorization", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/png")
        self.assertTrue(len(response.data) > 100000)

    def test_render_authorization_plate_only(self):
        img = generate_auth_image({
            "guest": "Juan Dela Cruz",
            "checkin": "2026-04-10",
            "checkout": "2026-04-12",
            "vehicle_model": "",
            "vehicle_plate": "ABC 1234",
            "vehicle_entering": "auto",
            "visitors": [{"name": "Juan Dela Cruz", "age": "30", "id": "Driver License"}]
        })
        self.assertEqual(img.size, (2550, 3900))

if __name__ == "__main__":
    unittest.main()
