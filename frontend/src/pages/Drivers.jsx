import React, { useState, useEffect } from 'react';
import GlassCard from '../components/GlassCard';
import { Plus, Trash2, Edit2 } from 'lucide-react';
import { apiFetch } from '../api';
import {
  useCrudWrite,
  crudTableGridSpan,
  CrudActionsHeader,
  CrudActionsCell,
} from '../components/CrudWriteAccess';

const emptyForm = { name: '', phone: '', bank_name: '', bank_account: '', is_active: true };

const driverPayload = (form) => ({
  name: form.name.trim(),
  phone: form.phone.trim() || null,
  bank_name: form.bank_name?.trim() || null,
  bank_account: form.bank_account?.trim() || null,
  is_active: form.is_active !== false,
});

const Drivers = () => {
  const canWrite = useCrudWrite();
  const [drivers, setDrivers] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editId, setEditId] = useState(null);
  const [editForm, setEditForm] = useState(emptyForm);
  const [statusFilter, setStatusFilter] = useState('all');

  const fetchDrivers = async () => {
    try {
      const data = await apiFetch('/api/drivers');
      setDrivers(data);
      setError('');
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    fetchDrivers();
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) return;

    setSaving(true);
    setError('');
    try {
      await apiFetch('/api/drivers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(driverPayload(form)),
      });
      setForm(emptyForm);
      await fetchDrivers();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const openEdit = (driver) => {
    if (!canWrite) return;
    setEditId(driver.id);
    setEditForm({
      name: driver.name,
      phone: driver.phone || '',
      bank_name: driver.bank_name || '',
      bank_account: driver.bank_account || '',
      is_active: driver.is_active !== false,
    });
    setIsModalOpen(true);
  };

  const closeEdit = () => {
    setIsModalOpen(false);
    setEditId(null);
    setEditForm(emptyForm);
  };

  const handleEditSubmit = async (e) => {
    e.preventDefault();
    if (!editForm.name.trim() || !editId) return;

    setSaving(true);
    setError('');
    try {
      await apiFetch(`/api/drivers/${editId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(driverPayload(editForm)),
      });
      closeEdit();
      await fetchDrivers();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleToggleActive = async (driver) => {
    if (!canWrite) return;
    const nextActive = driver.is_active === false;
    const message = nextActive
      ? `Aktifkan kembali supir "${driver.name}"? Namanya akan muncul lagi di pilihan transaksi uang jalan.`
      : `Nonaktifkan supir "${driver.name}"? Supir ini tidak akan muncul di pilihan transaksi uang jalan baru. Riwayat transaksi tetap tersimpan.`;
    if (!window.confirm(message)) return;
    setError('');
    try {
      await apiFetch(`/api/drivers/${driver.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: driver.name,
          phone: driver.phone || null,
          bank_name: driver.bank_name || null,
          bank_account: driver.bank_account || null,
          is_active: nextActive,
        }),
      });
      await fetchDrivers();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDelete = async (driver) => {
    if (!window.confirm(`Hapus supir "${driver.name}"?`)) return;
    setError('');
    try {
      await apiFetch(`/api/drivers/${driver.id}`, { method: 'DELETE' });
      await fetchDrivers();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Drivers</h1>
          <p>Manage your drivers and fleet operators</p>
          <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', marginTop: '0.35rem' }}>
            Supir nonaktif tidak muncul di pilihan transaksi uang jalan baru. Riwayat transaksi tetap tersimpan.
          </p>
        </div>
      </div>

      {error && (
        <div style={{ marginBottom: '1rem', padding: '0.75rem 1rem', borderRadius: '8px', background: '#fef2f2', color: '#991b1b', border: '1px solid #fecaca' }}>
          {error}
        </div>
      )}

      <div className="grid-cols-3">
        {canWrite && (
        <div style={{ gridColumn: 'span 1' }}>
          <GlassCard title="Add New Driver">
            <form onSubmit={handleSubmit}>
              <div className="form-group">
                <label className="form-label">Driver Name</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="John Doe"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">Phone Number (Optional)</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="08123456789"
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Bank Name (Optional)</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="BCA, Mandiri, dll."
                  value={form.bank_name}
                  onChange={(e) => setForm({ ...form, bank_name: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label">Bank Account Number (Optional)</label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="1234567890"
                  value={form.bank_account}
                  onChange={(e) => setForm({ ...form, bank_account: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label className="form-label" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={form.is_active !== false}
                    onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
                  />
                  Aktif
                </label>
              </div>
              <button type="submit" className="btn btn-primary" style={{ width: '100%' }} disabled={saving}>
                <Plus size={18} /> {saving ? 'Saving...' : 'Add Driver'}
              </button>
            </form>
          </GlassCard>
        </div>
        )}

        <div style={{ gridColumn: `span ${crudTableGridSpan(canWrite)}` }}>
          <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
            {[
              { id: 'all', label: `Semua (${drivers.length})` },
              { id: 'active', label: `Aktif (${drivers.filter((d) => d.is_active !== false).length})` },
              { id: 'inactive', label: `Nonaktif (${drivers.filter((d) => d.is_active === false).length})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                className={statusFilter === tab.id ? 'btn btn-primary' : 'btn btn-secondary'}
                style={{ padding: '0.4rem 0.75rem', fontSize: '0.85rem' }}
                onClick={() => setStatusFilter(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <div className="table-container glass-panel" style={{ padding: 0 }}>
            <table className="glass-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Name</th>
                  <th>Phone</th>
                  <th>Bank Name</th>
                  <th>Account No</th>
                  <th>Status</th>
                  <CrudActionsHeader canWrite={canWrite} label="Actions" />
                </tr>
              </thead>
              <tbody>
                {drivers
                  .filter((d) => {
                    if (statusFilter === 'active') return d.is_active !== false;
                    if (statusFilter === 'inactive') return d.is_active === false;
                    return true;
                  })
                  .map((d) => (
                  <tr key={d.id} style={d.is_active === false ? { opacity: 0.72 } : undefined}>
                    <td>{d.id}</td>
                    <td style={{ fontWeight: 500 }}>{d.name}</td>
                    <td>{d.phone || '-'}</td>
                    <td>{d.bank_name || '-'}</td>
                    <td>{d.bank_account || '-'}</td>
                    <td>
                      {d.is_active !== false ? (
                        <span className="badge badge-green">Aktif</span>
                      ) : (
                        <span className="badge badge-red">Nonaktif</span>
                      )}
                    </td>
                    <CrudActionsCell canWrite={canWrite}>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: '0.4rem 0.6rem', marginRight: '0.35rem' }}
                        onClick={() => handleToggleActive(d)}
                        title={d.is_active === false ? 'Aktifkan' : 'Nonaktifkan'}
                      >
                        {d.is_active === false ? 'Aktifkan' : 'Nonaktifkan'}
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: '0.4rem 0.6rem', marginRight: '0.35rem' }}
                        onClick={() => openEdit(d)}
                        title="Edit"
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        style={{ padding: '0.4rem 0.6rem' }}
                        onClick={() => handleDelete(d)}
                        title="Delete"
                      >
                        <Trash2 size={16} />
                      </button>
                    </CrudActionsCell>
                  </tr>
                ))}
                {drivers.filter((d) => {
                  if (statusFilter === 'active') return d.is_active !== false;
                  if (statusFilter === 'inactive') return d.is_active === false;
                  return true;
                }).length === 0 && (
                  <tr>
                    <td colSpan={canWrite ? 7 : 6} style={{ textAlign: 'center', opacity: 0.5, padding: '2rem' }}>
                      No drivers found
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {isModalOpen && canWrite && (
        <div className="modal-overlay">
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <form onSubmit={handleEditSubmit}>
              <div className="modal-header">
                <h2>Edit Driver</h2>
              </div>
              <div className="modal-body">
                <div className="form-group">
                  <label className="form-label">Driver Name</label>
                  <input
                    type="text"
                    className="form-input"
                    value={editForm.name}
                    onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                    required
                    autoFocus
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Phone Number (Optional)</label>
                  <input
                    type="text"
                    className="form-input"
                    value={editForm.phone}
                    onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Bank Name (Optional)</label>
                  <input
                    type="text"
                    className="form-input"
                    value={editForm.bank_name}
                    onChange={(e) => setEditForm({ ...editForm, bank_name: e.target.value })}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Bank Account Number (Optional)</label>
                  <input
                    type="text"
                    className="form-input"
                    value={editForm.bank_account}
                    onChange={(e) => setEditForm({ ...editForm, bank_account: e.target.value })}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={editForm.is_active !== false}
                      onChange={(e) => setEditForm({ ...editForm, is_active: e.target.checked })}
                    />
                    Aktif (muncul di pilihan transaksi uang jalan)
                  </label>
                </div>
              </div>
              <div className="modal-footer" style={{ display: 'flex', gap: '0.5rem', justifyContent: 'flex-end' }}>
                <button type="button" className="btn btn-secondary" onClick={closeEdit}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Saving...' : 'Save'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default Drivers;
