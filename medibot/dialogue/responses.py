"""
Standardized conversational responses and prompt templates for MediBot.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

GREETING_MESSAGE = (
    "Hello! I am MediBot, your medicine discovery assistant. "
    "I can help you search for medicines by brand or generic name, understand availability statuses, "
    "and explain how MediLocate helps you locate needed prescriptions. "
    "What medicine or topic can I assist you with today?"
)

GREETING_SUGGESTIONS = [
    "Find Paracetamol 500mg",
    "How does MediLocate work?",
    "What does low stock mean?",
]

HOW_IT_WORKS_MESSAGE = (
    "MediLocate is an intelligent healthcare platform designed to help patients find medicines:\n\n"
    "1. Search: Search by commercial brand name, active generic ingredient, dosage, or form.\n"
    "2. Locate: Discover nearby pharmacies stocking your required formulation.\n"
    "3. Verify: Review real-time stock levels and verification timestamps so you never make unnecessary trips.\n\n"
    "Please note: MediBot provides informational location assistance and never prescribes, diagnoses, or sells medicines directly."
)

HOW_IT_WORKS_SUGGESTIONS = [
    "Search for a medicine",
    "What does low stock mean?",
    "How can my pharmacy join?",
]

PHARMACY_ONBOARDING_MESSAGE = (
    "Licensed retail pharmacies will be able to partner with MediLocate to list their establishments, "
    "publish verified inventory, and help patients in their neighbourhood find urgent medications. "
    "Pharmacy self-registration and dashboard tools are currently scheduled for rollout in an upcoming phase."
)

PHARMACY_ONBOARDING_SUGGESTIONS = [
    "How does MediLocate work?",
    "Search for a medicine",
]

AVAILABILITY_HELP_MESSAGE = (
    "In MediLocate, availability statuses are calculated dynamically to provide clear transparency:\n\n"
    "• AVAILABLE: The pharmacy has confirmed healthy stock (10+ units).\n"
    "• LOW STOCK: Less than 10 units remain. We strongly recommend contacting the pharmacy before travelling.\n"
    "• OUT OF STOCK: Confirmed zero units currently available.\n"
    "• OUTDATED / UNCONFIRMED: The inventory record is older than 24 hours and cannot be verified as current.\n"
    "• UNKNOWN: The pharmacy has not reported inventory counts for this medicine."
)

AVAILABILITY_HELP_SUGGESTIONS = [
    "Find Paracetamol 500mg",
    "How does MediLocate work?",
]

UNKNOWN_QUERY_MESSAGE = (
    "I'm sorry, I didn't quite catch that. As your medicine locator assistant, I can help you search for medications, "
    "explain inventory availability levels, or explain how MediLocate works. "
    "Which of these can I help you with?"
)

UNKNOWN_SUGGESTIONS = [
    "Find a medicine",
    "How does MediLocate work?",
    "What does low stock mean?",
]

MEDICINE_CLARIFICATION_MESSAGE = (
    "Which medicine or formulation are you looking for? "
    "You can tell me the brand name (e.g., 'Crocin', 'Dolo 650') or generic chemical name (e.g., 'Paracetamol 500mg', 'Amoxicillin')."
)

MEDICINE_CLARIFICATION_SUGGESTIONS = [
    "Paracetamol 500mg",
    "Amoxicillin 500mg",
    "Cetirizine 10mg",
]


import html


RECOMMENDATION_SAFETY_WARNING = (
    "Medical Safety Warning: These are informational catalogue options only and NOT a medical prescription. "
    "Consult a qualified doctor or registered pharmacist before taking any medicine — especially for Strong (High Strength) medicines or children."
)

SYMPTOM_CLARIFYING_QUESTIONS = (
    "Quick safety check (age group — child vs. adult, allergies, existing conditions, or whether pregnant): "
    "share any of these if relevant so I can highlight extra precautions."
)


def _format_strength_rating_label(level: Optional[str]) -> str:
    clean = str(level or "Medium").strip().lower()
    if clean == "low":
        return "Weak (Low Strength)"
    if clean == "high":
        return "Strong (High Strength)"
    return "Medium Strength"


def format_medicine_search_response(
    query: str,
    matches: List[Dict[str, Any]],
) -> str:
    """
    Format medicine search matches into a friendly bulleted list with
    dosage, strength rating, usage, alternatives, and precautions.
    Safely decodes any HTML/hex entities at presentation boundary.
    """
    clean_query = html.unescape(query)
    lines = [f"I found {len(matches)} matching medicine(s) for '{clean_query}':\n"]
    for idx, item in enumerate(matches, start=1):
        med = item.get("medicine") or {}
        raw_brand = med.get("brand_name") or "Unknown Brand"
        raw_generic = med.get("generic_name") or "Unknown Generic"
        raw_strength = med.get("strength") or ""
        raw_form = item.get("dosage_form") or med.get("dosage_form") or ""

        brand = html.unescape(str(raw_brand))
        generic = html.unescape(str(raw_generic))
        strength = html.unescape(str(raw_strength))
        form = html.unescape(str(raw_form))
        strength_rating = item.get("strength_rating") or _format_strength_rating_label(
            item.get("strength_level") or med.get("strength_level")
        )
        dosage_info = html.unescape(str(item.get("dosage_info") or med.get("dosage_instructions") or "")).strip()
        usage_info = html.unescape(str(item.get("usage_instructions") or med.get("usage_instructions") or "")).strip()
        side_effects = html.unescape(str(item.get("side_effects_precautions") or med.get("side_effects_precautions") or "")).strip()

        details = f"{strength} {form}".strip()
        details_str = f" - {details}" if details else ""
        lines.append(f"{idx}. {brand} ({generic}){details_str} | Strength Rating: {strength_rating}")
        if dosage_info and dosage_info != strength:
            lines.append(f"   • Dosage: {dosage_info}")
        if usage_info:
            lines.append(f"   • Usage: {usage_info}")
        if side_effects:
            lines.append(f"   • Side Effects & Precautions: {side_effects}")

    lines.append(f"\n{RECOMMENDATION_SAFETY_WARNING}")
    lines.append("Note: Stock availability at local pharmacies will be displayed when searching nearby locations.")
    return "\n".join(lines)


def format_symptom_recommendation_response(
    symptom_query: str,
    matches: List[Dict[str, Any]],
    patient_context: Optional[str] = None,
) -> str:
    """
    Format symptom/diagnosis-to-medicine informational options across all dosage forms
    with exact dosage, Weak/Medium/Strong rating, usage, alternatives, and precautions.
    """
    clean_symptom = html.unescape(symptom_query).strip()
    forms_seen = []
    for item in matches:
        form = html.unescape(str(item.get("dosage_form") or (item.get("medicine") or {}).get("dosage_form") or "")).strip()
        if form and form not in forms_seen:
            forms_seen.append(form)

    forms_summary = f" across {', '.join(forms_seen)}" if forms_seen else ""
    lines = [
        f"Here are {len(matches)} catalogued medicine option(s){forms_summary} for '{clean_symptom}':\n"
    ]

    for idx, item in enumerate(matches, start=1):
        med = item.get("medicine") or {}
        med_name = html.unescape(str(item.get("medicine_name") or med.get("brand_name") or med.get("generic_name") or "Medicine"))
        form = html.unescape(str(item.get("dosage_form") or med.get("dosage_form") or ""))
        strength_rating = html.unescape(str(
            item.get("strength_rating") or _format_strength_rating_label(item.get("strength_level") or med.get("strength_level"))
        ))
        dosage_info = html.unescape(str(item.get("dosage_info") or med.get("strength") or "")).strip()
        usage_info = html.unescape(str(item.get("usage_instructions") or med.get("usage_instructions") or "")).strip()
        side_effects = html.unescape(str(item.get("side_effects_precautions") or med.get("side_effects_precautions") or "")).strip()
        alternatives = item.get("alternatives") or []

        lines.append(f"{idx}. {med_name} ({form}) — {strength_rating}")
        if dosage_info:
            lines.append(f"   • Dosage: {dosage_info}")
        if usage_info:
            lines.append(f"   • Usage: {usage_info}")
        if alternatives:
            alt_names = ", ".join(
                f"{alt['medicine_name']} [{alt['dosage_form']}]" if isinstance(alt, dict) else str(alt)
                for alt in alternatives[:3]
            )
            lines.append(f"   • Alternatives: {alt_names}")
        if side_effects:
            lines.append(f"   • Side Effects & Precautions: {side_effects}")

    if patient_context:
        lower_ctx = patient_context.lower()
        lines.append("")
        if "child" in lower_ctx or "pediatric" in lower_ctx:
            lines.append(
                "Pediatric Safety Note: Children require weight-based dosing from a pediatrician. "
                "Do NOT give adult tablets or Strong (High Strength) medicines to children without a doctor's confirmation."
            )
        elif "pregnant" in lower_ctx or "condition" in lower_ctx or "allerg" in lower_ctx:
            lines.append(
                "Special Precautions Note: Because of pregnancy, allergies, or existing medical conditions, "
                "please verify every active ingredient and warning with your doctor or pharmacist before use."
            )
        else:
            lines.append(
                "Adult Context Noted: Please still confirm exact dose, duration, and interactions with a pharmacist."
            )
    else:
        lines.append(f"\n{SYMPTOM_CLARIFYING_QUESTIONS}")

    lines.append(f"\n{RECOMMENDATION_SAFETY_WARNING}")
    return "\n".join(lines)


def format_pharmacy_search_response(
    results: List[Dict[str, Any]],
    medicine_name: Optional[str] = None,
    has_location: bool = False,
) -> str:
    """
    Format pharmacy inventory search results into conversational response text.
    Respects location privacy rules (no distance claims if location not provided)
    and clearly flags simulated demo data.
    """
    if not results:
        target = f" for '{html.unescape(medicine_name)}'" if medicine_name else ""
        return f"No matching pharmacies found in the directory{target}."

    if medicine_name:
        pharmacy_plural = "pharmacies" if len(results) != 1 else "pharmacy"
        clean_name = html.unescape(medicine_name)
        header = (
            f"I found {len(results)} verified {pharmacy_plural} with inventory records for '{clean_name}'. "
            "Availability varies by pharmacy; please note the stock status shown for each listing.\n"
        )
    else:
        pharmacy_plural = "pharmacies" if len(results) != 1 else "pharmacy"
        header = (
            f"I found {len(results)} verified {pharmacy_plural} in the directory. "
            "Availability varies by pharmacy; please note the stock status shown for each listing.\n"
        )
    lines = [header]

    has_any_demo = False

    for idx, item in enumerate(results, start=1):
        # Extract pharmacy details
        pharmacy = item.get("pharmacy") or item
        raw_p_name = pharmacy.get("name") or "Unknown Pharmacy"
        p_name = html.unescape(str(raw_p_name))
        area = html.unescape(str(pharmacy.get("area") or "")).strip()
        city = html.unescape(str(pharmacy.get("city") or "")).strip()
        loc_str = f" ({area}, {city})" if area and city else f" ({area or city})" if (area or city) else ""

        is_demo = item.get("is_demo") or pharmacy.get("is_demo")
        if is_demo:
            has_any_demo = True

        line_header = f"{idx}. {p_name}{loc_str}"
        lines.append(line_header)

        # Pharmacy / Medicine Discount
        raw_discount = item.get("discount_percentage")
        if raw_discount is None:
            raw_discount = pharmacy.get("discount_percentage")
        disc_val = 0.0
        if raw_discount is not None:
            try:
                disc_val = float(raw_discount)
            except (ValueError, TypeError):
                disc_val = 0.0
        disc_label = f"{int(disc_val)}" if disc_val.is_integer() else f"{disc_val:.2f}".rstrip("0").rstrip(".")
        if disc_val > 0:
            lines.append(f"   • Discount: {disc_label}% OFF on Medicines")

        # Inventory stock status
        stock_status = item.get("stock_status") or item.get("stock_state")
        stock_label = item.get("stock_status_label") or item.get("stock_label")
        qty = item.get("quantity")
        if stock_status or stock_label:
            label = stock_label or stock_status
            if stock_status == "OUT_OF_STOCK" or (qty is not None and qty == 0):
                qty_desc = " (0 available)"
            elif stock_status == "UNKNOWN" or qty is None:
                qty_desc = " (count unconfirmed)"
            elif stock_status == "LOW_STOCK":
                qty_desc = f" ({qty} left in stock)"
            else:
                qty_desc = f" ({qty} in stock)" if qty is not None else ""
            lines.append(f"   • Stock: {label}{qty_desc}")

        # Price
        discounted_price = item.get("discounted_price")
        original_price = item.get("original_price")
        price = item.get("price")
        if disc_val > 0 and discounted_price is not None and original_price is not None:
            try:
                lines.append(
                    f"   • Price: ₹{float(discounted_price):.2f} (MRP ₹{float(original_price):.2f} — {disc_label}% OFF)"
                )
            except (ValueError, TypeError):
                lines.append(f"   • Price: ₹{discounted_price}")
        elif price is not None:
            try:
                lines.append(f"   • Price: ₹{float(price):.2f}")
            except (ValueError, TypeError):
                lines.append(f"   • Price: ₹{price}")

        # Distance (ONLY if has_location and distance_km is not None)
        dist_km = item.get("distance_km")
        if has_location and dist_km is not None:
            try:
                lines.append(f"   • Distance: ~{float(dist_km):.1f} km away")
            except (ValueError, TypeError):
                lines.append(f"   • Distance: ~{dist_km} km away")

    # Footers
    if not has_location:
        lines.append("\nNote: Device location was not shared; pharmacies are listed without proximity distance ordering.")

    if has_any_demo:
        lines.append("Demonstration Notice: Displayed pharmacies and inventory records are simulated demo data.")

    return "\n".join(lines)
