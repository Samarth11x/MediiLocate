"""
Medicine search tool adapter for MediBot.

Reuses Core Intelligence normalization and matching algorithms to perform
medicine discovery and symptom-to-medicine recommendations across all dosage
forms without duplicating logic or directly accessing the database.
"""

from __future__ import annotations

import html
import re
from typing import Any, Callable, Dict, List, Optional, Set
from core_intelligence.search_engine.matching import search_medicines
from core_intelligence.search_engine.normalization import (
    DOSAGE_FORM_MAPPINGS,
    extract_strength_and_form,
    normalize_query,
    normalize_strength,
    normalize_text,
)
from medibot.tools.interfaces import ToolResult

_SYMPTOM_FILLER_WORDS: Set[str] = {
    "i", "am", "was", "have", "having", "got", "ive", "diagnosed", "suffering",
    "from", "experiencing", "symptom", "symptoms", "of", "for", "medicine",
    "medicines", "medication", "medications", "treatment", "remedy", "cure",
    "drug", "drugs", "option", "options", "relief", "help", "with", "and",
    "or", "the", "a", "an", "my", "mild", "moderate", "feel", "feeling",
    "get", "need", "want", "find", "search", "show", "check", "any", "what",
    "to", "take", "use",
}


def format_strength_rating(strength_level: Optional[str]) -> str:
    level = str(strength_level or "Medium").strip().lower()
    if level == "low":
        return "Weak (Low Strength)"
    if level == "high":
        return "Strong (High Strength)"
    return "Medium Strength"


def _format_medicine_name(med: Dict[str, Any]) -> str:
    brand = html.unescape(str(med.get("brand_name") or "")).strip()
    generic = html.unescape(str(med.get("generic_name") or "")).strip()
    if brand and generic:
        return f"{brand} ({generic})"
    return generic or brand or "Unknown Medicine"


def _format_dosage_info(med: Dict[str, Any]) -> str:
    strength = html.unescape(str(med.get("strength") or "")).strip()
    instructions = html.unescape(str(med.get("dosage_instructions") or "")).strip()
    if strength and instructions:
        return f"{strength} — {instructions}"
    return instructions or strength or "Consult pharmacist or label for dosage details"


def _find_alternatives(
    target_med: Dict[str, Any],
    catalogue: List[Dict[str, Any]],
    max_items: int = 5,
) -> List[Dict[str, Any]]:
    target_id = target_med.get("id")
    target_generic = normalize_text(target_med.get("generic_name") or "")
    target_tags = {
        normalize_text(t)
        for t in (target_med.get("symptom_tags") or [])
        if normalize_text(t)
    }

    scored_alts: List[tuple[int, Dict[str, Any]]] = []
    for cand in catalogue:
        if not isinstance(cand, dict):
            continue
        if target_id is not None and cand.get("id") == target_id:
            continue

        cand_generic = normalize_text(cand.get("generic_name") or "")
        cand_tags = {
            normalize_text(t)
            for t in (cand.get("symptom_tags") or [])
            if normalize_text(t)
        }

        same_generic = bool(target_generic and cand_generic and cand_generic == target_generic)
        shared_tags = target_tags.intersection(cand_tags)

        if same_generic or shared_tags:
            priority = (10 if same_generic else 0) + len(shared_tags)
            scored_alts.append((
                priority,
                {
                    "id": cand.get("id"),
                    "medicine_name": _format_medicine_name(cand),
                    "dosage_form": html.unescape(str(cand.get("dosage_form") or "")).strip(),
                    "strength": html.unescape(str(cand.get("strength") or "")).strip(),
                    "strength_level": cand.get("strength_level") or "Medium",
                },
            ))

    scored_alts.sort(key=lambda pair: (-pair[0], pair[1]["medicine_name"].lower()))
    return [alt for _, alt in scored_alts[:max_items]]


def _enrich_match_item(
    item: Dict[str, Any],
    catalogue: List[Dict[str, Any]],
) -> Dict[str, Any]:
    med = dict(item.get("medicine") or {})
    dosage_form = html.unescape(str(med.get("dosage_form") or "")).strip()
    strength_level = med.get("strength_level") or "Medium"
    usage_instructions = html.unescape(str(med.get("usage_instructions") or "")).strip()
    side_effects = html.unescape(str(med.get("side_effects_precautions") or "")).strip()
    symptom_tags = [html.unescape(str(t)).strip() for t in (med.get("symptom_tags") or []) if str(t).strip()]

    enriched = dict(item)
    enriched["medicine"] = {
        **med,
        "strength_level": strength_level,
        "dosage_instructions": html.unescape(str(med.get("dosage_instructions") or "")).strip(),
        "usage_instructions": usage_instructions,
        "side_effects_precautions": side_effects,
        "symptom_tags": symptom_tags,
    }
    enriched["medicine_name"] = _format_medicine_name(med)
    enriched["dosage_form"] = dosage_form
    enriched["strength_level"] = strength_level
    enriched["strength_rating"] = format_strength_rating(strength_level)
    enriched["dosage_info"] = _format_dosage_info(med)
    enriched["usage_instructions"] = usage_instructions
    enriched["side_effects_precautions"] = side_effects
    enriched["symptom_tags"] = symptom_tags
    enriched["alternatives"] = _find_alternatives(med, catalogue)
    return enriched


def _extract_symptom_phrases(query: str) -> tuple[str, List[str]]:
    normalized = normalize_text(query)
    raw_tokens = [tok for tok in normalized.split() if tok not in _SYMPTOM_FILLER_WORDS]
    # Remove explicit dosage form words from symptom tokens if present
    filtered_tokens = [tok for tok in raw_tokens if tok not in DOSAGE_FORM_MAPPINGS]
    phrase = " ".join(filtered_tokens) if filtered_tokens else " ".join(raw_tokens)
    return phrase.strip(), filtered_tokens


def _match_by_symptom_tags(
    query: str,
    catalogue: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    symptom_phrase, symptom_tokens = _extract_symptom_phrases(query)
    if not symptom_phrase and not symptom_tokens:
        return []

    explicit_strength, explicit_form = extract_strength_and_form(normalize_query(query))
    results: List[Dict[str, Any]] = []

    for med in catalogue:
        if not isinstance(med, dict):
            continue

        norm_strength = normalize_strength(med.get("strength") or "")
        norm_form = normalize_text(med.get("dosage_form") or "")
        canonical_form = DOSAGE_FORM_MAPPINGS.get(norm_form, norm_form)

        if explicit_strength and norm_strength and explicit_strength != norm_strength:
            continue
        if explicit_form and canonical_form and explicit_form != canonical_form:
            continue

        tags = [normalize_text(t) for t in (med.get("symptom_tags") or []) if normalize_text(t)]
        if not tags:
            continue

        best_score = 0.0
        matched_tags: List[str] = []

        for raw_tag, norm_tag in zip(med.get("symptom_tags") or [], tags):
            if symptom_phrase and (symptom_phrase == norm_tag or norm_tag in symptom_phrase):
                score = 0.96
            elif symptom_phrase and symptom_phrase in norm_tag:
                score = 0.90
            else:
                tag_words = set(norm_tag.split())
                query_words = set(symptom_tokens)
                overlap = tag_words.intersection(query_words)
                if overlap:
                    score = 0.86 if len(overlap) == len(tag_words) else 0.82
                else:
                    score = 0.0

            if score > 0:
                matched_tags.append(str(raw_tag).strip())
                if score > best_score:
                    best_score = score

        if best_score > 0:
            results.append({
                "medicine": med,
                "match_score": round(best_score, 4),
                "match_type": "symptom_tag",
                "matched_fields": ["symptom_tags"],
                "explanation": f"Matched symptom tag(s): {', '.join(matched_tags)}",
            })

    return results


class MedicineSearchTool:
    """
    Adapter bridging MediBot to Core Intelligence search matching and symptom discovery.

    Accepts an injectable catalogue provider (a callable returning a list of dicts,
    or a static list). If no provider is available or the catalogue is empty,
    returns an explicit, honest 'unavailable' status without fabricating records.
    """

    def __init__(
        self,
        catalogue_provider: Optional[Callable[[], List[Dict[str, Any]]] | List[Dict[str, Any]]] = None,
    ) -> None:
        self._provider = catalogue_provider

    def _load_catalogue(self) -> tuple[Optional[List[Dict[str, Any]]], Optional[ToolResult]]:
        if self._provider is None:
            return None, ToolResult(
                status="unavailable",
                data=[],
                message="Medicine catalogue provider is not connected to MediBot.",
            )

        try:
            if callable(self._provider):
                catalogue = self._provider()
            else:
                catalogue = self._provider
        except Exception as exc:
            return None, ToolResult(
                status="error",
                data=[],
                message=f"Error accessing medicine catalogue: {str(exc)}",
            )

        if not catalogue:
            return None, ToolResult(
                status="unavailable",
                data=[],
                message="Medicine catalogue is currently unpopulated in this development environment.",
            )

        return list(catalogue), None

    def search(
        self,
        query: str,
        limit: Optional[int] = 8,
        include_symptoms: bool = True,
    ) -> ToolResult:
        """
        Execute medicine lookup against the provided catalogue using Core Intelligence
        and symptom-tag matching across all dosage forms.
        """
        if not query or not query.strip():
            return ToolResult(
                status="no_results",
                data=[],
                message="Please specify the medicine name or formulation to search.",
            )

        catalogue, err_result = self._load_catalogue()
        if err_result is not None or catalogue is None:
            return err_result  # type: ignore[return-value]

        # 1. Core Intelligence search matching (brand, generic, search_aliases, strength/form safeguards)
        core_matches = search_medicines(query=query, medicines=catalogue, limit=None)

        # 2. Symptom-tag matching across all dosage forms
        symptom_matches = _match_by_symptom_tags(query=query, catalogue=catalogue) if include_symptoms else []

        merged_by_id: Dict[Any, Dict[str, Any]] = {}
        for idx, match in enumerate(core_matches + symptom_matches):
            med = match.get("medicine") or {}
            key = med.get("id") if med.get("id") is not None else f"row-{idx}-{med.get('generic_name')}-{med.get('dosage_form')}"
            existing = merged_by_id.get(key)
            if existing is None or match["match_score"] > existing["match_score"]:
                merged_by_id[key] = match

        merged = list(merged_by_id.values())
        merged.sort(
            key=lambda r: (
                -r["match_score"],
                (r["medicine"].get("brand_name") or "").lower(),
                str(r["medicine"].get("id") or ""),
            )
        )

        if limit is not None and limit > 0:
            merged = merged[:limit]

        if not merged:
            return ToolResult(
                status="no_results",
                data=[],
                message=f"No medicines found matching '{query}'.",
            )

        enriched = [_enrich_match_item(m, catalogue) for m in merged]
        return ToolResult(
            status="success",
            data=enriched,
            message=f"Found {len(enriched)} matching medicine(s) for '{query}'.",
        )

    def search_by_symptom(self, symptom_query: str, limit: Optional[int] = 8) -> ToolResult:
        """
        Match medicines primarily by symptom_tags, search_aliases, generic/brand name
        across all dosage forms (Tablet, Syrup, Cream, Drops, etc.).
        """
        if not symptom_query or not symptom_query.strip():
            return ToolResult(
                status="no_results",
                data=[],
                message="Please describe the symptom or condition you want to look up.",
            )

        catalogue, err_result = self._load_catalogue()
        if err_result is not None or catalogue is None:
            return err_result  # type: ignore[return-value]

        symptom_matches = _match_by_symptom_tags(query=symptom_query, catalogue=catalogue)
        phrase, _ = _extract_symptom_phrases(symptom_query)
        alias_matches = search_medicines(
            query=phrase or symptom_query,
            medicines=catalogue,
            limit=None,
            fuzzy_threshold=0.82,
        )

        merged_by_id: Dict[Any, Dict[str, Any]] = {}
        for idx, match in enumerate(symptom_matches + alias_matches):
            med = match.get("medicine") or {}
            key = med.get("id") if med.get("id") is not None else f"sym-{idx}-{med.get('generic_name')}-{med.get('dosage_form')}"
            existing = merged_by_id.get(key)
            if existing is None or match["match_score"] > existing["match_score"]:
                merged_by_id[key] = match

        merged = list(merged_by_id.values())
        merged.sort(
            key=lambda r: (
                -r["match_score"],
                (r["medicine"].get("dosage_form") or "").lower(),
                (r["medicine"].get("brand_name") or "").lower(),
                str(r["medicine"].get("id") or ""),
            )
        )

        if limit is not None and limit > 0:
            merged = merged[:limit]

        if not merged:
            return ToolResult(
                status="no_results",
                data=[],
                message=f"No catalogued medicines matched the symptom '{symptom_query}'.",
            )

        enriched = [_enrich_match_item(m, catalogue) for m in merged]
        return ToolResult(
            status="success",
            data=enriched,
            message=f"Found {len(enriched)} informational catalogue option(s) related to '{symptom_query}'.",
        )
