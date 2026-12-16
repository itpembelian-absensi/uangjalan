import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import GlassCard from '../components/GlassCard';
import CustomerSearchSelect from '../components/CustomerSearchSelect';
import { apiFetch } from '../api';
import { useCrudWrite } from '../components/CrudWriteAccess';

const BOOKED_BY = [
  { id: 'company', label: 'Perusahaan' },
  { id: 'customer', label: 'Customer' },
];

const emptyForm = {
  date: '',
  provider_id: '',
  booked_by: 'company',
  customer_id: '',
  external_order_no: '',
  vehicle_plate: '',
  driver_name: '',
  ongkir: '',
  toll: '',
  remarks: '',
};

function localToday() {
  const d = new Date();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${month}-${day}`;
}

function formatRp(value) {
  const amount = Number(value) || 0;
  return `Rp ${amount.toLocaleString('id-ID', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  })}`;
}

function parseAmount(value) {
  if (value === '' || value == null) return 0;
  const amount = Number(value);
  return Number.isFinite(amount) ? amount : 0;
}

function toPayload(form) {
  const customerBooks = form.booked_by === 'customer';
  return {
    date: form.date,
    provider_id: Number(form.provider_id),
    booked_by: form.booked_by,
    customer_id: Number(form.customer_id),
    external_order_no: form.external_order_no.trim() || null,
    vehicle_plate: form.vehicle_plate.trim() || null,
    driver_name: form.driver_name.trim() || null,
    ongkir: customerBooks ? 0 : parseAmount(form.ongkir),
    toll: customerBooks ? 0 : parseAmount(form.toll),
    remarks: form.remarks.trim() || null,
  };
}

function formFromOrder(order) {
  return {
    date: order.date,
    provider_id: String(order.provider_id),
    booked_by: order.booked_by,
    customer_id: String(order.customer_id),
    external_order_no: order.external_order_no || '',
    vehicle_plate: order.vehicle_plate || '',
    driver_name: order.driver_name || '',
    ongkir: order.booked_by === 'customer' ? '' : String(order.ongkir ?? 0),
    toll: order.booked_by === 'customer' ? '' : String(order.toll ?? 0),
    remarks: order.remarks || '',
  };
}

const CourierOrderForm = () => {
  const { orderId } = useParams();
  const navigate = useNavigate();
  const canWrite = useCrudWrite();
  const isEdit = Boolean(orderId);
  const today = useMemo(() => localToday(), []);
  const [customers, setCustomers] = useState([]);
  const [providers, setProviders] = useState([]);
  const [form, setForm] = useState({ ...emptyForm, date: today });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(isEdit);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      apiFetch('/api/customers'),
      apiFetch('/api/courier-providers'),
      isEdit ? apiFetch(`/api/courier-orders/${orderId}`) : Promise.resolve(null),
    ])
      .then(([customerRows, providerRows, order]) => {
        if (cancelled) return;
        setCustomers(customerRows);
        setProviders(providerRows);
        if (order) {
          setForm(formFromOrder(order));
        } else {
          const firstActive = providerRows.find((item) => item.is_active !== false);
          setForm((current) => ({
            ...current,
            date: current.date || today,
            provider_id: firstActive ? String(firstActive.id) : '',
          }));
        }
        setError('');
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isEdit, orderId, today]);

  const customerBooks = form.booked_by === 'customer';
  const total = customerBooks ? 0 : parseAmount(form.ongkir) + parseAmount(form.toll);
  const providerOptions = providers.filter(
    (item) => item.is_active !== false || String(item.id) === String(form.provider_id),
  );

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.provider_id) {
      setError('Pilih penyedia. Tambahkan dulu di Master Penyedia jika daftarnya kosong.');
      return;
    }
    if (!form.customer_id) {
      setError('Pilih customer tujuan.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      await apiFetch(isEdit ? `/api/courier-orders/${orderId}` : '/api/courier-orders', {
        method: isEdit ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(toPayload(form)),
      });
      navigate('/courier-orders');
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{isEdit ? 'Ubah order kurir' : 'Input order kurir'}</h1>
          <p>Ongkir sesuai nominal order. Tol diisi dari nota. Tidak ada biaya lain.</p>
        </div>
        <Link to="/courier-orders" className="btn btn-secondary" style={{ textDecoration: 'none' }}>
          <ArrowLeft size={18} /> Kembali
        </Link>
      </div>

      {error && (
        <div style={{ marginBottom: '1rem', padding: '0.75rem 1rem', borderRadius: '8px', background: '#fef2f2', color: '#991b1b', border: '1px solid #fecaca' }}>
          {error}
        </div>
      )}

      <GlassCard>
        {loading ? (
          <p style={{ margin: 0, color: 'var(--text-secondary)' }}>Memuat data...</p>
        ) : (
          <form onSubmit={handleSubmit}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0 1.25rem' }}>
              <div className="form-group">
                <label className="form-label">Tanggal</label>
                <input
                  type="date"
                  className="form-input"
                  value={form.date}
                  onChange={(e) => setForm({ ...form, date: e.target.value })}
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">Penyedia</label>
                <select
                  className="form-input"
                  value={form.provider_id}
                  onChange={(e) => setForm({ ...form, provider_id: e.target.value })}
                  required
                >
                  <option value="">Pilih penyedia</option>
                  {providerOptions.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}{item.is_active === false ? ' (nonaktif)' : ''}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Yang memesan</label>
                <select
                  className="form-input"
                  value={form.booked_by}
                  onChange={(e) => setForm({
                    ...form,
                    booked_by: e.target.value,
                    ongkir: e.target.value === 'customer' ? '' : form.ongkir,
                    toll: e.target.value === 'customer' ? '' : form.toll,
                  })}
                >
                  {BOOKED_BY.map((item) => (
                    <option key={item.id} value={item.id}>{item.label}</option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Customer</label>
                <CustomerSearchSelect
                  customers={customers}
                  value={form.customer_id}
                  onChange={(customerId) => setForm({ ...form, customer_id: customerId })}
                  placeholder="Pilih customer tujuan"
                />
              </div>
              <div className="form-group">
                <label className="form-label">Nomor order</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="Nomor di aplikasi penyedia"
                  value={form.external_order_no}
                  onChange={(e) => setForm({ ...form, external_order_no: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Plat nomor kendaraan</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="B 1234 ABC"
                  value={form.vehicle_plate}
                  onChange={(e) => setForm({ ...form, vehicle_plate: e.target.value.toUpperCase() })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Nama supir</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="Nama supir dari nota"
                  value={form.driver_name}
                  onChange={(e) => setForm({ ...form, driver_name: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Ongkir (Rp)</label>
                <input
                  type="number"
                  min="0"
                  step="1"
                  className="form-input"
                  placeholder="0"
                  value={customerBooks ? '' : form.ongkir}
                  disabled={customerBooks}
                  onChange={(e) => setForm({ ...form, ongkir: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Tol dari nota (Rp)</label>
                <input
                  type="number"
                  min="0"
                  step="1"
                  className="form-input"
                  placeholder="0"
                  value={customerBooks ? '' : form.toll}
                  disabled={customerBooks}
                  onChange={(e) => setForm({ ...form, toll: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Catatan</label>
                <input
                  type="text"
                  className="form-input"
                  value={form.remarks}
                  onChange={(e) => setForm({ ...form, remarks: e.target.value })}
                />
              </div>
            </div>
            <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
              {customerBooks
                ? 'Customer yang memesan: ongkir dan tol tetap 0, tidak masuk biaya perusahaan.'
                : `Total biaya perusahaan ${formatRp(total)}. Hanya ongkir order dan tol nota, tanpa biaya lain.`}
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem', marginTop: '1rem' }}>
              <Link to="/courier-orders" className="btn btn-secondary" style={{ textDecoration: 'none' }}>
                Batal
              </Link>
              {canWrite && (
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Menyimpan...' : isEdit ? 'Simpan perubahan' : 'Simpan order'}
                </button>
              )}
            </div>
          </form>
        )}
      </GlassCard>
    </div>
  );
};

export default CourierOrderForm;
