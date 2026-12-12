/**
 * Pharmacist Dashboard (/pharmacist/dashboard)
 * Comprehensive pharmacy management with:
 * 1. Add / Register Pharmacy establishment
 * 2. Excel / CSV Bulk Stock Import and Template Export
 * 3. Excel-like interactive stock management table
 * 4. Real-time availability status tracking
 */

import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useAuth } from '../context/AuthContext';
import { useRouter } from '../context/RouterContext';
import { portalService } from '../services/portalService';

const DOSAGE_FORMS = [
  'Tablet',
  'Capsule',
  'Syrup',
  'Suspension',
  'Cream',
  'Ointment',
  'Gel',
  'Drops',
  'Inhaler',
  'Injection',
  'Powder',
  'Spray',
];

const STRENGTH_LEVELS = ['Low', 'Medium', 'High'];

export default function PharmacistDashboardPage() {
  const { user, logout, verificationNotice } = useAuth();
  const { navigate } = useRouter();

  const [pharmacy, setPharmacy] = useState(null);
  const [inventory, setInventory] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [tableFilter, setTableFilter] = useState('');

  // Modals
  const [showPharmacyModal, setShowPharmacyModal] = useState(false);
  const [showAddSingleModal, setShowAddSingleModal] = useState(false);
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [editingItem, setEditingItem] = useState(null);

  // Pharmacy Form State
  const [pharmacyFormData, setPharmacyFormData] = useState({
    name: '',
    license_number: '',
    address: '',
    area: '',
    city: 'Bengaluru',
    pin_code: '560038',
    contact_number: '',
    discount_percentage: '0',
  });

  // Single Add Form State
  const [catalogSearch, setCatalogSearch] = useState('');
  const [catalogMedicines, setCatalogMedicines] = useState([]);
  const [selectedMedicine, setSelectedMedicine] = useState(null);
  const [customMedName, setCustomMedName] = useState('');
  const [customBrandName, setCustomBrandName] = useState('');
  const [customStrength, setCustomStrength] = useState('500mg');
  const [customDosage, setCustomDosage] = useState('Tablet');
  const [customStrengthLevel, setCustomStrengthLevel] = useState('Medium');
  const [customPackSize, setCustomPackSize] = useState('Strip of 10');
  const [customDosageInstructions, setCustomDosageInstructions] = useState('');
  const [customUsageInstructions, setCustomUsageInstructions] = useState('');
  const [customSideEffects, setCustomSideEffects] = useState('');
  const [customSymptomTags, setCustomSymptomTags] = useState('');
  const [addQuantity, setAddQuantity] = useState('');
  const [addPrice, setAddPrice] = useState('');
  const [addDiscount, setAddDiscount] = useState('');
  const [singleModalError, setSingleModalError] = useState(null);
  const [isSubmittingSingle, setIsSubmittingSingle] = useState(false);

  // Bulk Import State
  const [bulkCsvText, setBulkCsvText] = useState('');
  const [parsedBulkItems, setParsedBulkItems] = useState([]);
  const [selectedBulkFile, setSelectedBulkFile] = useState(null);
  const [bulkImportSummary, setBulkImportSummary] = useState(null);
  const [bulkError, setBulkError] = useState(null);
  const [isSubmittingBulk, setIsSubmittingBulk] = useState(false);
  const fileInputRef = useRef(null);

  // Edit Item State
  const [editQuantity, setEditQuantity] = useState('');
  const [editPrice, setEditPrice] = useState('');
  const [editDiscount, setEditDiscount] = useState('');
  const [editDosageForm, setEditDosageForm] = useState('Tablet');
  const [editStrengthLevel, setEditStrengthLevel] = useState('Medium');
  const [editDosageInstructions, setEditDosageInstructions] = useState('');
  const [editUsageInstructions, setEditUsageInstructions] = useState('');
  const [editSideEffects, setEditSideEffects] = useState('');
  const [editSymptomTags, setEditSymptomTags] = useState('');

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  // Load pharmacy data and inventory
  const loadDashboardData = useCallback(async () => {
    setIsLoading(true);
    try {
      const pharmData = await portalService.getPharmacistPharmacy();
      if (pharmData && pharmData.id) {
        setPharmacy(pharmData);
        setPharmacyFormData({
          name: pharmData.name || '',
          license_number: pharmData.license_number || '',
          address: pharmData.address || '',
          area: pharmData.area || '',
          city: pharmData.city || 'Bengaluru',
          pin_code: pharmData.pin_code || '560038',
          contact_number: pharmData.contact_number || '',
          discount_percentage: pharmData.discount_percentage !== undefined && pharmData.discount_percentage !== null
            ? String(pharmData.discount_percentage)
            : '0',
        });
      } else {
        setPharmacy(null);
      }

      const invData = await portalService.getPharmacistInventory();
      setInventory(invData.inventory || []);
    } catch (err) {
      console.error('Failed to load dashboard data:', err);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  // Catalog search for single item add
  useEffect(() => {
    if (!showAddSingleModal) return;
    const fetchCatalog = async () => {
      try {
        const meds = await portalService.getPharmacistMedicineCatalog(catalogSearch);
        setCatalogMedicines(meds || []);
      } catch {
        setCatalogMedicines([]);
      }
    };
    const timer = setTimeout(fetchCatalog, 200);
    return () => clearTimeout(timer);
  }, [catalogSearch, showAddSingleModal]);

  // Handle Add/Edit Pharmacy submission
  const handleSavePharmacy = async (e) => {
    e.preventDefault();
    if (!pharmacyFormData.name.trim()) {
      alert('Pharmacy name is required.');
      return;
    }
    const rawDiscount = pharmacyFormData.discount_percentage === '' ? 0 : Number(pharmacyFormData.discount_percentage);
    if (Number.isNaN(rawDiscount) || rawDiscount < 0 || rawDiscount > 90) {
      alert('Store discount percentage must be between 0% and 90%.');
      return;
    }
    try {
      await portalService.createPharmacistPharmacy({
        ...pharmacyFormData,
        discount_percentage: rawDiscount,
      });
      setShowPharmacyModal(false);
      await loadDashboardData();
    } catch (err) {
      alert(err.message || 'Failed to save pharmacy.');
    }
  };

  // Handle Single Stock Item Add
  const handleAddSingleSubmit = async (e) => {
    e.preventDefault();
    setSingleModalError(null);

    let medId = selectedMedicine?.id;

    if (!medId && !customMedName.trim()) {
      setSingleModalError('Please select a medicine from catalogue or enter a medicine name.');
      return;
    }

    if (addQuantity === '' || isNaN(Number(addQuantity)) || Number(addQuantity) < 0) {
      setSingleModalError('Please enter a valid non-negative stock quantity.');
      return;
    }

    if (addDiscount !== '' && (isNaN(Number(addDiscount)) || Number(addDiscount) < 0 || Number(addDiscount) > 90)) {
      setSingleModalError('Medicine discount override must be between 0% and 90%.');
      return;
    }

    setIsSubmittingSingle(true);
    try {
      if (medId) {
        await portalService.addPharmacistInventory({
          medicine_id: medId,
          quantity: parseInt(addQuantity, 10),
          price: addPrice ? parseFloat(addPrice) : null,
          discount_percentage: addDiscount !== '' ? parseFloat(addDiscount) : null,
        });
      } else {
        // Use bulk import endpoint to create new custom medicine on-the-fly
        await portalService.bulkImportPharmacistInventory([
          {
            generic_name: customMedName.trim(),
            brand_name: customBrandName.trim(),
            strength: customStrength.trim() || '500mg',
            strength_level: customStrengthLevel || 'Medium',
            dosage_form: customDosage || 'Tablet',
            pack_size: customPackSize.trim() || 'Strip of 10',
            quantity: parseInt(addQuantity, 10),
            price: addPrice ? parseFloat(addPrice) : null,
            discount_percentage: addDiscount !== '' ? parseFloat(addDiscount) : null,
            dosage_instructions: customDosageInstructions.trim(),
            usage_instructions: customUsageInstructions.trim(),
            side_effects_precautions: customSideEffects.trim(),
            symptom_tags: customSymptomTags
              .split(',')
              .map((t) => t.trim())
              .filter(Boolean),
          },
        ]);
      }

      setShowAddSingleModal(false);
      setSelectedMedicine(null);
      setCustomMedName('');
      setCustomBrandName('');
      setCustomStrength('500mg');
      setCustomDosage('Tablet');
      setCustomStrengthLevel('Medium');
      setCustomPackSize('Strip of 10');
      setCustomDosageInstructions('');
      setCustomUsageInstructions('');
      setCustomSideEffects('');
      setCustomSymptomTags('');
      setAddQuantity('');
      setAddPrice('');
      setAddDiscount('');
      await loadDashboardData();
    } catch (err) {
      setSingleModalError(err.message || 'Failed to add stock item.');
    } finally {
      setIsSubmittingSingle(false);
    }
  };

  // CSV Parsing helper
  const parseCsvLines = (text) => {
    const lines = text.trim().split(/\r?\n/).filter(Boolean);
    if (lines.length === 0) return [];

    const items = [];
    const startIndex = lines[0].toLowerCase().includes('name') || lines[0].toLowerCase().includes('generic') ? 1 : 0;

    for (let i = startIndex; i < lines.length; i++) {
      const cols = lines[i].split(',').map((c) => c.trim().replace(/^["']|["']$/g, ''));
      if (cols.length >= 2 && cols[0]) {
        items.push({
          generic_name: cols[0],
          brand_name: cols[1] || '',
          strength: cols[2] || '500mg',
          dosage_form: cols[3] || 'Tablet',
          pack_size: cols[4] || 'Strip of 10',
          quantity: parseInt(cols[5], 10) || 0,
          price: parseFloat(cols[6]) || 0.0,
        });
      }
    }
    return items;
  };

  // Handle CSV or Excel (.xlsx) file selection
  const handleFileUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setSelectedBulkFile(file);
    setBulkError(null);

    if (file.name.toLowerCase().endsWith('.xlsx')) {
      setBulkCsvText('');
      setParsedBulkItems([]);
      return;
    }

    const reader = new FileReader();
    reader.onload = (event) => {
      const text = event.target?.result;
      if (typeof text === 'string') {
        setBulkCsvText(text);
        const parsed = parseCsvLines(text);
        setParsedBulkItems(parsed);
      }
    };
    reader.readAsText(file);
  };

  const handleBulkTextChange = (text) => {
    setSelectedBulkFile(null);
    setBulkCsvText(text);
    const parsed = parseCsvLines(text);
    setParsedBulkItems(parsed);
  };

  // Submit Bulk Stock Import
  const handleBulkImportSubmit = async (e) => {
    e.preventDefault();
    setBulkError(null);

    const itemsToImport = parsedBulkItems.length > 0 ? parsedBulkItems : parseCsvLines(bulkCsvText);
    if (!selectedBulkFile && itemsToImport.length === 0) {
      setBulkError('Please select a .csv/.xlsx file or paste valid CSV medicine rows.');
      return;
    }

    setIsSubmittingBulk(true);
    try {
      const result = selectedBulkFile
        ? await portalService.bulkImportPharmacistFile(selectedBulkFile)
        : await portalService.bulkImportPharmacistInventory(itemsToImport);

      setBulkImportSummary(result);
      setShowBulkModal(false);
      setBulkCsvText('');
      setParsedBulkItems([]);
      setSelectedBulkFile(null);
      await loadDashboardData();
    } catch (err) {
      setBulkError(err.message || 'Bulk import failed. Please verify the file or rows.');
    } finally {
      setIsSubmittingBulk(false);
    }
  };

  // Download Sample Template (CSV or Excel .xlsx) from backend endpoint with safe fallback
  const handleDownloadSampleCsv = async (format = 'csv') => {
    try {
      await portalService.downloadInventoryTemplate(format);
    } catch {
      const sampleContent =
        'generic_name,brand_name,dosage_form,strength,strength_level,pack_size,quantity,price,dosage_instructions,usage_instructions,side_effects_precautions,symptom_tags\n' +
        'Paracetamol,Crocin,Tablet,500mg,Medium,Strip of 10,120,25.00,"1 tablet every 6 to 8 hours for adults","Swallow whole with water after food","Avoid alcohol; consult doctor if liver disease is present","fever, headache, body pain"\n' +
        'Dextromethorphan,Benadryl DR,Syrup,10mg/5ml,Medium,Bottle of 100ml,45,115.00,"10 ml every 6 to 8 hours for dry cough","Shake well before use; measure with dosing cup","May cause mild drowsiness; avoid driving","cough, cold, throat irritation"\n' +
        'Clotrimazole,Candid,Cream,1% w/w,Low,Tube of 30g,30,95.00,"Apply twice daily for 2 to 4 weeks","Clean and dry area, apply thin layer","For external use only; avoid eyes","skin rash, fungal infection, itching"\n';

      const blob = new Blob([sampleContent], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'medilocate_inventory_template.csv');
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    }
  };

  // Export current inventory to CSV
  const handleExportStockToCsv = () => {
    if (inventory.length === 0) {
      alert('No inventory to export.');
      return;
    }

    let csvContent = 'Medicine Name,Brand Name,Strength,Dosage Form,Pack Size,Quantity,Price,Availability Status\n';
    inventory.forEach((item) => {
      const med = item.medicine_details || {};
      csvContent += `"${med.generic_name || ''}","${med.brand_name || ''}","${med.strength || ''}","${med.dosage_form || ''}","${med.pack_size || ''}",${item.quantity ?? 0},${item.price ?? 0},"${item.availability_label || item.availability_status}"\n`;
    });

    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `${(pharmacy?.name || 'pharmacy').replace(/\s+/g, '_')}_inventory.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  // Update single item inline
  const handleUpdateStock = async (e) => {
    e.preventDefault();
    if (!editingItem) return;

    if (editDiscount !== '' && (isNaN(Number(editDiscount)) || Number(editDiscount) < 0 || Number(editDiscount) > 90)) {
      alert('Discount override must be between 0% and 90%.');
      return;
    }

    try {
      await portalService.updatePharmacistInventory(editingItem.id, {
        quantity: editQuantity !== '' ? parseInt(editQuantity, 10) : null,
        price: editPrice !== '' ? parseFloat(editPrice) : null,
        discount_percentage: editDiscount !== '' ? parseFloat(editDiscount) : null,
        dosage_form: editDosageForm,
        strength_level: editStrengthLevel,
        dosage_instructions: editDosageInstructions.trim(),
        usage_instructions: editUsageInstructions.trim(),
        side_effects_precautions: editSideEffects.trim(),
        symptom_tags: editSymptomTags
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
      });
      setEditingItem(null);
      await loadDashboardData();
    } catch (err) {
      alert(err.message || 'Failed to update item.');
    }
  };

  // Delete inventory item
  const handleDeleteStock = async (id, name) => {
    if (!window.confirm(`Are you sure you want to remove ${name} from your inventory?`)) {
      return;
    }
    try {
      await portalService.deletePharmacistInventory(id);
      await loadDashboardData();
    } catch (err) {
      alert(err.message || 'Failed to delete item.');
    }
  };

  if (isLoading) {
    return (
      <div style={{ textAlign: 'center', padding: '80px 20px', color: 'var(--color-navy-700, #123047)' }}>
        <p style={{ fontWeight: 600 }}>Loading Pharmacist Workspace...</p>
      </div>
    );
  }

  // Filtered Inventory list
  const filteredInventory = inventory.filter((item) => {
    if (!tableFilter.trim()) return true;
    const term = tableFilter.toLowerCase();
    const med = item.medicine_details || {};
    return (
      (med.generic_name && med.generic_name.toLowerCase().includes(term)) ||
      (med.brand_name && med.brand_name.toLowerCase().includes(term)) ||
      (item.availability_status && item.availability_status.toLowerCase().includes(term)) ||
      (item.availability_label && item.availability_label.toLowerCase().includes(term))
    );
  });

  const totalStockCount = inventory.length;
  const availableCount = inventory.filter((i) => i.availability_status === 'AVAILABLE').length;
  const lowStockCount = inventory.filter((i) => i.availability_status === 'LOW_STOCK').length;
  const outOfStockCount = inventory.filter((i) => i.availability_status === 'OUT_OF_STOCK').length;

  const isVerified = pharmacy?.verification_status === 'VERIFIED';
  const isPending = pharmacy?.verification_status === 'PENDING';
  const isRejected = pharmacy?.verification_status === 'REJECTED';

  return (
    <div className="responsive-page-container" style={{ maxWidth: '1200px', margin: '30px auto 80px', padding: '0 20px' }}>
      {/* Top Header Card */}
      <div style={{
        backgroundColor: '#FFFFFF',
        borderRadius: '16px',
        padding: 'clamp(18px, 3vw, 24px) clamp(18px, 3.5vw, 30px)',
        border: '1px solid #E2E8F0',
        boxShadow: '0 2px 12px rgba(18, 48, 71, 0.05)',
        marginBottom: '24px',
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '20px'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div style={{
            width: '52px',
            height: '52px',
            borderRadius: '12px',
            backgroundColor: isVerified
              ? 'var(--color-mint-100, #D1FAE5)'
              : isPending
              ? '#FEF3C7'
              : isRejected
              ? '#FEE2E2'
              : '#F1F5F9',
            color: isVerified
              ? 'var(--color-teal-800, #0F766E)'
              : isPending
              ? '#B45309'
              : isRejected
              ? '#B91C1C'
              : '#475569',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center'
          }}>
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <line x1="9" y1="12" x2="15" y2="12" />
              <line x1="12" y1="9" x2="12" y2="15" />
            </svg>
          </div>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <h1 style={{ margin: 0, fontSize: '1.4rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)' }}>
                {pharmacy ? pharmacy.name : 'Register Your Pharmacy'}
              </h1>
              {pharmacy && isVerified && (
                <span style={{
                  backgroundColor: '#ECFDF5',
                  color: '#047857',
                  border: '1px solid #A7F3D0',
                  padding: '3px 10px',
                  borderRadius: '999px',
                  fontSize: '0.78rem',
                  fontWeight: 700
                }}>
                  ACTIVE ESTABLISHMENT • VERIFIED
                </span>
              )}
              {pharmacy && isPending && (
                <span style={{
                  backgroundColor: '#FFFBEB',
                  color: '#B45309',
                  border: '1px solid #FDE68A',
                  padding: '3px 10px',
                  borderRadius: '999px',
                  fontSize: '0.78rem',
                  fontWeight: 700
                }}>
                  PENDING VERIFICATION
                </span>
              )}
              {pharmacy && isRejected && (
                <span style={{
                  backgroundColor: '#FEF2F2',
                  color: '#B91C1C',
                  border: '1px solid #FCA5A5',
                  padding: '3px 10px',
                  borderRadius: '999px',
                  fontSize: '0.78rem',
                  fontWeight: 700
                }}>
                  APPLICATION REJECTED
                </span>
              )}
              {pharmacy && Number(pharmacy.discount_percentage || 0) > 0 && (
                <span style={{
                  backgroundColor: '#ECFDF5',
                  color: '#047857',
                  border: '1px solid #6EE7B7',
                  padding: '3px 10px',
                  borderRadius: '999px',
                  fontSize: '0.78rem',
                  fontWeight: 700
                }}>
                  {Number(pharmacy.discount_percentage)}% OFF Store Discount
                </span>
              )}
            </div>
            <p style={{ margin: '4px 0 0 0', color: '#64748B', fontSize: '0.88rem' }}>
              {pharmacy ? (
                <>
                  License: <strong>{pharmacy.license_number || 'Registered'}</strong> • {pharmacy.area}, {pharmacy.city} ({pharmacy.pin_code})
                </>
              ) : (
                'Add your pharmacy details to start stocking and managing medicines'
              )}
            </p>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
          <button
            onClick={() => setShowPharmacyModal(true)}
            style={{
              padding: '9px 16px',
              backgroundColor: 'var(--color-teal-600, #0F766E)',
              color: '#FFFFFF',
              border: 'none',
              borderRadius: '8px',
              fontWeight: 600,
              fontSize: '0.88rem',
              cursor: 'pointer',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
              <line x1="12" y1="5" x2="12" y2="19" />
              <line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            {pharmacy ? 'Edit Pharmacy Info' : 'Add Pharmacy'}
          </button>
          <button
            onClick={loadDashboardData}
            style={{
              padding: '9px 14px',
              backgroundColor: '#F8FAFC',
              color: 'var(--color-navy-700, #123047)',
              border: '1px solid #CBD5E1',
              borderRadius: '8px',
              fontWeight: 600,
              fontSize: '0.88rem',
              cursor: 'pointer'
            }}
          >
            Refresh
          </button>
          <button
            onClick={handleLogout}
            style={{
              padding: '9px 14px',
              backgroundColor: '#F8FAFC',
              color: '#475569',
              border: '1px solid #CBD5E1',
              borderRadius: '8px',
              fontWeight: 500,
              fontSize: '0.88rem',
              cursor: 'pointer'
            }}
          >
            Log Out
          </button>
        </div>
      </div>

      {/* Transient Login Verification Notice (e.g., if no pharmacy registered yet) */}
      {!pharmacy && verificationNotice && (
        <div role="status" style={{
          backgroundColor: '#FFFBEB',
          border: '1px solid #FDE68A',
          borderRadius: '12px',
          padding: '14px 18px',
          marginBottom: '20px',
          color: '#92400E',
          fontSize: '0.9rem',
        }}>
          {verificationNotice}
        </div>
      )}

      {/* Pending Verification Notice */}
      {pharmacy && isPending && (
        <div role="status" style={{
          backgroundColor: '#FFFBEB',
          border: '1px solid #FDE68A',
          borderRadius: '12px',
          padding: '16px 20px',
          marginBottom: '24px',
          display: 'flex',
          alignItems: 'flex-start',
          gap: '14px',
          color: '#92400E'
        }}>
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" style={{ flexShrink: 0, marginTop: '2px', color: '#D97706' }}>
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
          <div>
            <strong style={{ display: 'block', fontSize: '0.98rem', marginBottom: '4px', color: '#B45309' }}>
              Pharmacy Establishment Pending Administrator Approval
            </strong>
            <span style={{ fontSize: '0.88rem', lineHeight: 1.5, color: '#78350F' }}>
              Your pharmacy application for <strong>{pharmacy.name}</strong> is currently pending regulatory review.
              Stock listing and inventory modifications remain locked until an administrator verifies your drug license credentials ({pharmacy.license_number || 'Pending'}).
            </span>
          </div>
        </div>
      )}

      {/* Rejected Application Notice */}
      {pharmacy && isRejected && (
        <div role="alert" style={{
          backgroundColor: '#FEF2F2',
          border: '1px solid #FCA5A5',
          borderRadius: '12px',
          padding: '18px 20px',
          marginBottom: '24px',
          display: 'flex',
          alignItems: 'flex-start',
          gap: '14px',
          color: '#991B1B'
        }}>
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" style={{ flexShrink: 0, marginTop: '2px', color: '#DC2626' }}>
            <circle cx="12" cy="12" r="10" />
            <line x1="15" y1="9" x2="9" y2="15" />
            <line x1="9" y1="9" x2="15" y2="15" />
          </svg>
          <div>
            <strong style={{ display: 'block', fontSize: '0.98rem', marginBottom: '4px', color: '#B91C1C' }}>
              Pharmacy Verification Application Rejected
            </strong>
            <p style={{ margin: '0 0 8px 0', fontSize: '0.88rem', lineHeight: 1.5, color: '#7F1D1D' }}>
              Your application was reviewed and rejected by the platform administrator. Stock publication and modifications are blocked.
            </p>
            {pharmacy.rejection_reason && (
              <div style={{
                backgroundColor: '#FFFFFF',
                border: '1px solid #FECACA',
                padding: '10px 14px',
                borderRadius: '8px',
                fontSize: '0.86rem',
                color: '#991B1B',
                marginBottom: '8px'
              }}>
                <strong>Administrator Feedback / Reason:</strong> {pharmacy.rejection_reason}
              </div>
            )}
            <p style={{ margin: 0, fontSize: '0.85rem', color: '#7F1D1D' }}>
              Please click "Edit Pharmacy Info" above to correct your license number or establishment details and resubmit for review.
            </p>
          </div>
        </div>
      )}

      {/* If No Pharmacy Created Yet: Welcoming Banner with Add Button */}
      {!pharmacy && (
        <div style={{
          backgroundColor: '#FFFFFF',
          borderRadius: '16px',
          padding: '36px 32px',
          border: '1px solid #E2E8F0',
          boxShadow: '0 4px 16px rgba(18, 48, 71, 0.06)',
          textAlign: 'center',
          marginBottom: '28px'
        }}>
          <div style={{
            width: '60px',
            height: '60px',
            borderRadius: '50%',
            backgroundColor: 'var(--color-mint-50, #ECFDF5)',
            color: 'var(--color-teal-700, #0F766E)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            margin: '0 auto 16px'
          }}>
            <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <line x1="9" y1="12" x2="15" y2="12" />
              <line x1="12" y1="9" x2="12" y2="15" />
            </svg>
          </div>
          <h2 style={{ fontSize: '1.35rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)', marginBottom: '8px' }}>
            Add Your Pharmacy Establishment
          </h2>
          <p style={{ color: '#64748B', maxWidth: '520px', margin: '0 auto 24px', fontSize: '0.95rem', lineHeight: 1.5 }}>
            To start listing medicines, importing stock from Excel, and receiving patient discovery traffic, please enter your pharmacy details.
          </p>
          <button
            onClick={() => setShowPharmacyModal(true)}
            style={{
              padding: '12px 28px',
              backgroundColor: 'var(--color-teal-600, #0F766E)',
              color: '#FFFFFF',
              borderRadius: '10px',
              fontWeight: 600,
              fontSize: '0.95rem',
              border: 'none',
              cursor: 'pointer',
              boxShadow: '0 4px 14px rgba(15, 118, 110, 0.25)'
            }}
          >
            + Add Pharmacy Now
          </button>
        </div>
      )}

      {/* Stock Metrics Overview Cards */}
      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
        gap: '16px',
        marginBottom: '24px'
      }}>
        <div style={{ backgroundColor: '#FFFFFF', padding: '18px 20px', borderRadius: '12px', border: '1px solid #E2E8F0', boxShadow: '0 2px 8px rgba(18, 48, 71, 0.04)' }}>
          <span style={{ fontSize: '0.78rem', fontWeight: 600, color: '#64748B', textTransform: 'uppercase' }}>Total Medicines</span>
          <p style={{ fontSize: '1.7rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)', margin: '4px 0 0 0' }}>
            {totalStockCount}
          </p>
        </div>

        <div style={{ backgroundColor: '#FFFFFF', padding: '18px 20px', borderRadius: '12px', border: '1px solid #E2E8F0', boxShadow: '0 2px 8px rgba(18, 48, 71, 0.04)' }}>
          <span style={{ fontSize: '0.78rem', fontWeight: 600, color: '#059669', textTransform: 'uppercase' }}>In Stock (Available)</span>
          <p style={{ fontSize: '1.7rem', fontWeight: 700, color: '#047857', margin: '4px 0 0 0' }}>
            {availableCount}
          </p>
        </div>

        <div style={{ backgroundColor: '#FFFFFF', padding: '18px 20px', borderRadius: '12px', border: '1px solid #E2E8F0', boxShadow: '0 2px 8px rgba(18, 48, 71, 0.04)' }}>
          <span style={{ fontSize: '0.78rem', fontWeight: 600, color: '#D97706', textTransform: 'uppercase' }}>Low Stock Alert (&lt;10)</span>
          <p style={{ fontSize: '1.7rem', fontWeight: 700, color: '#B45309', margin: '4px 0 0 0' }}>
            {lowStockCount}
          </p>
        </div>

        <div style={{ backgroundColor: '#FFFFFF', padding: '18px 20px', borderRadius: '12px', border: '1px solid #E2E8F0', boxShadow: '0 2px 8px rgba(18, 48, 71, 0.04)' }}>
          <span style={{ fontSize: '0.78rem', fontWeight: 600, color: '#DC2626', textTransform: 'uppercase' }}>Out of Stock (0)</span>
          <p style={{ fontSize: '1.7rem', fontWeight: 700, color: '#B91C1C', margin: '4px 0 0 0' }}>
            {outOfStockCount}
          </p>
        </div>
      </div>

      {/* Stock Management Box (Excel-like Interface) */}
      <div style={{
        backgroundColor: '#FFFFFF',
        borderRadius: '16px',
        border: '1px solid #E2E8F0',
        boxShadow: '0 4px 16px rgba(18, 48, 71, 0.06)',
        overflow: 'hidden'
      }}>
        {/* Table Controls Header */}
        <div style={{
          padding: '20px 24px',
          borderBottom: '1px solid #E2E8F0',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '14px'
        }}>
          <div>
            <h2 style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)', margin: 0 }}>
              Pharmacy Stock Sheet
            </h2>
            <p style={{ fontSize: '0.85rem', color: '#64748B', margin: '3px 0 0 0' }}>
              Manage quantities and retail prices. Upload stock from Excel/CSV or edit directly in the sheet below.
            </p>
          </div>

          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={() => handleDownloadSampleCsv('csv')}
              style={{
                padding: '9px 14px',
                backgroundColor: '#FFFFFF',
                color: 'var(--color-teal-700, #0F766E)',
                border: '1px solid #99F6E4',
                borderRadius: '8px',
                fontWeight: 600,
                fontSize: '0.86rem',
                cursor: 'pointer',
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              Download Sample Template
            </button>

            <button
              disabled={!isVerified}
              title={!isVerified ? 'Requires a verified pharmacy establishment' : 'Import stock from CSV or Excel (.xlsx)'}
              onClick={() => {
                if (!isVerified) return;
                setShowBulkModal(true);
                setBulkError(null);
                setBulkCsvText('');
                setParsedBulkItems([]);
                setSelectedBulkFile(null);
              }}
              style={{
                padding: '9px 16px',
                backgroundColor: isVerified ? '#ECFDF5' : '#F1F5F9',
                color: isVerified ? '#047857' : '#94A3B8',
                border: `1px solid ${isVerified ? '#A7F3D0' : '#E2E8F0'}`,
                borderRadius: '8px',
                fontWeight: 600,
                fontSize: '0.88rem',
                cursor: isVerified ? 'pointer' : 'not-allowed',
                opacity: isVerified ? 1 : 0.6,
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" y1="3" x2="12" y2="15" />
              </svg>
              Import Excel / CSV
            </button>

            <button
              disabled={inventory.length === 0}
              onClick={handleExportStockToCsv}
              style={{
                padding: '9px 14px',
                backgroundColor: '#F8FAFC',
                color: inventory.length > 0 ? 'var(--color-navy-700, #123047)' : '#94A3B8',
                border: '1px solid #CBD5E1',
                borderRadius: '8px',
                fontWeight: 600,
                fontSize: '0.88rem',
                cursor: inventory.length > 0 ? 'pointer' : 'not-allowed',
                opacity: inventory.length > 0 ? 1 : 0.6,
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="7 10 12 15 17 10" />
                <line x1="12" y1="15" x2="12" y2="3" />
              </svg>
              Export CSV
            </button>

            <button
              disabled={!isVerified}
              title={!isVerified ? 'Requires a verified pharmacy establishment' : 'Add medicine stock'}
              onClick={() => {
                if (!isVerified) return;
                setShowAddSingleModal(true);
                setSingleModalError(null);
                setSelectedMedicine(null);
                setCustomMedName('');
                setCustomBrandName('');
                setCustomStrength('500mg');
                setCustomDosage('Tablet');
                setCustomStrengthLevel('Medium');
                setCustomPackSize('Strip of 10');
                setCustomDosageInstructions('');
                setCustomUsageInstructions('');
                setCustomSideEffects('');
                setCustomSymptomTags('');
                setAddQuantity('');
                setAddPrice('');
              }}
              style={{
                padding: '9px 18px',
                backgroundColor: isVerified ? 'var(--color-teal-600, #0F766E)' : '#CBD5E1',
                color: '#FFFFFF',
                borderRadius: '8px',
                fontWeight: 600,
                fontSize: '0.88rem',
                border: 'none',
                cursor: isVerified ? 'pointer' : 'not-allowed',
                opacity: isVerified ? 1 : 0.6,
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
              </svg>
              + Add Medicine Stock
            </button>
          </div>
        </div>

        {bulkImportSummary && (
          <div role="status" style={{
            padding: '12px 24px',
            backgroundColor: (bulkImportSummary.errors?.length || 0) > 0 ? '#FFFBEB' : '#ECFDF5',
            borderBottom: '1px solid #E2E8F0',
            fontSize: '0.86rem',
            color: '#1E293B',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            gap: '12px',
            flexWrap: 'wrap',
          }}>
            <div>
              <strong>{bulkImportSummary.message}</strong>
              {bulkImportSummary.errors && bulkImportSummary.errors.length > 0 && (
                <ul style={{ margin: '6px 0 0 18px', padding: 0, color: '#991B1B' }}>
                  {bulkImportSummary.errors.slice(0, 5).map((errObj, idx) => (
                    <li key={idx}>
                      Row {errObj.row}{errObj.generic_name ? ` (${errObj.generic_name})` : ''}: {errObj.error}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <button
              type="button"
              onClick={() => setBulkImportSummary(null)}
              style={{ background: 'none', border: 'none', color: '#64748B', cursor: 'pointer', fontWeight: 600 }}
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Search & Filter Bar */}
        <div style={{ padding: '12px 24px', backgroundColor: '#F8FAFC', borderBottom: '1px solid #E2E8F0', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ position: 'relative', maxWidth: '340px', width: '100%' }}>
            <input
              type="text"
              placeholder="Filter stock by medicine name or status..."
              value={tableFilter}
              onChange={(e) => setTableFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px 8px 34px',
                borderRadius: '6px',
                border: '1px solid #CBD5E1',
                fontSize: '0.85rem',
                boxSizing: 'border-box'
              }}
            />
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="#64748B"
              strokeWidth="2"
              style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)' }}
            >
              <circle cx="11" cy="11" r="8" />
              <line x1="21" y1="21" x2="16.65" y2="16.65" />
            </svg>
          </div>
          <span style={{ fontSize: '0.82rem', color: '#64748B' }}>
            Showing <strong>{filteredInventory.length}</strong> of {inventory.length} records
          </span>
        </div>

        {/* Excel-like Inventory Table */}
        {filteredInventory.length === 0 ? (
          <div style={{ padding: '60px 20px', textAlign: 'center', color: '#64748B' }}>
            <p style={{ fontSize: '1.05rem', fontWeight: 600, margin: '0 0 6px 0' }}>
              No inventory records found.
            </p>
            <p style={{ fontSize: '0.88rem', margin: '0 0 18px 0' }}>
              Add medicines individually or import your stock directly from an Excel / CSV spreadsheet.
            </p>
            <div style={{ display: 'flex', gap: '10px', justifyContent: 'center' }}>
              <button
                onClick={() => setShowBulkModal(true)}
                style={{
                  padding: '9px 18px',
                  backgroundColor: '#ECFDF5',
                  color: '#047857',
                  border: '1px solid #A7F3D0',
                  borderRadius: '8px',
                  fontWeight: 600,
                  fontSize: '0.88rem',
                  cursor: 'pointer'
                }}
              >
                Upload Excel / CSV File
              </button>
              <button
                onClick={() => setShowAddSingleModal(true)}
                style={{
                  padding: '9px 18px',
                  backgroundColor: 'var(--color-teal-600, #0F766E)',
                  color: '#FFFFFF',
                  borderRadius: '8px',
                  fontWeight: 600,
                  fontSize: '0.88rem',
                  border: 'none',
                  cursor: 'pointer'
                }}
              >
                + Add Single Medicine
              </button>
            </div>
          </div>
        ) : (
          <div className="responsive-table-scroll" style={{ overflowX: 'auto', WebkitOverflowScrolling: 'touch' }}>
            <table style={{ width: '100%', minWidth: '760px', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.88rem' }}>
              <thead>
                <tr style={{ backgroundColor: '#F1F5F9', borderBottom: '2px solid #CBD5E1', color: 'var(--color-navy-800, #123047)' }}>
                  <th style={{ padding: '10px 14px', width: '40px', fontWeight: 600 }}>#</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Medicine Name</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Brand</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Strength & Level</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Form</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Guidance & Symptoms</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Stock Qty</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>MRP / Net Price (INR)</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Discount</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600 }}>Status</th>
                  <th style={{ padding: '10px 16px', fontWeight: 600, textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredInventory.map((item, index) => {
                  const med = item.medicine_details || {};
                  const isAvailable = item.availability_status === 'AVAILABLE';
                  const isLowStock = item.availability_status === 'LOW_STOCK';
                  const isOutOfStock = item.availability_status === 'OUT_OF_STOCK';
                  const tags = Array.isArray(med.symptom_tags) ? med.symptom_tags : [];

                  return (
                    <tr
                      key={item.id}
                      style={{
                        borderBottom: '1px solid #E2E8F0',
                        backgroundColor: index % 2 === 0 ? '#FFFFFF' : '#F8FAFC'
                      }}
                    >
                      <td style={{ padding: '12px 14px', color: '#94A3B8', fontWeight: 500 }}>
                        {index + 1}
                      </td>
                      <td style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-navy-900, #0B1926)' }}>
                        <div>{med.generic_name}</div>
                        <div style={{ fontSize: '0.75rem', fontWeight: 400, color: '#64748B' }}>
                          {med.pack_size || 'Strip of 10'}
                        </div>
                      </td>
                      <td style={{ padding: '12px 16px', color: '#334155' }}>
                        {med.brand_name || 'Generic'}
                      </td>
                      <td style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-teal-700, #0F766E)' }}>
                        <div>{med.strength}</div>
                        <span style={{
                          display: 'inline-block',
                          marginTop: '3px',
                          padding: '1px 6px',
                          borderRadius: '4px',
                          fontSize: '0.7rem',
                          fontWeight: 600,
                          backgroundColor: '#F1F5F9',
                          color: '#334155',
                        }}>
                          {med.strength_level || 'Medium'}
                        </span>
                      </td>
                      <td style={{ padding: '12px 16px', color: '#334155', fontWeight: 500 }}>
                        {med.dosage_form}
                      </td>
                      <td style={{ padding: '12px 16px', color: '#475569', maxWidth: '240px', fontSize: '0.78rem' }}>
                        {med.dosage_instructions && (
                          <div title={med.dosage_instructions} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            <strong>Dose:</strong> {med.dosage_instructions}
                          </div>
                        )}
                        {med.usage_instructions && (
                          <div title={med.usage_instructions} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            <strong>Use:</strong> {med.usage_instructions}
                          </div>
                        )}
                        {med.side_effects_precautions && (
                          <div title={med.side_effects_precautions} style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: '#9A3412' }}>
                            <strong>Warn:</strong> {med.side_effects_precautions}
                          </div>
                        )}
                        {tags.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px', marginTop: '4px' }}>
                            {tags.slice(0, 3).map((tag) => (
                              <span
                                key={tag}
                                style={{
                                  padding: '1px 6px',
                                  borderRadius: '999px',
                                  backgroundColor: '#EFF6FF',
                                  color: '#1D4ED8',
                                  fontSize: '0.68rem',
                                  fontWeight: 600,
                                }}
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}
                        {!med.dosage_instructions && !med.usage_instructions && !med.side_effects_precautions && tags.length === 0 && (
                          <span style={{ color: '#94A3B8' }}>—</span>
                        )}
                      </td>
                      <td style={{ padding: '12px 16px' }}>
                        <span style={{
                          fontWeight: 700,
                          fontSize: '0.95rem',
                          color: isOutOfStock ? '#DC2626' : isLowStock ? '#D97706' : '#0F766E'
                        }}>
                          {item.quantity !== null ? item.quantity : 0}
                        </span>
                      </td>
                      <td style={{ padding: '12px 16px', fontWeight: 600, color: '#1E293B' }}>
                        {(() => {
                          const effDiscount = Number(item.discount_percentage || 0);
                          const origPrice = item.original_price ?? item.price;
                          const discPrice = item.discounted_price ?? item.price;
                          if (effDiscount > 0 && origPrice && Number(origPrice) > 0) {
                            return (
                              <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                                <span style={{ color: '#047857', fontWeight: 700 }}>
                                  ₹{Number(discPrice).toFixed(2)}
                                </span>
                                <span style={{ fontSize: '0.74rem', color: '#94A3B8', textDecoration: 'line-through' }}>
                                  MRP ₹{Number(origPrice).toFixed(2)}
                                </span>
                              </div>
                            );
                          }
                          return item.price ? `₹${Number(item.price).toFixed(2)}` : '₹0.00';
                        })()}
                      </td>
                      <td style={{ padding: '12px 16px' }}>
                        {Number(item.discount_percentage || 0) > 0 ? (
                          <span style={{
                            display: 'inline-block',
                            padding: '2px 8px',
                            borderRadius: '999px',
                            fontSize: '0.74rem',
                            fontWeight: 700,
                            backgroundColor: '#ECFDF5',
                            color: '#047857',
                            border: '1px solid #6EE7B7',
                            whiteSpace: 'nowrap',
                          }}>
                            {Number(item.discount_percentage)}% OFF
                            {item.discount_override !== null && item.discount_override !== undefined ? ' (Item)' : ' (Store)'}
                          </span>
                        ) : (
                          <span style={{ color: '#94A3B8', fontSize: '0.8rem' }}>0%</span>
                        )}
                      </td>
                      <td style={{ padding: '12px 16px' }}>
                        <span style={{
                          padding: '3px 8px',
                          borderRadius: '999px',
                          fontSize: '0.75rem',
                          fontWeight: 700,
                          backgroundColor: isAvailable ? '#ECFDF5' : isLowStock ? '#FFFBEB' : '#FEF2F2',
                          color: isAvailable ? '#065F46' : isLowStock ? '#92400E' : '#991B1B',
                          border: `1px solid ${isAvailable ? '#A7F3D0' : isLowStock ? '#FDE68A' : '#FECDD3'}`
                        }}>
                          {item.availability_label || item.availability_status}
                        </span>
                      </td>
                      <td style={{ padding: '12px 16px', textAlign: 'right' }}>
                        <button
                          onClick={() => {
                            setEditingItem(item);
                            setEditQuantity(item.quantity !== null ? item.quantity : '');
                            setEditPrice(item.price !== null ? item.price : '');
                            setEditDiscount(
                              item.discount_override !== null && item.discount_override !== undefined
                                ? String(item.discount_override)
                                : ''
                            );
                            setEditDosageForm(med.dosage_form || 'Tablet');
                            setEditStrengthLevel(med.strength_level || 'Medium');
                            setEditDosageInstructions(med.dosage_instructions || '');
                            setEditUsageInstructions(med.usage_instructions || '');
                            setEditSideEffects(med.side_effects_precautions || '');
                            setEditSymptomTags(Array.isArray(med.symptom_tags) ? med.symptom_tags.join(', ') : '');
                          }}
                          style={{
                            padding: '4px 10px',
                            marginRight: '6px',
                            backgroundColor: '#FFFFFF',
                            color: 'var(--color-navy-700, #123047)',
                            border: '1px solid #CBD5E1',
                            borderRadius: '6px',
                            fontSize: '0.8rem',
                            fontWeight: 600,
                            cursor: 'pointer'
                          }}
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => handleDeleteStock(item.id, med.generic_name)}
                          style={{
                            padding: '4px 8px',
                            backgroundColor: '#FEF2F2',
                            color: '#B91C1C',
                            border: '1px solid #FECDD3',
                            borderRadius: '6px',
                            fontSize: '0.8rem',
                            fontWeight: 600,
                            cursor: 'pointer'
                          }}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* =====================================================================
          MODAL 1: ADD / REGISTER PHARMACY
          ===================================================================== */}
      {showPharmacyModal && (
        <div className="responsive-modal-overlay" style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(15, 23, 42, 0.45)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 9999, padding: '16px'
        }}>
          <div className="responsive-modal-window" style={{
            backgroundColor: '#FFFFFF',
            borderRadius: '16px',
            maxWidth: '540px',
            width: '100%',
            padding: 'clamp(20px, 3.5vw, 28px)',
            boxShadow: '0 20px 40px rgba(0, 0, 0, 0.15)',
            maxHeight: '90vh',
            overflowY: 'auto'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '18px' }}>
              <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)' }}>
                {pharmacy ? 'Edit Pharmacy Details' : 'Register Pharmacy Establishment'}
              </h3>
              <button
                onClick={() => setShowPharmacyModal(false)}
                style={{ background: 'none', border: 'none', fontSize: '1.4rem', color: '#64748B', cursor: 'pointer', padding: '4px 8px' }}
                aria-label="Close modal"
              >
                ×
              </button>
            </div>

            <form onSubmit={handleSavePharmacy}>
              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                  Pharmacy Trading Name *
                </label>
                <input
                  type="text"
                  placeholder="e.g. MedPlus Pharmacy"
                  value={pharmacyFormData.name}
                  onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, name: e.target.value })}
                  required
                  style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px', marginBottom: '14px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Drug License Number *
                  </label>
                  <input
                    type="text"
                    placeholder="DL-KA-2024-88991"
                    value={pharmacyFormData.license_number}
                    onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, license_number: e.target.value })}
                    required
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Contact Phone
                  </label>
                  <input
                    type="tel"
                    placeholder="+91 99887 76655"
                    value={pharmacyFormData.contact_number}
                    onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, contact_number: e.target.value })}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
              </div>

              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                  Street Address
                </label>
                <input
                  type="text"
                  placeholder="Building No, 1st Main Road"
                  value={pharmacyFormData.address}
                  onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, address: e.target.value })}
                  style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: '12px', marginBottom: '22px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Area / Locality
                  </label>
                  <input
                    type="text"
                    placeholder="Indiranagar"
                    value={pharmacyFormData.area}
                    onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, area: e.target.value })}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    City
                  </label>
                  <input
                    type="text"
                    placeholder="Bengaluru"
                    value={pharmacyFormData.city}
                    onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, city: e.target.value })}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    PIN Code
                  </label>
                  <input
                    type="text"
                    placeholder="560038"
                    value={pharmacyFormData.pin_code}
                    onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, pin_code: e.target.value })}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label htmlFor="pharm-discount-input" style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Store Discount (%)
                  </label>
                  <input
                    id="pharm-discount-input"
                    aria-label="Store Discount (%)"
                    type="number"
                    min="0"
                    max="90"
                    step="0.5"
                    placeholder="e.g. 15"
                    value={pharmacyFormData.discount_percentage}
                    onChange={(e) => setPharmacyFormData({ ...pharmacyFormData, discount_percentage: e.target.value })}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => setShowPharmacyModal(false)}
                  style={{ padding: '10px 18px', minHeight: '44px', backgroundColor: '#F1F5F9', color: '#334155', border: '1px solid #CBD5E1', borderRadius: '8px', fontSize: '0.88rem', cursor: 'pointer' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  style={{ padding: '10px 22px', minHeight: '44px', backgroundColor: 'var(--color-teal-600, #0F766E)', color: '#FFFFFF', border: 'none', borderRadius: '8px', fontSize: '0.88rem', fontWeight: 600, cursor: 'pointer' }}
                >
                  Save Pharmacy
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =====================================================================
          MODAL 2: BULK EXCEL / CSV STOCK IMPORT
          ===================================================================== */}
      {showBulkModal && (
        <div className="responsive-modal-overlay" style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(15, 23, 42, 0.45)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 9999, padding: '16px'
        }}>
          <div className="responsive-modal-window" style={{
            backgroundColor: '#FFFFFF',
            borderRadius: '16px',
            maxWidth: '680px',
            width: '100%',
            padding: 'clamp(20px, 3.5vw, 28px)',
            boxShadow: '0 20px 40px rgba(0, 0, 0, 0.15)',
            maxHeight: '90vh',
            overflowY: 'auto'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)' }}>
                  Import Stock from Excel / CSV
                </h3>
                <p style={{ margin: '3px 0 0 0', fontSize: '0.85rem', color: '#64748B' }}>
                  Upload a spreadsheet or paste comma-separated stock rows
                </p>
              </div>
              <button
                onClick={() => setShowBulkModal(false)}
                style={{ background: 'none', border: 'none', fontSize: '1.4rem', color: '#64748B', cursor: 'pointer', padding: '4px 8px' }}
                aria-label="Close modal"
              >
                ×
              </button>
            </div>

            {bulkError && (
              <div role="alert" style={{
                backgroundColor: '#FEF2F2',
                border: '1px solid #FCA5A5',
                color: '#B91C1C',
                padding: '10px 14px',
                borderRadius: '8px',
                fontSize: '0.88rem',
                marginBottom: '16px'
              }}>
                {bulkError}
              </div>
            )}

            {/* Template Download Row */}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '12px 16px',
              backgroundColor: '#F8FAFC',
              borderRadius: '8px',
              border: '1px solid #E2E8F0',
              marginBottom: '18px',
              flexWrap: 'wrap',
              gap: '10px'
            }}>
              <div>
                <span style={{ fontSize: '0.88rem', fontWeight: 600, color: 'var(--color-navy-800, #123047)' }}>
                  Excel (.xlsx) / CSV Template Format:
                </span>
                <p style={{ margin: '2px 0 0 0', fontSize: '0.78rem', color: '#64748B' }}>
                  Includes Tablet, Syrup, and Cream examples with dosage, usage, precautions, and symptom tags.
                </p>
              </div>
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => handleDownloadSampleCsv('csv')}
                  style={{
                    padding: '9px 12px',
                    minHeight: '40px',
                    backgroundColor: '#FFFFFF',
                    color: 'var(--color-teal-700, #0F766E)',
                    border: '1px solid #99F6E4',
                    borderRadius: '6px',
                    fontSize: '0.8rem',
                    fontWeight: 600,
                    cursor: 'pointer'
                  }}
                >
                  Download CSV Template
                </button>
                <button
                  type="button"
                  onClick={() => handleDownloadSampleCsv('xlsx')}
                  style={{
                    padding: '9px 12px',
                    minHeight: '40px',
                    backgroundColor: '#F0FDFA',
                    color: 'var(--color-teal-700, #0F766E)',
                    border: '1px solid #5EEAD4',
                    borderRadius: '6px',
                    fontSize: '0.8rem',
                    fontWeight: 600,
                    cursor: 'pointer'
                  }}
                >
                  Download Excel (.xlsx)
                </button>
              </div>
            </div>

            {/* File Selector */}
            <div style={{ marginBottom: '16px' }}>
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv, .xlsx, .txt, text/csv, application/vnd.openxmlformats-officedocument.spreadsheetml.sheet, application/vnd.ms-excel"
                onChange={handleFileUpload}
                style={{ display: 'none' }}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                style={{
                  width: '100%',
                  padding: '16px',
                  minHeight: '60px',
                  border: '2px dashed #CBD5E1',
                  borderRadius: '10px',
                  backgroundColor: '#F8FAFC',
                  cursor: 'pointer',
                  textAlign: 'center',
                  color: 'var(--color-navy-800, #123047)'
                }}
              >
                <div style={{ fontWeight: 600, fontSize: '0.95rem', marginBottom: '4px' }}>
                  {selectedBulkFile ? `Selected: ${selectedBulkFile.name}` : 'Click to select CSV or Excel (.xlsx) file'}
                </div>
                <div style={{ fontSize: '0.8rem', color: '#64748B' }}>
                  Supports .xlsx and .csv spreadsheets, or paste CSV rows below
                </div>
              </button>
            </div>

            {/* Paste Box */}
            <div style={{ marginBottom: '18px' }}>
              <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '6px' }}>
                Paste CSV Rows or Edit:
              </label>
              <textarea
                rows="6"
                placeholder={'Paracetamol, Crocin, 500mg, Tablet, Strip of 10, 100, 25.00\nAmoxicillin, Novamox, 500mg, Capsule, Strip of 10, 50, 65.00'}
                value={bulkCsvText}
                onChange={(e) => handleBulkTextChange(e.target.value)}
                style={{
                  width: '100%',
                  padding: '10px',
                  borderRadius: '8px',
                  border: '1px solid #CBD5E1',
                  fontFamily: 'monospace',
                  fontSize: '16px',
                  boxSizing: 'border-box'
                }}
              />
            </div>

            {/* Parsed Rows Preview */}
            {parsedBulkItems.length > 0 && (
              <div style={{ marginBottom: '18px' }}>
                <div style={{ fontSize: '0.85rem', fontWeight: 600, color: '#047857', marginBottom: '6px' }}>
                  Detected {parsedBulkItems.length} valid medicine rows ready to import:
                </div>
                <div className="responsive-table-scroll" style={{ maxHeight: '140px', overflowY: 'auto', overflowX: 'auto', border: '1px solid #E2E8F0', borderRadius: '6px' }}>
                  <table style={{ width: '100%', minWidth: '400px', borderCollapse: 'collapse', fontSize: '0.8rem', textAlign: 'left' }}>
                    <thead>
                      <tr style={{ backgroundColor: '#F1F5F9' }}>
                        <th style={{ padding: '6px 8px' }}>Medicine</th>
                        <th style={{ padding: '6px 8px' }}>Strength</th>
                        <th style={{ padding: '6px 8px' }}>Form</th>
                        <th style={{ padding: '6px 8px' }}>Qty</th>
                        <th style={{ padding: '6px 8px' }}>Price</th>
                      </tr>
                    </thead>
                    <tbody>
                      {parsedBulkItems.map((row, idx) => (
                        <tr key={idx} style={{ borderBottom: '1px solid #F1F5F9' }}>
                          <td style={{ padding: '6px 8px', fontWeight: 600 }}>{row.generic_name}</td>
                          <td style={{ padding: '6px 8px' }}>{row.strength}</td>
                          <td style={{ padding: '6px 8px' }}>{row.dosage_form}</td>
                          <td style={{ padding: '6px 8px' }}>{row.quantity}</td>
                          <td style={{ padding: '6px 8px' }}>₹{row.price}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', flexWrap: 'wrap' }}>
              <button
                type="button"
                onClick={() => setShowBulkModal(false)}
                style={{ padding: '10px 18px', minHeight: '44px', backgroundColor: '#F1F5F9', color: '#334155', border: '1px solid #CBD5E1', borderRadius: '8px', fontSize: '0.88rem', cursor: 'pointer' }}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleBulkImportSubmit}
                disabled={isSubmittingBulk}
                style={{
                  padding: '10px 22px',
                  minHeight: '44px',
                  backgroundColor: 'var(--color-teal-600, #0F766E)',
                  color: '#FFFFFF',
                  borderRadius: '8px',
                  border: 'none',
                  fontWeight: 600,
                  fontSize: '0.88rem',
                  cursor: isSubmittingBulk ? 'not-allowed' : 'pointer'
                }}
              >
                {isSubmittingBulk ? 'Importing Rows...' : selectedBulkFile ? `Upload & Import ${selectedBulkFile.name}` : `Import ${parsedBulkItems.length || ''} Stock Records`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* =====================================================================
          MODAL 3: ADD SINGLE MEDICINE STOCK
          ===================================================================== */}
      {showAddSingleModal && (
        <div className="responsive-modal-overlay" style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(15, 23, 42, 0.45)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 9999, padding: '16px'
        }}>
          <div className="responsive-modal-window" style={{
            backgroundColor: '#FFFFFF',
            borderRadius: '16px',
            maxWidth: '520px',
            width: '100%',
            padding: 'clamp(20px, 3.5vw, 28px)',
            boxShadow: '0 20px 40px rgba(0, 0, 0, 0.15)',
            maxHeight: '90vh',
            overflowY: 'auto'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '18px' }}>
              <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)' }}>
                Add Medicine to Stock
              </h3>
              <button
                onClick={() => setShowAddSingleModal(false)}
                style={{ background: 'none', border: 'none', fontSize: '1.4rem', color: '#64748B', cursor: 'pointer', padding: '4px 8px' }}
                aria-label="Close modal"
              >
                ×
              </button>
            </div>

            {singleModalError && (
              <div role="alert" style={{
                backgroundColor: '#FEF2F2',
                border: '1px solid #FCA5A5',
                color: '#B91C1C',
                padding: '10px 12px',
                borderRadius: '8px',
                fontSize: '0.85rem',
                marginBottom: '16px'
              }}>
                {singleModalError}
              </div>
            )}

            <form onSubmit={handleAddSingleSubmit}>
              {/* Option A: Search Formulary */}
              <div style={{ marginBottom: '16px' }}>
                <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '6px' }}>
                  Select from Catalogue or Enter Custom Formulation:
                </label>
                <input
                  type="text"
                  placeholder="Type to filter catalogue (e.g. Paracetamol, Novamox)..."
                  value={catalogSearch}
                  onChange={(e) => setCatalogSearch(e.target.value)}
                  style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', marginBottom: '6px', boxSizing: 'border-box' }}
                />

                <div style={{ maxHeight: '130px', overflowY: 'auto', border: '1px solid #E2E8F0', borderRadius: '6px', backgroundColor: '#F8FAFC' }}>
                  {catalogMedicines.map((m) => {
                    const isSel = selectedMedicine?.id === m.id;
                    return (
                      <div
                        key={m.id}
                        onClick={() => {
                          setSelectedMedicine(m);
                          setCustomMedName('');
                        }}
                        style={{
                          padding: '7px 12px',
                          borderBottom: '1px solid #F1F5F9',
                          cursor: 'pointer',
                          backgroundColor: isSel ? 'var(--color-mint-50, #ECFDF5)' : '#FFFFFF',
                          color: isSel ? 'var(--color-teal-800, #0F766E)' : 'inherit',
                          fontWeight: isSel ? 600 : 400,
                          fontSize: '0.85rem'
                        }}
                      >
                        {m.display_name} ({m.pack_size || 'Standard'})
                      </div>
                    );
                  })}
                </div>
              </div>

              {selectedMedicine ? (
                <div style={{
                  padding: '10px 12px',
                  backgroundColor: 'var(--color-mint-50, #ECFDF5)',
                  border: '1px solid #A7F3D0',
                  borderRadius: '6px',
                  marginBottom: '16px',
                  fontSize: '0.85rem',
                  color: 'var(--color-teal-800, #0F766E)'
                }}>
                  Selected Catalogue Item: <strong>{selectedMedicine.display_name}</strong>
                  <button
                    type="button"
                    onClick={() => setSelectedMedicine(null)}
                    style={{ marginLeft: '10px', background: 'none', border: 'none', color: '#B91C1C', cursor: 'pointer', textDecoration: 'underline', fontSize: '0.8rem' }}
                  >
                    Clear selection
                  </button>
                </div>
              ) : (
                <div style={{
                  padding: '14px',
                  backgroundColor: '#F8FAFC',
                  borderRadius: '8px',
                  border: '1px solid #E2E8F0',
                  marginBottom: '16px'
                }}>
                  <span style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--color-navy-800, #123047)' }}>
                    Or Add Custom / New Medicine:
                  </span>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '8px', marginTop: '8px' }}>
                    <input
                      type="text"
                      aria-label="Custom Generic Name"
                      placeholder="Generic Name * (e.g. Cefixime)"
                      value={customMedName}
                      onChange={(e) => setCustomMedName(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px' }}
                    />
                    <input
                      type="text"
                      aria-label="Custom Brand Name"
                      placeholder="Brand Name (e.g. Taxim-O)"
                      value={customBrandName}
                      onChange={(e) => setCustomBrandName(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px' }}
                    />
                    <select
                      aria-label="Dosage Form"
                      value={customDosage}
                      onChange={(e) => setCustomDosage(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px', backgroundColor: '#FFFFFF' }}
                    >
                      {DOSAGE_FORMS.map((form) => (
                        <option key={form} value={form}>{form}</option>
                      ))}
                    </select>
                    <input
                      type="text"
                      aria-label="Custom Strength"
                      placeholder="Strength (e.g. 200mg)"
                      value={customStrength}
                      onChange={(e) => setCustomStrength(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px' }}
                    />
                    <select
                      aria-label="Strength Level"
                      value={customStrengthLevel}
                      onChange={(e) => setCustomStrengthLevel(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px', backgroundColor: '#FFFFFF' }}
                    >
                      {STRENGTH_LEVELS.map((lvl) => (
                        <option key={lvl} value={lvl}>Strength: {lvl}</option>
                      ))}
                    </select>
                    <input
                      type="text"
                      aria-label="Custom Pack Size"
                      placeholder="Pack Size (e.g. Strip of 10)"
                      value={customPackSize}
                      onChange={(e) => setCustomPackSize(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px' }}
                    />
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '8px', marginTop: '8px' }}>
                    <input
                      type="text"
                      aria-label="Dosage Instructions"
                      placeholder="Dosage Instructions (e.g. 1 tablet twice daily)"
                      value={customDosageInstructions}
                      onChange={(e) => setCustomDosageInstructions(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px' }}
                    />
                    <input
                      type="text"
                      aria-label="Usage Instructions"
                      placeholder="Usage Instructions (e.g. Take after food / Shake well)"
                      value={customUsageInstructions}
                      onChange={(e) => setCustomUsageInstructions(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px' }}
                    />
                    <input
                      type="text"
                      aria-label="Side Effects and Precautions"
                      placeholder="Side Effects & Precautions"
                      value={customSideEffects}
                      onChange={(e) => setCustomSideEffects(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px' }}
                    />
                    <input
                      type="text"
                      aria-label="Symptom Tags"
                      placeholder="Symptom Tags (comma-separated, e.g. fever, cold, cough)"
                      value={customSymptomTags}
                      onChange={(e) => setCustomSymptomTags(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px' }}
                    />
                  </div>
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '12px', marginBottom: '22px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Stock Quantity *
                  </label>
                  <input
                    type="number"
                    min="0"
                    placeholder="e.g. 50"
                    value={addQuantity}
                    onChange={(e) => setAddQuantity(e.target.value)}
                    required
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Unit Selling Price (INR)
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    placeholder="e.g. 45.00"
                    value={addPrice}
                    onChange={(e) => setAddPrice(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label htmlFor="single-discount-input" style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Discount Override (%)
                  </label>
                  <input
                    id="single-discount-input"
                    aria-label="Discount Override (%)"
                    type="number"
                    min="0"
                    max="90"
                    step="0.5"
                    placeholder={`Store default (${Number(pharmacy?.discount_percentage || 0)}%)`}
                    value={addDiscount}
                    onChange={(e) => setAddDiscount(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '16px', boxSizing: 'border-box' }}
                  />
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => setShowAddSingleModal(false)}
                  style={{ padding: '10px 18px', minHeight: '44px', backgroundColor: '#F1F5F9', color: '#334155', border: '1px solid #CBD5E1', borderRadius: '8px', fontSize: '0.88rem', cursor: 'pointer' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmittingSingle}
                  style={{
                    padding: '10px 22px',
                    minHeight: '44px',
                    backgroundColor: 'var(--color-teal-600, #0F766E)',
                    color: '#FFFFFF',
                    border: 'none',
                    borderRadius: '8px',
                    fontSize: '0.88rem',
                    fontWeight: 600,
                    cursor: isSubmittingSingle ? 'not-allowed' : 'pointer'
                  }}
                >
                  {isSubmittingSingle ? 'Saving...' : 'Add to Sheet'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* =====================================================================
          MODAL 4: EDIT STOCK ROW
          ===================================================================== */}
      {editingItem && (
        <div className="responsive-modal-overlay" style={{
          position: 'fixed',
          top: 0, left: 0, right: 0, bottom: 0,
          backgroundColor: 'rgba(15, 23, 42, 0.45)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 9999, padding: '16px'
        }}>
          <div className="responsive-modal-window" style={{
            backgroundColor: '#FFFFFF',
            borderRadius: '16px',
            maxWidth: '440px',
            width: '100%',
            padding: 'clamp(20px, 3.5vw, 28px)',
            boxShadow: '0 20px 40px rgba(0, 0, 0, 0.15)'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <h3 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 700, color: 'var(--color-navy-800, #123047)' }}>
                Edit Stock: {editingItem.medicine_details?.generic_name}
              </h3>
              <button
                onClick={() => setEditingItem(null)}
                style={{ background: 'none', border: 'none', fontSize: '1.4rem', color: '#64748B', cursor: 'pointer', padding: '4px 8px' }}
                aria-label="Close modal"
              >
                ×
              </button>
            </div>

            <form onSubmit={handleUpdateStock}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '12px', marginBottom: '14px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Available Stock Quantity
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={editQuantity}
                    onChange={(e) => setEditQuantity(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Unit Selling Price (INR)
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={editPrice}
                    onChange={(e) => setEditPrice(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label htmlFor="edit-discount-input" style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Discount Override (%)
                  </label>
                  <input
                    id="edit-discount-input"
                    aria-label="Edit Discount Override (%)"
                    type="number"
                    min="0"
                    max="90"
                    step="0.5"
                    placeholder={`Store default (${Number(pharmacy?.discount_percentage || 0)}%)`}
                    value={editDiscount}
                    onChange={(e) => setEditDiscount(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px', boxSizing: 'border-box' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Dosage Form
                  </label>
                  <select
                    aria-label="Edit Dosage Form"
                    value={editDosageForm}
                    onChange={(e) => setEditDosageForm(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px', backgroundColor: '#FFFFFF', boxSizing: 'border-box' }}
                  >
                    {DOSAGE_FORMS.map((form) => (
                      <option key={form} value={form}>{form}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '0.85rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                    Strength Level
                  </label>
                  <select
                    aria-label="Edit Strength Level"
                    value={editStrengthLevel}
                    onChange={(e) => setEditStrengthLevel(e.target.value)}
                    style={{ width: '100%', padding: '9px 12px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '15px', backgroundColor: '#FFFFFF', boxSizing: 'border-box' }}
                  >
                    {STRENGTH_LEVELS.map((lvl) => (
                      <option key={lvl} value={lvl}>{lvl}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div style={{ marginBottom: '12px' }}>
                <label style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                  Dosage Instructions
                </label>
                <input
                  type="text"
                  value={editDosageInstructions}
                  onChange={(e) => setEditDosageInstructions(e.target.value)}
                  placeholder="Standard adult dosage guidance"
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px', boxSizing: 'border-box' }}
                />
              </div>

              <div style={{ marginBottom: '12px' }}>
                <label style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                  Usage Instructions
                </label>
                <input
                  type="text"
                  value={editUsageInstructions}
                  onChange={(e) => setEditUsageInstructions(e.target.value)}
                  placeholder="How to take or apply"
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px', boxSizing: 'border-box' }}
                />
              </div>

              <div style={{ marginBottom: '12px' }}>
                <label style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                  Side Effects & Precautions
                </label>
                <input
                  type="text"
                  value={editSideEffects}
                  onChange={(e) => setEditSideEffects(e.target.value)}
                  placeholder="Possible side effects and safety warnings"
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px', boxSizing: 'border-box' }}
                />
              </div>

              <div style={{ marginBottom: '20px' }}>
                <label style={{ display: 'block', fontSize: '0.82rem', fontWeight: 600, color: '#334155', marginBottom: '4px' }}>
                  Symptom Tags (comma-separated)
                </label>
                <input
                  type="text"
                  value={editSymptomTags}
                  onChange={(e) => setEditSymptomTags(e.target.value)}
                  placeholder="e.g. fever, cold, skin rash"
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid #CBD5E1', fontSize: '14px', boxSizing: 'border-box' }}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => setEditingItem(null)}
                  style={{ padding: '10px 16px', minHeight: '44px', backgroundColor: '#F1F5F9', color: '#334155', border: '1px solid #CBD5E1', borderRadius: '6px', fontSize: '0.85rem', cursor: 'pointer' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  style={{ padding: '10px 20px', minHeight: '44px', backgroundColor: 'var(--color-teal-600, #0F766E)', color: '#FFFFFF', border: 'none', borderRadius: '6px', fontSize: '0.85rem', fontWeight: 600, cursor: 'pointer' }}
                >
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
