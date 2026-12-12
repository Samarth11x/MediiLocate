"""
Pharmacist portal endpoints for MediLocate AI.
Strictly isolates pharmacist operations to their own pharmacy.
Supports single-item updates, bulk Excel/CSV inventory imports, and pharmacy establishment setup.
"""

from decimal import Decimal, InvalidOperation
from django.http import HttpResponse
from rest_framework import status, serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.renderers import BaseRenderer, JSONRenderer

from apps.accounts.permissions import IsPharmacistRole, IsVerifiedPharmacist, IsPharmacyRecordOwner
from apps.accounts.models import AuditLog
from apps.accounts.views import get_client_ip
from apps.pharmacies.models import Pharmacy, VerificationStatus
from apps.pharmacies.spreadsheet import (
    MAX_UPLOAD_BYTES,
    parse_csv_bytes,
    parse_xlsx_bytes,
    build_template_csv_bytes,
    build_template_xlsx_bytes,
)
from apps.inventory.models import Inventory
from apps.medicines.models import (
    Medicine,
    DosageForm,
    StrengthLevel,
    normalize_dosage_form,
    normalize_strength_level,
    parse_tag_list,
)


def _parse_discount_percentage(raw_val, *, allow_none=True, default=None):
    """Parse and validate a discount percentage in the inclusive range [0, 90]."""
    if raw_val is None:
        return None if allow_none else default
    if isinstance(raw_val, bool):
        raise ValueError("discount_percentage must be a valid number between 0 and 90.")
    raw_str = str(raw_val).strip()
    if raw_str.endswith('%'):
        raw_str = raw_str[:-1].strip()
    if raw_str == '':
        return None if allow_none else default
    try:
        val = Decimal(raw_str)
    except InvalidOperation as exc:
        raise ValueError("discount_percentage must be a valid number between 0 and 90.") from exc
    if val < Decimal('0.00') or val > Decimal('90.00'):
        raise ValueError("discount_percentage must be between 0 and 90.")
    return val.quantize(Decimal('0.01'))


class PharmacistPharmacySerializer(serializers.ModelSerializer):
    class Meta:
        model = Pharmacy
        fields = [
            'id',
            'name',
            'address',
            'area',
            'city',
            'pin_code',
            'contact_number',
            'license_number',
            'discount_percentage',
            'verification_status',
            'rejection_reason',
            'opening_hours',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'verification_status',
            'rejection_reason',
            'created_at',
            'updated_at',
        ]


class PharmacistInventorySerializer(serializers.ModelSerializer):
    medicine_details = serializers.SerializerMethodField()
    availability_status = serializers.SerializerMethodField()
    availability_label = serializers.SerializerMethodField()
    discount_percentage = serializers.SerializerMethodField()
    discount_override = serializers.SerializerMethodField()
    pharmacy_discount_percentage = serializers.SerializerMethodField()
    original_price = serializers.SerializerMethodField()
    discounted_price = serializers.SerializerMethodField()

    class Meta:
        model = Inventory
        fields = [
            'id',
            'pharmacy',
            'medicine',
            'medicine_details',
            'quantity',
            'price',
            'original_price',
            'discounted_price',
            'discount_percentage',
            'discount_override',
            'pharmacy_discount_percentage',
            'availability_status',
            'availability_label',
            'last_updated',
        ]
        read_only_fields = ['id', 'pharmacy', 'last_updated']

    def get_medicine_details(self, obj):
        med = obj.medicine
        return {
            'id': med.id,
            'generic_name': med.generic_name,
            'brand_name': med.brand_name,
            'strength': med.strength,
            'strength_level': med.strength_level,
            'dosage_form': med.dosage_form,
            'pack_size': med.pack_size,
            'dosage_instructions': med.dosage_instructions,
            'usage_instructions': med.usage_instructions,
            'side_effects_precautions': med.side_effects_precautions,
            'symptom_tags': med.symptom_tags or [],
            'display_name': str(med),
        }

    def get_availability_status(self, obj):
        status_key, _ = obj.get_availability_status()
        return status_key

    def get_availability_label(self, obj):
        _, label = obj.get_availability_status()
        return label

    def get_discount_percentage(self, obj):
        return float(obj.effective_discount_percentage)

    def get_discount_override(self, obj):
        return float(obj.discount_percentage) if obj.discount_percentage is not None else None

    def get_pharmacy_discount_percentage(self, obj):
        return float(obj.pharmacy.discount_percentage) if obj.pharmacy_id else 0.0

    def get_original_price(self, obj):
        return f"{obj.price:.2f}" if obj.price is not None else None

    def get_discounted_price(self, obj):
        dp = obj.discounted_price
        return f"{dp:.2f}" if dp is not None else None


class PharmacistPharmacyView(APIView):
    """
    Get, create, or update the pharmacist's own pharmacy details.
    """
    permission_classes = [IsPharmacistRole]

    def get(self, request):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy:
            return Response({
                'pharmacy': None,
                'message': 'No pharmacy establishment registered for this account.',
            }, status=status.HTTP_200_OK)
        serializer = PharmacistPharmacySerializer(pharmacy)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        """Register or add a pharmacy establishment for this pharmacist."""
        name = request.data.get('name', '').strip() or f"{request.user.username}'s Pharmacy"
        license_number = request.data.get('license_number', '').strip() or "DL-DEMO-001"
        address = request.data.get('address', '').strip() or "Central Market Road"
        area = request.data.get('area', '').strip() or "Indiranagar"
        city = request.data.get('city', '').strip() or "Bengaluru"
        pin_code = request.data.get('pin_code', '').strip() or "560038"
        contact_number = request.data.get('contact_number', '').strip() or ""
        opening_hours = request.data.get('opening_hours') or {"mon_sat": "09:00 - 21:00"}

        has_discount = 'discount_percentage' in request.data
        parsed_discount = Decimal('0.00')
        if has_discount:
            try:
                parsed_discount = _parse_discount_percentage(
                    request.data.get('discount_percentage'),
                    allow_none=False,
                    default=Decimal('0.00'),
                )
            except ValueError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        pharmacy = request.user.pharmacies.first()
        if not pharmacy:
            pharmacy = Pharmacy.objects.create(
                name=name,
                owner=request.user,
                license_number=license_number,
                address=address,
                area=area,
                city=city,
                pin_code=pin_code,
                contact_number=contact_number,
                opening_hours=opening_hours,
                discount_percentage=parsed_discount,
                verification_status=VerificationStatus.PENDING,
                is_demo=True,
            )
        else:
            pharmacy.name = name
            pharmacy.license_number = license_number
            pharmacy.address = address
            pharmacy.area = area
            pharmacy.city = city
            pharmacy.pin_code = pin_code
            pharmacy.contact_number = contact_number
            pharmacy.opening_hours = opening_hours
            if has_discount:
                pharmacy.discount_percentage = parsed_discount
            if pharmacy.verification_status == VerificationStatus.REJECTED:
                pharmacy.verification_status = VerificationStatus.PENDING
                pharmacy.rejection_reason = None
            pharmacy.save()

        AuditLog.objects.create(
            actor=request.user,
            action='PHARMACY_REGISTERED',
            target_type='Pharmacy',
            target_id=str(pharmacy.id),
            metadata={
                'name': pharmacy.name,
                'license': pharmacy.license_number,
                'verification_status': pharmacy.verification_status,
            },
            ip_address=get_client_ip(request),
        )

        serializer = PharmacistPharmacySerializer(pharmacy)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def patch(self, request):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy:
            return Response(
                {'error': 'No pharmacy associated with this pharmacist account.'},
                status=status.HTTP_404_NOT_FOUND
            )

        serializer = PharmacistPharmacySerializer(pharmacy, data=request.data, partial=True)
        if serializer.is_valid():
            was_rejected = pharmacy.verification_status == VerificationStatus.REJECTED
            pharmacy = serializer.save()
            if was_rejected:
                pharmacy.verification_status = VerificationStatus.PENDING
                pharmacy.rejection_reason = None
                pharmacy.save(update_fields=['verification_status', 'rejection_reason', 'updated_at'])
            return Response(PharmacistPharmacySerializer(pharmacy).data, status=status.HTTP_200_OK)
        return Response({'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)


class PharmacistInventoryListView(APIView):
    """
    List or add inventory for the pharmacist's own pharmacy.
    """
    permission_classes = [IsPharmacistRole]

    def get(self, request):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy:
            return Response({
                'pharmacy_status': 'UNREGISTERED',
                'is_verified': False,
                'rejection_reason': None,
                'inventory': [],
            }, status=status.HTTP_200_OK)

        items = Inventory.objects.filter(pharmacy=pharmacy).select_related('medicine').order_by('medicine__generic_name')
        serializer = PharmacistInventorySerializer(items, many=True)
        return Response({
            'pharmacy_status': pharmacy.verification_status,
            'is_verified': pharmacy.verification_status == VerificationStatus.VERIFIED,
            'rejection_reason': pharmacy.rejection_reason,
            'inventory': serializer.data,
        }, status=status.HTTP_200_OK)

    def post(self, request):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy:
            return Response({
                'error': 'No registered pharmacy establishment found for this account. Please register your pharmacy first.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if pharmacy.verification_status != VerificationStatus.VERIFIED:
            return Response({
                'error': 'Your pharmacy establishment is pending verification. Inventory management is locked until an administrator approves your account.'
            }, status=status.HTTP_403_FORBIDDEN)

        medicine_id = request.data.get('medicine_id')
        quantity = request.data.get('quantity')
        price = request.data.get('price')

        if not medicine_id:
            return Response({'error': 'Medicine ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            medicine = Medicine.objects.get(pk=medicine_id)
        except Medicine.DoesNotExist:
            return Response({'error': 'Medicine not found in catalogue.'}, status=status.HTTP_404_NOT_FOUND)

        if quantity is not None:
            try:
                quantity = int(quantity)
                if quantity < 0:
                    return Response({'error': 'Quantity cannot be negative.'}, status=status.HTTP_400_BAD_REQUEST)
            except (ValueError, TypeError):
                return Response({'error': 'Quantity must be a valid non-negative integer.'}, status=status.HTTP_400_BAD_REQUEST)

        if price is not None:
            try:
                price = float(price)
                if price < 0:
                    return Response({'error': 'Price cannot be negative.'}, status=status.HTTP_400_BAD_REQUEST)
            except (ValueError, TypeError):
                return Response({'error': 'Price must be a valid number.'}, status=status.HTTP_400_BAD_REQUEST)

        inv_defaults = {
            'quantity': quantity,
            'price': price,
            'is_demo': False,
        }
        if 'discount_percentage' in request.data:
            try:
                inv_defaults['discount_percentage'] = _parse_discount_percentage(
                    request.data.get('discount_percentage'),
                    allow_none=True,
                )
            except ValueError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        inventory, created = Inventory.objects.update_or_create(
            pharmacy=pharmacy,
            medicine=medicine,
            defaults=inv_defaults,
        )

        AuditLog.objects.create(
            actor=request.user,
            action='INVENTORY_CREATED' if created else 'INVENTORY_UPDATED',
            target_type='Inventory',
            target_id=str(inventory.id),
            metadata={'medicine': str(medicine), 'quantity': quantity, 'price': price},
            ip_address=get_client_ip(request),
        )

        serializer = PharmacistInventorySerializer(inventory)
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class _CsvPassthroughRenderer(BaseRenderer):
    media_type = 'text/csv'
    format = 'csv'

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data


class _XlsxPassthroughRenderer(BaseRenderer):
    media_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    format = 'xlsx'

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data


class PharmacistInventoryTemplateView(APIView):
    """
    Download a sample CSV or Excel (.xlsx) inventory import template containing
    example rows for a Tablet, a Syrup, and a Cream.
    """
    permission_classes = [IsPharmacistRole]
    renderer_classes = [_CsvPassthroughRenderer, _XlsxPassthroughRenderer, JSONRenderer]

    def get(self, request):
        requested_format = (
            request.query_params.get('file_format')
            or request.query_params.get('format')
            or 'csv'
        ).strip().lower()

        if requested_format in ('xlsx', 'excel'):
            payload = build_template_xlsx_bytes()
            response = HttpResponse(
                payload,
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            )
            response['Content-Disposition'] = 'attachment; filename="medilocate_inventory_template.xlsx"'
            return response

        if requested_format == 'csv':
            payload = build_template_csv_bytes()
            response = HttpResponse(payload, content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = 'attachment; filename="medilocate_inventory_template.csv"'
            return response

        return Response(
            {'error': "Unsupported template format. Use 'csv' or 'xlsx'."},
            status=status.HTTP_400_BAD_REQUEST,
        )


def _extract_bulk_items_from_request(request):
    """Extract row dictionaries from an uploaded .csv/.xlsx file or JSON payload."""
    if request.FILES:
        uploaded_file = request.FILES.get('file') or next(iter(request.FILES.values()))
        filename = (uploaded_file.name or '').lower()
        if uploaded_file.size and uploaded_file.size > MAX_UPLOAD_BYTES:
            raise ValueError("Uploaded file exceeds the maximum allowed size of 5 MB.")

        raw_bytes = uploaded_file.read()
        if filename.endswith('.csv') or filename.endswith('.txt'):
            return parse_csv_bytes(raw_bytes)
        if filename.endswith('.xlsx'):
            return parse_xlsx_bytes(raw_bytes)
        raise ValueError("Unsupported file format. Please upload a .csv or .xlsx file.")

    items = request.data.get('items', [])
    if not isinstance(items, list):
        raise ValueError("Items array is required for bulk stock import.")
    return items


def _parse_non_negative_int(raw_val, field_name):
    if raw_val is None or str(raw_val).strip() == '':
        return 0
    if isinstance(raw_val, bool):
        raise ValueError(f"Invalid {field_name} value.")
    try:
        num = Decimal(str(raw_val).strip())
    except InvalidOperation as exc:
        raise ValueError(f"{field_name} must be a whole non-negative integer.") from exc
    if num != num.to_integral_value() or num < 0:
        raise ValueError(f"{field_name} must be a whole non-negative integer.")
    return int(num)


def _parse_non_negative_decimal(raw_val, field_name):
    if raw_val is None or str(raw_val).strip() == '':
        return Decimal('0.00')
    if isinstance(raw_val, bool):
        raise ValueError(f"Invalid {field_name} value.")
    try:
        val = Decimal(str(raw_val).strip())
    except InvalidOperation as exc:
        raise ValueError(f"{field_name} must be a valid non-negative number.") from exc
    if val < Decimal('0.00'):
        raise ValueError(f"{field_name} cannot be negative.")
    return val.quantize(Decimal('0.01'))


class PharmacistBulkInventoryView(APIView):
    """
    Bulk import stock from an Excel (.xlsx), CSV (.csv), or JSON payload.
    Upserts medicines into the catalogue and updates/creates the logged-in
    pharmacy's Inventory records, returning created, updated, and row-level errors.
    """
    permission_classes = [IsPharmacistRole]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy:
            return Response({
                'error': 'No registered pharmacy establishment found for this account. Please register your pharmacy first.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if pharmacy.verification_status != VerificationStatus.VERIFIED:
            return Response({
                'error': 'Your pharmacy establishment is pending verification. Bulk stock imports are locked until an administrator approves your account.'
            }, status=status.HTTP_403_FORBIDDEN)

        try:
            items = _extract_bulk_items_from_request(request)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if not items:
            return Response(
                {'error': 'No inventory rows found. Provide a non-empty .csv/.xlsx file or items array.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        created_count = 0
        updated_count = 0
        medicines_created = 0
        medicines_updated = 0
        row_errors = []

        for row_idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                row_errors.append({
                    'row': row_idx,
                    'generic_name': None,
                    'error': 'Row must be an object or structured spreadsheet row.',
                })
                continue

            raw_generic = (item.get('generic_name') or item.get('name') or item.get('medicine_name') or '').strip()
            if not raw_generic:
                row_errors.append({
                    'row': row_idx,
                    'generic_name': '',
                    'error': 'generic_name is required.',
                })
                continue

            try:
                brand_name = str(item.get('brand_name') or '').strip() or None
                strength = str(item.get('strength') or '500mg').strip() or '500mg'
                dosage_form = normalize_dosage_form(item.get('dosage_form'), default=DosageForm.TABLET.value)
                strength_level = normalize_strength_level(item.get('strength_level'), default=StrengthLevel.MEDIUM.value)
                pack_size = str(item.get('pack_size') or 'Strip of 10').strip() or 'Strip of 10'
                quantity = _parse_non_negative_int(item.get('quantity'), 'quantity')
                price = _parse_non_negative_decimal(item.get('price'), 'price')
                has_item_discount = 'discount_percentage' in item
                discount_override = (
                    _parse_discount_percentage(item.get('discount_percentage'), allow_none=True)
                    if has_item_discount else None
                )
                dosage_instructions = str(item.get('dosage_instructions') or '').strip()
                usage_instructions = str(item.get('usage_instructions') or '').strip()
                side_effects_precautions = str(item.get('side_effects_precautions') or '').strip()
                symptom_tags = parse_tag_list(item.get('symptom_tags'))
                explicit_aliases = parse_tag_list(item.get('search_aliases'))
            except ValueError as exc:
                row_errors.append({
                    'row': row_idx,
                    'generic_name': raw_generic,
                    'error': str(exc),
                })
                continue

            aliases = list(dict.fromkeys([raw_generic.lower()] + ([brand_name.lower()] if brand_name else []) + [a.lower() for a in explicit_aliases]))

            existing_med = Medicine.objects.filter(
                generic_name__iexact=raw_generic,
                strength__iexact=strength,
                dosage_form__iexact=dosage_form,
            ).first()

            if existing_med:
                med_changed = False
                if brand_name and existing_med.brand_name != brand_name:
                    existing_med.brand_name = brand_name
                    med_changed = True
                if item.get('pack_size') and existing_med.pack_size != pack_size:
                    existing_med.pack_size = pack_size
                    med_changed = True
                if item.get('strength_level') and existing_med.strength_level != strength_level:
                    existing_med.strength_level = strength_level
                    med_changed = True
                if dosage_instructions and existing_med.dosage_instructions != dosage_instructions:
                    existing_med.dosage_instructions = dosage_instructions
                    med_changed = True
                if usage_instructions and existing_med.usage_instructions != usage_instructions:
                    existing_med.usage_instructions = usage_instructions
                    med_changed = True
                if side_effects_precautions and existing_med.side_effects_precautions != side_effects_precautions:
                    existing_med.side_effects_precautions = side_effects_precautions
                    med_changed = True
                if symptom_tags:
                    merged_tags = parse_tag_list((existing_med.symptom_tags or []) + symptom_tags)
                    if merged_tags != (existing_med.symptom_tags or []):
                        existing_med.symptom_tags = merged_tags
                        med_changed = True
                if aliases:
                    merged_aliases = parse_tag_list((existing_med.search_aliases or []) + aliases)
                    if merged_aliases != (existing_med.search_aliases or []):
                        existing_med.search_aliases = merged_aliases
                        med_changed = True

                if med_changed:
                    existing_med.save()
                    medicines_updated += 1
                medicine = existing_med
            else:
                medicine = Medicine.objects.create(
                    generic_name=raw_generic,
                    brand_name=brand_name,
                    strength=strength,
                    strength_level=strength_level,
                    dosage_form=dosage_form,
                    pack_size=pack_size,
                    dosage_instructions=dosage_instructions,
                    usage_instructions=usage_instructions,
                    side_effects_precautions=side_effects_precautions,
                    symptom_tags=symptom_tags,
                    search_aliases=aliases,
                )
                medicines_created += 1

            inv_defaults = {
                'quantity': quantity,
                'price': price,
                'is_demo': False,
            }
            if has_item_discount:
                inv_defaults['discount_percentage'] = discount_override

            _, inv_created = Inventory.objects.update_or_create(
                pharmacy=pharmacy,
                medicine=medicine,
                defaults=inv_defaults,
            )
            if inv_created:
                created_count += 1
            else:
                updated_count += 1

        imported_count = created_count + updated_count
        AuditLog.objects.create(
            actor=request.user,
            action='BULK_INVENTORY_IMPORTED',
            target_type='Pharmacy',
            target_id=str(pharmacy.id),
            metadata={
                'imported_items_count': imported_count,
                'created': created_count,
                'updated': updated_count,
                'errors_count': len(row_errors),
            },
            ip_address=get_client_ip(request),
        )

        return Response({
            'message': f"Bulk import finished: {created_count} created, {updated_count} updated, {len(row_errors)} error(s).",
            'imported_count': imported_count,
            'created': created_count,
            'updated': updated_count,
            'medicines_created': medicines_created,
            'medicines_updated': medicines_updated,
            'errors': row_errors,
        }, status=status.HTTP_200_OK)


class PharmacistInventoryDetailView(APIView):
    """
    Update or delete a specific inventory item belonging to the pharmacist's pharmacy.
    """
    permission_classes = [IsPharmacistRole]

    def get(self, request, pk):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy or pharmacy.verification_status != VerificationStatus.VERIFIED:
            return Response({'error': 'Inventory access requires a verified pharmacy.'}, status=status.HTTP_403_FORBIDDEN)

        inventory = Inventory.objects.filter(pk=pk).first()
        if not inventory:
            return Response({'error': 'Inventory item not found.'}, status=status.HTTP_404_NOT_FOUND)

        if inventory.pharmacy != pharmacy:
            return Response({'error': 'You do not have permission to view inventory belonging to another pharmacy.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = PharmacistInventorySerializer(inventory)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, pk):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy or pharmacy.verification_status != VerificationStatus.VERIFIED:
            return Response({'error': 'Inventory modifications require a verified pharmacy.'}, status=status.HTTP_403_FORBIDDEN)

        inventory = Inventory.objects.filter(pk=pk).first()
        if not inventory:
            return Response({'error': 'Inventory item not found.'}, status=status.HTTP_404_NOT_FOUND)

        if inventory.pharmacy != pharmacy:
            return Response({'error': 'You do not have permission to edit inventory belonging to another pharmacy.'}, status=status.HTTP_403_FORBIDDEN)

        quantity = request.data.get('quantity')
        price = request.data.get('price')

        if quantity is not None:
            try:
                quantity = int(quantity)
                if quantity < 0:
                    return Response({'error': 'Quantity cannot be negative.'}, status=status.HTTP_400_BAD_REQUEST)
                inventory.quantity = quantity
            except (ValueError, TypeError):
                return Response({'error': 'Quantity must be an integer.'}, status=status.HTTP_400_BAD_REQUEST)

        if price is not None:
            try:
                price = float(price)
                if price < 0:
                    return Response({'error': 'Price cannot be negative.'}, status=status.HTTP_400_BAD_REQUEST)
                inventory.price = price
            except (ValueError, TypeError):
                return Response({'error': 'Price must be a number.'}, status=status.HTTP_400_BAD_REQUEST)

        if 'discount_percentage' in request.data:
            try:
                inventory.discount_percentage = _parse_discount_percentage(
                    request.data.get('discount_percentage'),
                    allow_none=True,
                )
            except ValueError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        # Optional medicine clinical/guidance field updates
        medicine = inventory.medicine
        med_changed = False

        if 'dosage_form' in request.data and request.data.get('dosage_form') not in (None, ''):
            try:
                normalized_form = normalize_dosage_form(request.data.get('dosage_form'))
                if medicine.dosage_form != normalized_form:
                    medicine.dosage_form = normalized_form
                    med_changed = True
            except ValueError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if 'strength_level' in request.data and request.data.get('strength_level') not in (None, ''):
            try:
                normalized_level = normalize_strength_level(request.data.get('strength_level'))
                if medicine.strength_level != normalized_level:
                    medicine.strength_level = normalized_level
                    med_changed = True
            except ValueError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        for text_field in ('dosage_instructions', 'usage_instructions', 'side_effects_precautions'):
            if text_field in request.data:
                new_val = str(request.data.get(text_field) or '').strip()
                if getattr(medicine, text_field) != new_val:
                    setattr(medicine, text_field, new_val)
                    med_changed = True

        if 'symptom_tags' in request.data:
            try:
                new_tags = parse_tag_list(request.data.get('symptom_tags'))
                if (medicine.symptom_tags or []) != new_tags:
                    medicine.symptom_tags = new_tags
                    med_changed = True
            except ValueError as exc:
                return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if med_changed:
            medicine.save()

        inventory.save()

        AuditLog.objects.create(
            actor=request.user,
            action='INVENTORY_UPDATED',
            target_type='Inventory',
            target_id=str(inventory.id),
            metadata={'medicine': str(inventory.medicine), 'quantity': inventory.quantity, 'price': float(inventory.price) if inventory.price else None},
            ip_address=get_client_ip(request),
        )

        serializer = PharmacistInventorySerializer(inventory)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        pharmacy = request.user.pharmacies.first()
        if not pharmacy or pharmacy.verification_status != VerificationStatus.VERIFIED:
            return Response({'error': 'Inventory modifications require a verified pharmacy.'}, status=status.HTTP_403_FORBIDDEN)

        inventory = Inventory.objects.filter(pk=pk).first()
        if not inventory:
            return Response({'error': 'Inventory item not found.'}, status=status.HTTP_404_NOT_FOUND)

        if inventory.pharmacy != pharmacy:
            return Response({'error': 'You do not have permission to delete inventory belonging to another pharmacy.'}, status=status.HTTP_403_FORBIDDEN)

        med_name = str(inventory.medicine)
        inventory.delete()

        AuditLog.objects.create(
            actor=request.user,
            action='INVENTORY_DELETED',
            target_type='Inventory',
            target_id=str(pk),
            metadata={'medicine': med_name},
            ip_address=get_client_ip(request),
        )

        return Response({'message': 'Inventory item removed successfully.'}, status=status.HTTP_200_OK)


class PharmacistMedicineCatalogView(APIView):
    """
    Lookup catalogue medicines so pharmacists can select and add stock.
    """
    permission_classes = [IsPharmacistRole]

    def get(self, request):
        q = request.query_params.get('q', '').strip()
        medicines = Medicine.objects.all().order_by('generic_name')
        if q:
            medicines = medicines.filter(generic_name__icontains=q) | medicines.filter(brand_name__icontains=q)
        data = [{
            'id': m.id,
            'generic_name': m.generic_name,
            'brand_name': m.brand_name,
            'strength': m.strength,
            'strength_level': m.strength_level,
            'dosage_form': m.dosage_form,
            'pack_size': m.pack_size,
            'dosage_instructions': m.dosage_instructions,
            'usage_instructions': m.usage_instructions,
            'side_effects_precautions': m.side_effects_precautions,
            'symptom_tags': m.symptom_tags or [],
            'display_name': str(m),
        } for m in medicines[:50]]
        return Response(data, status=status.HTTP_200_OK)
