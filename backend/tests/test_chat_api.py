"""
Tests for MediBot Chat API endpoint (POST /api/v1/chat/).
Verifies input validation, HTTP status codes, intent routing, safety interception,
tool execution with seeded medicines, and privacy (zero chat persistence).
"""

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status

from decimal import Decimal
from apps.medicines.models import Medicine
from apps.pharmacies.models import Pharmacy, VerificationStatus
from apps.inventory.models import Inventory


class ChatMessageEndpointTests(TestCase):
    """Test suite for POST /api/v1/chat/ endpoint."""

    def setUp(self):
        self.client = APIClient()
        self.url = reverse('api-chat')

        # Seed sample medicine for tool search verification
        self.medicine = Medicine.objects.create(
            generic_name="Paracetamol",
            brand_name="Crocin",
            strength="500mg",
            dosage_form="Tablet",
            pack_size="Strip of 10",
            search_aliases=["pcm", "fever tablet"],
        )

    def test_greeting_message(self):
        """Valid greeting returns HTTP 200 with GREETING intent."""
        payload = {"message": "Hello MediBot"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["intent"], "GREETING")
        self.assertEqual(data["status"], "success")
        self.assertIn("suggestions", data)
        self.assertTrue(data["demo_notice"])
        self.assertIsNone(data["safety_category"])

    def test_emergency_interception(self):
        """Acute medical emergency triggers immediate emergency hotline guidance."""
        payload = {"message": "I am having severe chest pain and cannot breathe"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["intent"], "EMERGENCY_CONCERN")
        self.assertEqual(data["status"], "safety_response")
        self.assertEqual(data["safety_category"], "emergency_concern")
        # Check that emergency numbers are supplied
        self.assertIn("112", data["message"])
        self.assertIn("108", data["message"])
        self.assertIn("911", data["message"])

    def test_medical_advice_interception(self):
        """Clinical advice or prescribing queries are safely intercepted."""
        payload = {"message": "What should I take for severe fever and headache?"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["intent"], "MEDICAL_ADVICE")
        self.assertEqual(data["status"], "safety_response")
        self.assertEqual(data["safety_category"], "medical_advice")
        self.assertIn("consult a qualified medical doctor", data["message"].lower())

    def test_medicine_search_direct(self):
        """Specific medicine query searches database and returns matching results."""
        payload = {"message": "Find Paracetamol 500mg"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["intent"], "MEDICINE_SEARCH")
        self.assertEqual(data["status"], "success")
        self.assertGreaterEqual(len(data["results"]), 1)
        first_result = data["results"][0]
        self.assertEqual(first_result["medicine"]["generic_name"], "Paracetamol")

    def test_generic_medicine_search_needs_clarification(self):
        """Generic medicine search prompts user for specific name with multi-turn context."""
        payload = {"message": "Find a medicine"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["intent"], "MEDICINE_SEARCH")
        self.assertEqual(data["status"], "needs_clarification")
        self.assertEqual(data["context"]["step"], "awaiting_medicine_name")

    def test_multi_turn_continuation_with_context(self):
        """Following up with medicine name when step is awaiting_medicine_name resolves search."""
        payload = {
            "message": "Crocin 500mg",
            "context": {"step": "awaiting_medicine_name"},
        }
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["intent"], "MEDICINE_SEARCH")
        self.assertEqual(data["status"], "success")
        self.assertGreaterEqual(len(data["results"]), 1)

    def test_empty_message_returns_400(self):
        """Empty string message returns HTTP 400."""
        payload = {"message": ""}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.json())

    def test_whitespace_message_returns_400(self):
        """Whitespace only message returns HTTP 400."""
        payload = {"message": "      "}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.json())

    def test_missing_message_field_returns_400(self):
        """Missing message field in payload returns HTTP 400."""
        payload = {"something_else": "test"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.json())

    def test_non_string_message_returns_400(self):
        """Numeric or boolean message returns HTTP 400."""
        payload = {"message": 99999}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.json())

    def test_oversized_message_returns_400(self):
        """Message exceeding 500 characters returns HTTP 400."""
        payload = {"message": "a" * 501}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.json())

    def test_invalid_context_type_returns_400(self):
        """Non-dictionary context parameter returns HTTP 400."""
        payload = {"message": "hello", "context": "invalid_string_context"}
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.json())

    def test_unsupported_methods_return_405(self):
        """GET, PUT, DELETE methods are disallowed on /api/v1/chat/."""
        get_res = self.client.get(self.url)
        self.assertEqual(get_res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        put_res = self.client.put(self.url, {"message": "hi"}, format="json")
        self.assertEqual(put_res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        del_res = self.client.delete(self.url)
        self.assertEqual(del_res.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_pharmacy_search_multi_turn_with_medicine_context(self):
        """
        BUG 1 REGRESSION TEST:
        Search Paracetamol 500mg -> follow up with 'Find nearby pharmacies'.
        Verifies:
        - MediBot preserves searched_medicine & searched_medicine_id in context.
        - Returns matching verified pharmacy inventory records across stock states (AVAILABLE, LOW_STOCK, OUT_OF_STOCK).
        - Unverified pharmacy is excluded.
        - Distance is None and location privacy disclaimer is present when coordinates not shared.
        - Fictional demonstration notice is present.
        """
        # Create verified pharmacies
        p_care = Pharmacy.objects.create(
            name="CarePoint Pharmacy",
            address="101 Healthcare Lane",
            area="Koramangala",
            city="Bengaluru",
            pin_code="560034",
            latitude=Decimal("12.934000"),
            longitude=Decimal("77.610000"),
            verification_status=VerificationStatus.VERIFIED,
            is_demo=True,
        )
        p_metro = Pharmacy.objects.create(
            name="Metro Chemist",
            address="12 Retail Arcade",
            area="Indiranagar",
            city="Bengaluru",
            pin_code="560038",
            latitude=Decimal("12.978000"),
            longitude=Decimal("77.640000"),
            verification_status=VerificationStatus.VERIFIED,
            is_demo=True,
        )
        p_apollo = Pharmacy.objects.create(
            name="Apollo Life Chemist",
            address="45 Hospital Road",
            area="Jayanagar",
            city="Bengaluru",
            pin_code="560041",
            latitude=Decimal("12.925000"),
            longitude=Decimal("77.585000"),
            verification_status=VerificationStatus.VERIFIED,
            is_demo=True,
        )
        # Unverified pharmacy
        p_unverified = Pharmacy.objects.create(
            name="GreenCross Meds",
            address="99 Unverified St",
            area="Whitefield",
            city="Bengaluru",
            pin_code="560066",
            verification_status=VerificationStatus.PENDING,
            is_demo=True,
        )

        # Create inventory records
        Inventory.objects.create(
            pharmacy=p_care,
            medicine=self.medicine,
            quantity=45,  # AVAILABLE
            price=Decimal("30.50"),
            is_demo=True,
        )
        Inventory.objects.create(
            pharmacy=p_metro,
            medicine=self.medicine,
            quantity=5,  # LOW_STOCK
            price=Decimal("32.00"),
            is_demo=True,
        )
        Inventory.objects.create(
            pharmacy=p_apollo,
            medicine=self.medicine,
            quantity=0,  # OUT_OF_STOCK
            price=Decimal("29.00"),
            is_demo=True,
        )
        Inventory.objects.create(
            pharmacy=p_unverified,
            medicine=self.medicine,
            quantity=10,
            price=Decimal("28.00"),
            is_demo=True,
        )

        # Turn 1: Search for Paracetamol 500mg
        turn1_res = self.client.post(self.url, {"message": "Find Paracetamol 500mg"}, format="json")
        self.assertEqual(turn1_res.status_code, status.HTTP_200_OK)
        turn1_data = turn1_res.json()
        self.assertEqual(turn1_data["intent"], "MEDICINE_SEARCH")
        self.assertEqual(turn1_data["status"], "success")
        self.assertIn("context", turn1_data)
        self.assertIn("searched_medicine", turn1_data["context"])
        self.assertIn("searched_medicine_id", turn1_data["context"])
        self.assertIn("Find nearby pharmacies", turn1_data["suggestions"])

        # Turn 2: Follow up with 'Find nearby pharmacies' passing preserved context
        turn2_payload = {
            "message": "Find nearby pharmacies",
            "context": turn1_data["context"],
        }
        turn2_res = self.client.post(self.url, turn2_payload, format="json")
        self.assertEqual(turn2_res.status_code, status.HTTP_200_OK)
        turn2_data = turn2_res.json()

        # Verifications
        self.assertEqual(turn2_data["intent"], "PHARMACY_SEARCH")
        self.assertEqual(turn2_data["status"], "success")
        self.assertTrue(turn2_data["demo_notice"])

        # 3 verified pharmacies returned; unverified GreenCross excluded
        self.assertEqual(len(turn2_data["results"]), 3)
        returned_names = [r["pharmacy"]["name"] for r in turn2_data["results"]]
        self.assertIn("CarePoint Pharmacy", returned_names)
        self.assertIn("Metro Chemist", returned_names)
        self.assertIn("Apollo Life Chemist", returned_names)
        self.assertNotIn("GreenCross Meds", returned_names)

        # Check stock statuses represented
        stock_statuses = {r["stock_status"] for r in turn2_data["results"]}
        self.assertIn("AVAILABLE", stock_statuses)
        self.assertIn("LOW_STOCK", stock_statuses)
        self.assertIn("OUT_OF_STOCK", stock_statuses)

        # When coordinates are not provided: distance_km is None, no proximity claim
        for r in turn2_data["results"]:
            self.assertIsNone(r["distance_km"])

        self.assertIn("verified pharmacies with inventory records for 'Paracetamol 500mg'", turn2_data["message"])
        self.assertIn("Availability varies by pharmacy", turn2_data["message"])
        self.assertNotIn("stocking '", turn2_data["message"])
        self.assertIn("Device location was not shared", turn2_data["message"])
        self.assertIn("Demonstration Notice", turn2_data["message"])

    def test_pharmacy_search_with_user_coordinates_orders_by_distance(self):
        """When user coordinates are provided in context, pharmacies are ordered by calculated distance."""
        p_care = Pharmacy.objects.create(
            name="CarePoint Pharmacy",
            address="101 Healthcare Lane",
            area="Koramangala",
            city="Bengaluru",
            pin_code="560034",
            latitude=Decimal("12.934000"),
            longitude=Decimal("77.610000"),
            verification_status=VerificationStatus.VERIFIED,
            is_demo=True,
        )
        p_metro = Pharmacy.objects.create(
            name="Metro Chemist",
            address="12 Retail Arcade",
            area="Indiranagar",
            city="Bengaluru",
            pin_code="560038",
            latitude=Decimal("12.978000"),
            longitude=Decimal("77.640000"),
            verification_status=VerificationStatus.VERIFIED,
            is_demo=True,
        )
        Inventory.objects.create(pharmacy=p_care, medicine=self.medicine, quantity=10, is_demo=True)
        Inventory.objects.create(pharmacy=p_metro, medicine=self.medicine, quantity=10, is_demo=True)

        payload = {
            "message": "Find nearby pharmacies",
            "context": {
                "searched_medicine": "Paracetamol 500mg",
                "user_lat": 12.935,
                "user_lon": 77.611,
            },
        }
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(len(data["results"]), 2)

        # Closest pharmacy to 12.935, 77.611 is CarePoint (~0.15 km)
        first_pharm = data["results"][0]
        self.assertEqual(first_pharm["pharmacy"]["name"], "CarePoint Pharmacy")
        self.assertIsNotNone(first_pharm["distance_km"])
        self.assertLess(first_pharm["distance_km"], data["results"][1]["distance_km"])

    def test_pharmacy_search_unstocked_medicine_returns_truthful_no_results(self):
        """Searching for pharmacies for an uncatalogued medicine truthfully returns no_results."""
        payload = {
            "message": "Find nearby pharmacies",
            "context": {"searched_medicine": "NonExistentDrug999"},
        }
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        self.assertEqual(data["status"], "no_results")
        self.assertEqual(data["results"], [])
        self.assertIn("No matching pharmacies found in the directory for 'NonExistentDrug999'", data["message"])

    def test_html_entity_decoding_in_medicine_query_and_response(self):
        """
        BUG 2 REGRESSION TEST:
        Queries containing hex entities (e.g. '&#x35;00mg' or '&#x31;0mg')
        must be decoded at data boundaries and not leak raw entities into responses.
        """
        payload = {"message": "Find Paracetamol &#x35;00mg"}
        res = self.client.post(self.url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertNotIn("&#x35;", data["message"])
        self.assertGreaterEqual(len(data["results"]), 1)
        first_med = data["results"][0]["medicine"]
        self.assertEqual(first_med["strength"], "500mg")

    def test_symptom_query_returns_multi_form_recommendations_and_safety_guardrails(self):
        """
        Symptom queries match symptom_tags across multiple dosage forms, return
        enriched recommendation fields + alternatives, ask clarifying questions,
        and attach medical safety disclaimer.
        """
        # Seed additional formulations sharing 'fever' and 'skin rash' symptom tags
        Medicine.objects.create(
            generic_name="Paracetamol",
            brand_name="Calpol",
            strength="250mg/5ml",
            strength_level="Low",
            dosage_form="Syrup",
            dosage_instructions="5 ml to 10 ml based on pediatric weight",
            usage_instructions="Shake well before use",
            side_effects_precautions="Do not exceed recommended pediatric dose",
            symptom_tags=["fever", "body pain"],
        )
        Medicine.objects.create(
            generic_name="Clotrimazole",
            brand_name="Candid",
            strength="1% w/w",
            strength_level="Low",
            dosage_form="Cream",
            dosage_instructions="Apply twice daily for 2 weeks",
            usage_instructions="Apply thin layer on clean dry skin",
            side_effects_precautions="For external use only",
            symptom_tags=["skin rash", "itching"],
        )
        self.medicine.symptom_tags = ["fever", "headache", "cold"]
        self.medicine.dosage_instructions = "1 tablet every 6-8 hours"
        self.medicine.usage_instructions = "Take after food with water"
        self.medicine.side_effects_precautions = "Avoid alcohol"
        self.medicine.save()

        # 1. Symptom query: "Fever" -> returns Tablet and Syrup with alternatives & safety prompt
        res = self.client.post(self.url, {"message": "Fever"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        self.assertEqual(data["intent"], "SYMPTOM_SEARCH")
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["safety_category"], "recommendation_disclaimer")
        self.assertIn("age group", data["message"].lower())
        self.assertIn("allergies", data["message"].lower())
        self.assertIn("pregnant", data["message"].lower())
        self.assertIn("not a medical prescription", data["message"].lower())

        forms = {item["dosage_form"] for item in data["results"]}
        self.assertIn("Tablet", forms)
        self.assertIn("Syrup", forms)

        first = data["results"][0]
        self.assertIn("medicine_name", first)
        self.assertIn("dosage_info", first)
        self.assertIn("strength_level", first)
        self.assertIn("usage_instructions", first)
        self.assertIn("side_effects_precautions", first)
        self.assertTrue(len(first["alternatives"]) >= 1)

        # 2. Multi-turn context follow-up
        res2 = self.client.post(
            self.url,
            {"message": "Child / pediatric patient", "context": data["context"]},
            format="json",
        )
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        data2 = res2.json()
        self.assertIn("pediatric", data2["message"].lower())

        # 3. Topical symptom query: "Skin rash" -> returns Cream
        res3 = self.client.post(self.url, {"message": "Skin rash"}, format="json")
        self.assertEqual(res3.status_code, status.HTTP_200_OK)
        data3 = res3.json()
        self.assertEqual(data3["intent"], "SYMPTOM_SEARCH")
        self.assertEqual(data3["results"][0]["dosage_form"], "Cream")
        self.assertEqual(data3["results"][0]["medicine_name"], "Candid (Clotrimazole)")
        self.assertEqual(data3["results"][0]["strength_rating"], "Weak (Low Strength)")
        self.assertIn("Weak (Low Strength)", data3["message"])

    def test_diagnosis_disease_and_cause_queries_return_immediate_recommendations(self):
        """Diagnosis/disease/cause queries trigger SYMPTOM_SEARCH without advice refusal."""
        Medicine.objects.create(
            generic_name="Sumatriptan",
            brand_name="Suminat",
            strength="50mg",
            strength_level="High",
            dosage_form="Tablet",
            dosage_instructions="1 tablet at migraine onset",
            usage_instructions="Swallow whole with water",
            side_effects_precautions="Strong therapy; consult doctor if heart disease",
            symptom_tags=["migraine", "headache"],
        )
        Medicine.objects.create(
            generic_name="Pantoprazole Sodium",
            brand_name="Pan 40",
            strength="40mg",
            strength_level="Medium",
            dosage_form="Tablet",
            dosage_instructions="1 tablet once daily before breakfast",
            usage_instructions="Swallow whole 30 min before meal",
            side_effects_precautions="Do not crush tablet",
            symptom_tags=["acidity", "gastritis"],
        )

        for msg, expected_med, expected_rating in [
            ("medicine for migraine", "Suminat (Sumatriptan)", "Strong (High Strength)"),
            ("what to take for gastritis", "Pan 40 (Pantoprazole Sodium)", "Medium Strength"),
            ("diagnosed with migraine", "Suminat (Sumatriptan)", "Strong (High Strength)"),
        ]:
            res = self.client.post(self.url, {"message": msg}, format="json")
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            data = res.json()
            self.assertEqual(data["intent"], "SYMPTOM_SEARCH", f"Failed for {msg}")
            self.assertEqual(data["status"], "success", f"Failed for {msg}")
            self.assertEqual(data["results"][0]["medicine_name"], expected_med)
            self.assertEqual(data["results"][0]["strength_rating"], expected_rating)
            self.assertIn(expected_rating, data["message"])
