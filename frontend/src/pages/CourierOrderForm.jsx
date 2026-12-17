import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, ChevronDown, ChevronUp, Plus, Trash2 } from 'lucide-react';
import GlassCard from '../components/GlassCard';
import CustomerSearchSelect from '../components/CustomerSearchSelect';
import { apiFetch } from '../api';
import { useCrudWrite } from '../components/CrudWriteAccess';

const BOOKED_BY = [
  { id: 'company', label: 'Perusahaan' },
  { id: 'customer', label: 'Customer' },
];

const emptyLine = () => ({ item_name: '', quantity: '1' });

const emptyStop = () => ({
  customer_id: '',
  so_number: '',
  entity_code: '',
  items: [emptyLine()],
});

const emptyForm = {
  date: '',
  provider_id: '',
  booked_by: 'company',
  stops: [emptyStop()],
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
    stops: form.stops.map((stop) => ({
      customer_id: Number(stop.customer_id),
      so_number: stop.so_number.trim(),
      entity_code: stop.entity_code.trim() || null,
      items: (stop.items || [])
        .filter((line) => line.item_name.trim())
        .map((line) => ({
          item_name: line.item_name.trim(),
          quantity: Number(String(line.quantity).replace(',', '.')),
        })),
    })),
    external_order_no: form.external_order_no.trim() || null,
    vehicle_plate: form.vehicle_plate.trim() || null,
    driver_name: form.driver_name.trim() || null,
    ongkir: customerBooks ? 0 : parseAmount(form.ongkir),
    toll: customerBooks ? 0 : parseAmount(form.toll),
    remarks: form.remarks.trim() || null,
  };
}

function stopsFromOrder(order) {
  const rows = [...(order.stops || [])].sort((a, b) => a.sort_order - b.sort_order);
  if (rows.length) {
    return rows.map((stop) => ({
      customer_id: String(stop.customer_id),
      so_number: stop.so_number || '',
      entity_code: stop.entity_code || '',
      items: stop.items?.length
        ? [...stop.items]
          .sort((a, b) => a.sort_order - b.sort_order)
          .map((line) => ({
            item_name: line.item_name || '',
            quantity: String(line.quantity ?? ''),
          }))
        : [emptyLine()],
    }));
  }
  if (order.customer_id) {
    return [{
      customer_id: String(order.customer_id),
      so_number: '',
      entity_code: '',
      items: [emptyLine()],
    }];
  }
  return [emptyStop()];
}

function formFromOrder(order) {
  return {
    date: order.date,
    provider_id: String(order.provider_id),
    booked_by: order.booked_by,
    stops: stopsFromOrder(order),
    external_order_no: order.external_order_no || '',
    vehicle_plate: order.vehicle_plate || '',
    driver_name: order.driver_name || '',
    ongkir: order.booked_by === 'customer' ? '' : String(order.ongkir ?? 0),
    toll: order.booked_by === 'customer' ? '' : String(order.toll ?? 0),
    remarks: order.remarks || '',
  };
}

function validateStops(stops) {
  const seen = new Set();
  for (const stop of stops) {
    if (!stop.customer_id) return 'Pilih customer tujuan.';
    const so = stop.so_number.trim();
    if (!so) return 'Nomor SO wajib diisi untuk setiap customer.';
    const key = `${stop.customer_id}|${so.toLowerCase()}`;
    if (seen.has(key)) {
      return 'Customer dengan nomor SO yang sama tidak boleh duplikat pada pengiriman ini.';
    }
    seen.add(key);
    const named = (stop.items || []).filter((line) => line.item_name.trim());
    if (!named.length) return 'Setiap customer wajib memiliki minimal 1 barang.';
    for (const line of named) {
      const qty = Number(String(line.quantity).replace(',', '.'));
      if (!Number.isFinite(qty) || qty <= 0) {
        return `Quantity barang "${line.item_name.trim()}" harus lebih dari 0.`;
      }
    }
  }
  return '';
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
  const soInputRefs = useRef([]);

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

  const updateStop = (index, patch) => {
    const stops = form.stops.map((stop, itemIndex) => (
      itemIndex === index ? { ...stop, ...patch } : stop
    ));
    setForm({ ...form, stops });
  };

  const addStop = () => setForm({ ...form, stops: [...form.stops, emptyStop()] });

  const removeStop = (index) => {
    const stops = form.stops.filter((_, itemIndex) => itemIndex !== index);
    setForm({ ...form, stops: stops.length ? stops : [emptyStop()] });
  };

  const updateStopLine = (stopIndex, lineIndex, patch) => {
    const stops = form.stops.map((stop, index) => {
      if (index !== stopIndex) return stop;
      const items = (stop.items || [emptyLine()]).map((line, itemIndex) => (
        itemIndex === lineIndex ? { ...line, ...patch } : line
      ));
      return { ...stop, items };
    });
    setForm({ ...form, stops });
  };

  const addStopLine = (stopIndex) => {
    const stops = form.stops.map((stop, index) => (
      index === stopIndex
        ? { ...stop, items: [...(stop.items || [emptyLine()]), emptyLine()] }
        : stop
    ));
    setForm({ ...form, stops });
  };

  const removeStopLine = (stopIndex, lineIndex) => {
    const stops = form.stops.map((stop, index) => {
      if (index !== stopIndex) return stop;
      const items = (stop.items || []).filter((_, itemIndex) => itemIndex !== lineIndex);
      return { ...stop, items: items.length ? items : [emptyLine()] };
    });
    setForm({ ...form, stops });
  };

  const moveStop = (index, direction) => {
    const next = index + direction;
    if (next < 0 || next >= form.stops.length) return;
    const stops = [...form.stops];
    [stops[index], stops[next]] = [stops[next], stops[index]];
    setForm({ ...form, stops });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.provider_id) {
      setError('Pilih penyedia. Tambahkan dulu di Master Penyedia jika daftarnya kosong.');
      return;
    }
    const stopError = validateStops(form.stops);
    if (stopError) {
      setError(stopError);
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
          <p>Satu pengiriman bisa untuk beberapa customer. Setiap customer punya nomor SO. Ongkir dan tol tetap dari nota, tanpa biaya lain.</p>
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

            <div style={{ marginTop: '0.5rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                <h4 style={{ margin: 0, fontSize: '0.95rem' }}>Customer tujuan</h4>
                {canWrite && (
                  <button type="button" className="btn btn-secondary" onClick={addStop} style={{ fontSize: '0.85rem' }}>
                    <Plus size={16} /> Customer
                  </button>
                )}
              </div>
              <div className="table-container" style={{ padding: 0 }}>
                <table className="glass-table" style={{ fontSize: '0.9rem' }}>
                  <thead>
                    <tr>
                      <th style={{ width: '48px' }}>#</th>
                      <th>Customer</th>
                      <th>Nomor SO</th>
                      <th>Kode Entity</th>
                      {canWrite && <th style={{ width: '120px' }}></th>}
                    </tr>
                  </thead>
                  <tbody>
                    {form.stops.map((stop, index) => (
                      <React.Fragment key={index}>
                      <tr className="route-stop-header-row">
                        <td rowSpan={2} style={{ verticalAlign: 'top' }}>{index + 1}</td>
                        <td>
                          <CustomerSearchSelect
                            customers={customers}
                            value={stop.customer_id}
                            onChange={(customerId) => updateStop(index, { customer_id: customerId })}
                            onAfterSelect={() => soInputRefs.current[index]?.focus()}
                            disabled={!canWrite || customers.length === 0}
                            placeholder="Pilih customer"
                            codeOnly
                            showNameBelow
                            compact
                          />
                        </td>
                        <td>
                          <input
                            ref={(element) => {
                              soInputRefs.current[index] = element;
                            }}
                            type="text"
                            className="form-input"
                            placeholder="Nomor SO"
                            value={stop.so_number}
                            disabled={!canWrite}
                            onChange={(e) => updateStop(index, { so_number: e.target.value })}
                          />
                        </td>
                        <td>
                          <input
                            type="text"
                            className="form-input"
                            placeholder="Kode Entity"
                            maxLength={64}
                            value={stop.entity_code || ''}
                            disabled={!canWrite}
                            onChange={(e) => updateStop(index, { entity_code: e.target.value })}
                          />
                        </td>
                        {canWrite && (
                          <td>
                            <div style={{ display: 'flex', gap: '0.25rem' }}>
                              <button
                                type="button"
                                className="btn btn-secondary"
                                style={{ padding: '0.25rem' }}
                                disabled={index === 0}
                                onClick={() => moveStop(index, -1)}
                                aria-label="Naikkan urutan"
                              >
                                <ChevronUp size={16} />
                              </button>
                              <button
                                type="button"
                                className="btn btn-secondary"
                                style={{ padding: '0.25rem' }}
                                disabled={index === form.stops.length - 1}
                                onClick={() => moveStop(index, 1)}
                                aria-label="Turunkan urutan"
                              >
                                <ChevronDown size={16} />
                              </button>
                              {form.stops.length > 1 && (
                                <button
                                  type="button"
                                  className="btn btn-danger"
                                  style={{ padding: '0.25rem' }}
                                  onClick={() => removeStop(index)}
                                  aria-label="Hapus customer"
                                >
                                  <Trash2 size={14} />
                                </button>
                              )}
                            </div>
                          </td>
                        )}
                      </tr>
                      <tr className="route-stop-lines-row">
                        <td colSpan={canWrite ? 4 : 3}>
                          <div className="route-stop-lines">
                            <div className="route-stop-lines-header">
                              <span>Barang yang dikirim</span>
                              {canWrite && (
                                <button
                                  type="button"
                                  className="btn btn-secondary"
                                  style={{ fontSize: '0.8rem', padding: '0.25rem 0.5rem' }}
                                  onClick={() => addStopLine(index)}
                                >
                                  <Plus size={14} /> Barang
                                </button>
                              )}
                            </div>
                            <table className="route-stop-lines-table">
                              <thead>
                                <tr>
                                  <th>Nama Barang</th>
                                  <th style={{ width: '120px' }}>Qty</th>
                                  {canWrite && <th style={{ width: '40px' }}></th>}
                                </tr>
                              </thead>
                              <tbody>
                                {(stop.items || [emptyLine()]).map((line, lineIndex) => (
                                  <tr key={lineIndex}>
                                    <td>
                                      <input
                                        type="text"
                                        className="form-input"
                                        placeholder="Nama barang"
                                        style={{ padding: '0.35rem 0.5rem', width: '100%' }}
                                        value={line.item_name || ''}
                                        disabled={!canWrite}
                                        onChange={(e) => updateStopLine(index, lineIndex, { item_name: e.target.value })}
                                      />
                                    </td>
                                    <td>
                                      <input
                                        type="number"
                                        className="form-input"
                                        min="0.001"
                                        step="any"
                                        placeholder="Qty"
                                        style={{ padding: '0.35rem 0.5rem', width: '100%' }}
                                        value={line.quantity ?? ''}
                                        disabled={!canWrite}
                                        onChange={(e) => updateStopLine(index, lineIndex, { quantity: e.target.value })}
                                      />
                                    </td>
                                    {canWrite && (
                                      <td>
                                        {(stop.items || []).length > 1 && (
                                          <button
                                            type="button"
                                            className="btn btn-danger"
                                            style={{ padding: '0.25rem' }}
                                            onClick={() => removeStopLine(index, lineIndex)}
                                            aria-label="Hapus barang"
                                          >
                                            <Trash2 size={14} />
                                          </button>
                                        )}
                                      </td>
                                    )}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </td>
                      </tr>
                      </React.Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', marginTop: '1rem' }}>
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
