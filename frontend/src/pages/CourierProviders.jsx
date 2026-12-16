import React, { useEffect, useState } from 'react';
import { Edit2, Plus, Trash2 } from 'lucide-react';
import GlassCard from '../components/GlassCard';
import { apiFetch } from '../api';
import {
  CrudActionsCell,
  CrudActionsHeader,
  crudTableGridSpan,
  useCrudWrite,
} from '../components/CrudWriteAccess';

const emptyForm = () => ({ name: '', code: '', is_active: true });

const FormFields = ({ values, onChange }) => (
  <>
    <div className="form-group">
      <label className="form-label">Kode</label>
      <input
        type="text"
        className="form-input"
        placeholder="LM, DV, atau kosongkan agar otomatis"
        maxLength={8}
        value={values.code}
        onChange={(e) => onChange({ ...values, code: e.target.value.toUpperCase() })}
      />
      <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', margin: '0.35rem 0 0' }}>
        Dipakai di nomor order internal, misalnya LM atau DV.
      </p>
    </div>
    <div className="form-group">
      <label className="form-label">Nama penyedia</label>
      <input
        type="text"
        className="form-input"
        placeholder="Lalamove, Deliveree, GoSend"
        value={values.name}
        onChange={(e) => onChange({ ...values, name: e.target.value })}
        required
      />
    </div>
    <div className="form-group" style={{ marginBottom: 0 }}>
      <label className="form-label" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer', textTransform: 'none', letterSpacing: 0 }}>
        <input
          type="checkbox"
          checked={values.is_active !== false}
          onChange={(e) => onChange({ ...values, is_active: e.target.checked })}
        />
        Aktif
      </label>
    </div>
  </>
);

const CourierProviders = () => {
  const canWrite = useCrudWrite();
  const [items, setItems] = useState([]);
  const [form, setForm] = useState(emptyForm());
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [editId, setEditId] = useState(null);
  const [editForm, setEditForm] = useState(emptyForm());

  const fetchItems = async () => {
    try {
      const data = await apiFetch('/api/courier-providers');
      setItems(data);
      setError('');
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    fetchItems();
  }, []);

  const payloadFromForm = (values) => ({
    name: values.name.trim(),
    code: values.code.trim() || null,
    is_active: values.is_active !== false,
  });

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    setSaving(true);
    setError('');
    try {
      await apiFetch('/api/courier-providers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payloadFromForm(form)),
      });
      setForm(emptyForm());
      await fetchItems();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleEditSubmit = async (e) => {
    e.preventDefault();
    if (!editId || !editForm.name.trim()) return;
    setSaving(true);
    setError('');
    try {
      await apiFetch(`/api/courier-providers/${editId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payloadFromForm(editForm)),
      });
      setEditId(null);
      await fetchItems();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (row) => {
    if (!window.confirm(`Hapus penyedia "${row.name}"?`)) return;
    setError('');
    try {
      await apiFetch(`/api/courier-providers/${row.id}`, { method: 'DELETE' });
      await fetchItems();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Master Penyedia</h1>
          <p>Daftar jasa kirim yang bisa dipilih di order Lalamove, Deliveree, dan penyedia lain.</p>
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
            <GlassCard title="Tambah penyedia">
              <form onSubmit={handleSubmit}>
                <FormFields values={form} onChange={setForm} />
                <button type="submit" className="btn btn-primary" style={{ width: '100%', marginTop: '1rem' }} disabled={saving}>
                  <Plus size={18} /> {saving ? 'Menyimpan...' : 'Simpan penyedia'}
                </button>
              </form>
            </GlassCard>
          </div>
        )}

        <div style={{ gridColumn: `span ${crudTableGridSpan(canWrite)}` }}>
          <div className="table-container glass-panel" style={{ padding: 0 }}>
            <table className="glass-table" style={{ tableLayout: 'fixed' }}>
              <colgroup>
                <col style={{ width: '140px' }} />
                <col />
                <col style={{ width: '160px' }} />
                {canWrite && <col style={{ width: '140px' }} />}
              </colgroup>
              <thead>
                <tr>
                  <th>Kode</th>
                  <th>Nama</th>
                  <th>Status</th>
                  <CrudActionsHeader canWrite={canWrite} />
                </tr>
              </thead>
              <tbody>
                {items.map((row) => (
                  <tr key={row.id} style={row.is_active === false ? { opacity: 0.72 } : undefined}>
                    <td>{row.code}</td>
                    <td style={{ fontWeight: 500 }}>{row.name}</td>
                    <td>
                      {row.is_active !== false ? (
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
                        onClick={() => {
                          setEditId(row.id);
                          setEditForm({ name: row.name, code: row.code, is_active: row.is_active !== false });
                        }}
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        style={{ padding: '0.4rem 0.6rem' }}
                        onClick={() => handleDelete(row)}
                      >
                        <Trash2 size={16} />
                      </button>
                    </CrudActionsCell>
                  </tr>
                ))}
                {items.length === 0 && (
                  <tr>
                    <td colSpan={canWrite ? 4 : 3} style={{ textAlign: 'center', opacity: 0.6, padding: '1.5rem' }}>
                      Belum ada penyedia
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {editId && canWrite && (
        <div className="modal-overlay" onClick={() => setEditId(null)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <form onSubmit={handleEditSubmit}>
              <div className="modal-header">
                <h2>Ubah penyedia</h2>
              </div>
              <div className="modal-body">
                <FormFields values={editForm} onChange={setEditForm} />
              </div>
              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setEditId(null)}>
                  Batal
                </button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? 'Menyimpan...' : 'Simpan perubahan'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default CourierProviders;
