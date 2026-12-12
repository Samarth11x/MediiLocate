"""
Medicine formulary models for MediLocate AI.
"""

import html
import json
from django.db import models
from django.core.exceptions import ValidationError


class DosageForm(models.TextChoices):
    TABLET = 'Tablet', 'Tablet'
    CAPSULE = 'Capsule', 'Capsule'
    SYRUP = 'Syrup', 'Syrup'
    SUSPENSION = 'Suspension', 'Suspension'
    CREAM = 'Cream', 'Cream'
    OINTMENT = 'Ointment', 'Ointment'
    GEL = 'Gel', 'Gel'
    DROPS = 'Drops', 'Drops'
    INHALER = 'Inhaler', 'Inhaler'
    INJECTION = 'Injection', 'Injection'
    POWDER = 'Powder', 'Powder'
    SPRAY = 'Spray', 'Spray'


class StrengthLevel(models.TextChoices):
    LOW = 'Low', 'Low'
    MEDIUM = 'Medium', 'Medium'
    HIGH = 'High', 'High'


DOSAGE_FORM_ALIASES = {
    'tablet': DosageForm.TABLET,
    'tablets': DosageForm.TABLET,
    'tab': DosageForm.TABLET,
    'tabs': DosageForm.TABLET,
    'capsule': DosageForm.CAPSULE,
    'capsules': DosageForm.CAPSULE,
    'cap': DosageForm.CAPSULE,
    'caps': DosageForm.CAPSULE,
    'syrup': DosageForm.SYRUP,
    'syrups': DosageForm.SYRUP,
    'suspension': DosageForm.SUSPENSION,
    'suspensions': DosageForm.SUSPENSION,
    'cream': DosageForm.CREAM,
    'creams': DosageForm.CREAM,
    'ointment': DosageForm.OINTMENT,
    'ointments': DosageForm.OINTMENT,
    'gel': DosageForm.GEL,
    'gels': DosageForm.GEL,
    'drop': DosageForm.DROPS,
    'drops': DosageForm.DROPS,
    'eye drops': DosageForm.DROPS,
    'ear drops': DosageForm.DROPS,
    'nasal drops': DosageForm.DROPS,
    'inhaler': DosageForm.INHALER,
    'inhalers': DosageForm.INHALER,
    'injection': DosageForm.INJECTION,
    'injections': DosageForm.INJECTION,
    'injectable': DosageForm.INJECTION,
    'powder': DosageForm.POWDER,
    'powders': DosageForm.POWDER,
    'sachet': DosageForm.POWDER,
    'spray': DosageForm.SPRAY,
    'sprays': DosageForm.SPRAY,
    'nasal spray': DosageForm.SPRAY,
}

STRENGTH_LEVEL_ALIASES = {
    'low': StrengthLevel.LOW,
    'medium': StrengthLevel.MEDIUM,
    'med': StrengthLevel.MEDIUM,
    'moderate': StrengthLevel.MEDIUM,
    'high': StrengthLevel.HIGH,
}


def normalize_dosage_form(value, default=None):
    """Normalize a dosage form string to a canonical DosageForm value."""
    if value is None or (isinstance(value, str) and not value.strip()):
        if default is not None:
            return default
        raise ValueError("Dosage form is required.")
    cleaned = html.unescape(str(value)).strip().lower()
    canonical = DOSAGE_FORM_ALIASES.get(cleaned)
    if not canonical:
        allowed = ", ".join(choice.value for choice in DosageForm)
        raise ValueError(f"Invalid dosage form '{value}'. Supported forms: {allowed}.")
    return canonical.value


def normalize_strength_level(value, default=StrengthLevel.MEDIUM):
    """Normalize a strength level string to Low, Medium, or High."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default.value if isinstance(default, StrengthLevel) else default
    cleaned = html.unescape(str(value)).strip().lower()
    canonical = STRENGTH_LEVEL_ALIASES.get(cleaned)
    if not canonical:
        allowed = ", ".join(choice.value for choice in StrengthLevel)
        raise ValueError(f"Invalid strength level '{value}'. Allowed values: {allowed}.")
    return canonical.value


def parse_tag_list(value):
    """Parse a list, JSON list string, or comma/semicolon-separated string into clean tags."""
    if value is None or value == '':
        return []
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith('['):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    value = parsed
                else:
                    value = [stripped]
            except json.JSONDecodeError:
                value = [part.strip() for part in stripped.replace(';', ',').split(',')]
        else:
            value = [part.strip() for part in stripped.replace(';', ',').split(',')]
    elif isinstance(value, (tuple, set)):
        value = list(value)
    elif not isinstance(value, list):
        raise ValueError("Tags must be a list or comma-separated text.")

    seen = set()
    cleaned_tags = []
    for item in value:
        tag = html.unescape(str(item)).strip()
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            cleaned_tags.append(tag)
    return cleaned_tags


class Medicine(models.Model):
    """
    Standardized pharmaceutical medicine identity.
    Keeps compound/strength identity decoupled from pharmacy-specific inventory.
    """
    generic_name = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name="Generic / Chemical Name",
        help_text="Active pharmaceutical ingredient (e.g. Paracetamol, Amoxicillin)",
    )
    brand_name = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        db_index=True,
        verbose_name="Brand / Trade Name",
        help_text="Commercial trade name if applicable (e.g. Crocin, Augmentin)",
    )
    strength = models.CharField(
        max_length=100,
        verbose_name="Strength",
        help_text="Unit strength or concentration (e.g. 500mg, 250mg/5ml)",
    )
    strength_level = models.CharField(
        max_length=20,
        choices=StrengthLevel.choices,
        default=StrengthLevel.MEDIUM,
        db_index=True,
        verbose_name="Strength Level",
        help_text="Relative potency classification (Low, Medium, High)",
    )
    dosage_form = models.CharField(
        max_length=100,
        choices=DosageForm.choices,
        verbose_name="Dosage Form",
        help_text="Physical formulation (Tablet, Capsule, Syrup, Suspension, Cream, Ointment, Gel, Drops, Inhaler, Injection, Powder, Spray)",
    )
    pack_size = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        verbose_name="Pack Size",
        help_text="Standard packaging unit (e.g. Strip of 10, Bottle of 100ml)",
    )
    dosage_instructions = models.TextField(
        blank=True,
        default='',
        verbose_name="Dosage Instructions",
        help_text="Standard adult dosage guidance",
    )
    usage_instructions = models.TextField(
        blank=True,
        default='',
        verbose_name="Usage Instructions",
        help_text="How to take or apply (e.g. after food, apply thin layer twice daily, shake well)",
    )
    side_effects_precautions = models.TextField(
        blank=True,
        default='',
        verbose_name="Side Effects & Precautions",
        help_text="Possible side effects and safety warnings",
    )
    symptom_tags = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Symptom Tags",
        help_text="List of symptoms or conditions (e.g. cold, fever, skin rash, acidity)",
    )
    search_aliases = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Search Aliases / Synonyms",
        help_text="Alternate spellings, common typos, or synonyms used for fuzzy search indexing",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Medicine"
        verbose_name_plural = "Medicines"
        ordering = ['generic_name', 'brand_name', 'strength']
        indexes = [
            models.Index(fields=['generic_name', 'strength']),
            models.Index(fields=['brand_name']),
        ]

    def clean_fields(self, exclude=None):
        if self.dosage_form:
            try:
                self.dosage_form = normalize_dosage_form(self.dosage_form)
            except ValueError:
                pass  # Let Django choice validation raise ValidationError
        if self.strength_level:
            try:
                self.strength_level = normalize_strength_level(self.strength_level)
            except ValueError:
                pass
        super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        if self.generic_name:
            self.generic_name = html.unescape(self.generic_name)
        if self.brand_name:
            self.brand_name = html.unescape(self.brand_name)
        if self.strength:
            self.strength = html.unescape(self.strength)
        if self.dosage_form:
            try:
                self.dosage_form = normalize_dosage_form(self.dosage_form)
            except ValueError as exc:
                raise ValidationError({'dosage_form': str(exc)})
        if self.strength_level:
            try:
                self.strength_level = normalize_strength_level(self.strength_level)
            except ValueError as exc:
                raise ValidationError({'strength_level': str(exc)})
        else:
            self.strength_level = StrengthLevel.MEDIUM

        self.dosage_instructions = html.unescape(self.dosage_instructions) if self.dosage_instructions else ''
        self.usage_instructions = html.unescape(self.usage_instructions) if self.usage_instructions else ''
        self.side_effects_precautions = html.unescape(self.side_effects_precautions) if self.side_effects_precautions else ''
        try:
            self.symptom_tags = parse_tag_list(self.symptom_tags)
        except ValueError as exc:
            raise ValidationError({'symptom_tags': str(exc)})

    def __str__(self):
        b_name = html.unescape(self.brand_name) if self.brand_name else None
        g_name = html.unescape(self.generic_name) if self.generic_name else ""
        s_val = html.unescape(self.strength) if self.strength else ""
        d_val = html.unescape(self.dosage_form) if self.dosage_form else ""
        brand_part = f"{b_name} (" if b_name else ""
        closing = ")" if b_name else ""
        return f"{brand_part}{g_name}{closing} {s_val} {d_val}".strip()
