import React, { useEffect, useState } from 'react';
import { ImagePlus, Trash2, X } from 'lucide-react';
import { apiFetch } from '../api';

export const PHOTO_CATEGORIES = [
  { id: 'bukti_order', label: 'Bukti order' },
  { id: 'bukti_bayar', label: 'Bukti bayar' },
  { id: 'foto_barang', label: 'Foto barang' },
  { id: 'lain_lain', label: 'Lain-lain' },
];

const MAX_PHOTOS = 12;
const MAX_BYTES = 8 * 1024 * 1024;

export function photoCategoryLabel(id) {
  return PHOTO_CATEGORIES.find((item) => item.id === id)?.label || id;
}

export function photoUrl(orderId, photoId) {
  return `/api/courier-orders/${orderId}/photos/${photoId}`;
}

export async function uploadCourierPhotos(orderId, pending) {
  let latest = null;
  for (const item of pending) {
    const body = new FormData();
    body.append('files', item.file, item.file.name);
    body.append('category', item.category);
    if (item.caption.trim()) body.append('caption', item.caption.trim());
    latest = await apiFetch(`/api/courier-orders/${orderId}/photos`, { method: 'POST', body });
  }
  return latest;
}

const CourierOrderProofs = ({
  orderId,
  photos,
  pending,
  editable,
  uploading,
  onAdd,
  onRemovePending,
  onDeleteSaved,
  onUploadNow,
  showUploadNow,
}) => {
  const [category, setCategory] = useState('bukti_order');
  const [caption, setCaption] = useState('');
  const [localError, setLocalError] = useState('');
  const [viewer, setViewer] = useState(null);

  useEffect(() => {
    if (!viewer) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape') setViewer(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [viewer]);

  const handleFiles = (event) => {
    const selected = Array.from(event.target.files || []);
    event.target.value = '';
    if (!selected.length) return;
    const room = MAX_PHOTOS - photos.length - pending.length;
    if (room <= 0) {
      setLocalError(`Satu order paling banyak ${MAX_PHOTOS} foto.`);
      return;
    }
    const accepted = [];
    for (const file of selected) {
      if (accepted.length >= room) break;
      if (!file.type.startsWith('image/')) {
        setLocalError('Foto harus JPG, PNG, WEBP, atau GIF.');
        return;
      }
      if (file.size > MAX_BYTES) {
        setLocalError(`"${file.name}" lebih dari 8 MB.`);
        return;
      }
      accepted.push({
        key: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2)}`,
        file,
        category,
        caption: caption.trim(),
        preview: URL.createObjectURL(file),
      });
    }
    if (selected.length > room) {
      setLocalError(`Hanya ${room} foto lagi yang bisa ditambahkan.`);
    } else {
      setLocalError('');
    }
    onAdd(accepted);
  };

  const empty = photos.length === 0 && pending.length === 0;

  return (
    <div style={{ marginTop: '1.25rem' }}>
      <div style={{ marginBottom: '0.75rem' }}>
        <h4 style={{ margin: 0, fontSize: '0.95rem' }}>Bukti foto</h4>
        <p style={{ margin: '0.25rem 0 0', color: 'var(--text-secondary)', fontSize: '0.85rem' }}>
          Unggah satu atau lebih foto: nota order, bukti bayar, barang, atau dokumen lain. Finance meninjau foto ini sebelum menyetujui.
        </p>
      </div>

      {editable && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.75rem', alignItems: 'end', marginBottom: '0.75rem' }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Jenis bukti</label>
            <select className="form-input" value={category} onChange={(e) => setCategory(e.target.value)}>
              {PHOTO_CATEGORIES.map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Keterangan</label>
            <input
              type="text"
              className="form-input"
              maxLength={200}
              placeholder="Opsional, misalnya nomor nota"
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
            />
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <label className="btn btn-secondary" style={{ margin: 0, cursor: 'pointer' }}>
              <ImagePlus size={16} /> Pilih foto
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp,image/gif"
                multiple
                onChange={handleFiles}
                style={{ display: 'none' }}
              />
            </label>
            {showUploadNow && (
              <button type="button" className="btn btn-primary" disabled={uploading || pending.length === 0} onClick={onUploadNow}>
                {uploading ? 'Mengunggah...' : 'Unggah sekarang'}
              </button>
            )}
          </div>
        </div>
      )}

      {localError && (
        <p style={{ margin: '0 0 0.75rem', color: '#991b1b', fontSize: '0.85rem' }}>{localError}</p>
      )}
      {pending.length > 0 && !showUploadNow && (
        <p style={{ margin: '0 0 0.75rem', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
          Foto ikut terunggah saat order disimpan. Bisa lebih dari satu.
        </p>
      )}

      {empty && (
        <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.9rem' }}>Belum ada foto bukti.</p>
      )}

      {!empty && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(148px, 1fr))', gap: '0.75rem' }}>
          {photos.map((photo) => {
            const src = orderId ? photoUrl(orderId, photo.id) : '';
            return (
              <figure key={photo.id} style={{ margin: 0, border: '1px solid #e2e8f0', borderRadius: '10px', overflow: 'hidden', background: '#fff' }}>
                <button
                  type="button"
                  onClick={() => setViewer({ src, alt: photo.original_name })}
                  style={{ display: 'block', width: '100%', padding: 0, border: 0, background: '#f8fafc', cursor: 'zoom-in' }}
                >
                  <img src={src} alt={photo.original_name} style={{ width: '100%', height: '110px', objectFit: 'cover', display: 'block' }} />
                </button>
                <figcaption style={{ padding: '0.45rem 0.55rem 0.55rem' }}>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700 }}>{photo.category_label || photoCategoryLabel(photo.category)}</div>
                  {photo.caption && (
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '0.15rem' }}>{photo.caption}</div>
                  )}
                  {editable && (
                    <button
                      type="button"
                      className="btn btn-danger"
                      style={{ marginTop: '0.4rem', padding: '0.2rem 0.45rem', fontSize: '0.75rem' }}
                      onClick={() => onDeleteSaved(photo)}
                    >
                      <Trash2 size={12} /> Hapus
                    </button>
                  )}
                </figcaption>
              </figure>
            );
          })}
          {pending.map((item) => (
            <figure key={item.key} style={{ margin: 0, border: '1px dashed #93c5fd', borderRadius: '10px', overflow: 'hidden', background: '#f8fafc' }}>
              <button
                type="button"
                onClick={() => setViewer({ src: item.preview, alt: item.file.name })}
                style={{ display: 'block', width: '100%', padding: 0, border: 0, background: 'transparent', cursor: 'zoom-in' }}
              >
                <img src={item.preview} alt={item.file.name} style={{ width: '100%', height: '110px', objectFit: 'cover', display: 'block' }} />
              </button>
              <figcaption style={{ padding: '0.45rem 0.55rem 0.55rem' }}>
                <div style={{ fontSize: '0.75rem', fontWeight: 700 }}>{photoCategoryLabel(item.category)}</div>
                <div style={{ fontSize: '0.72rem', color: '#1d4ed8', marginTop: '0.15rem' }}>Belum diunggah</div>
                {item.caption && (
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '0.15rem' }}>{item.caption}</div>
                )}
                {editable && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ marginTop: '0.4rem', padding: '0.2rem 0.45rem', fontSize: '0.75rem' }}
                    onClick={() => onRemovePending(item.key)}
                  >
                    <X size={12} /> Batal
                  </button>
                )}
              </figcaption>
            </figure>
          ))}
        </div>
      )}

      {viewer && (
        <div
          role="presentation"
          onClick={() => setViewer(null)}
          style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.72)', zIndex: 80, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.5rem' }}
        >
          <img
            src={viewer.src}
            alt={viewer.alt}
            style={{ maxWidth: 'min(960px, 100%)', maxHeight: '88vh', borderRadius: '8px', background: '#fff' }}
            onClick={(event) => event.stopPropagation()}
          />
        </div>
      )}
    </div>
  );
};

export default CourierOrderProofs;
