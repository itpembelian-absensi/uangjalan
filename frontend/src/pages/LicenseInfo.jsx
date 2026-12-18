import React, { useState } from 'react';
import { Check, Copy } from 'lucide-react';
import { useLicense } from '../components/LicenseGate';

function formatDate(value) {
  if (!value) return '—';
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('id-ID', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

function CopyableValue({ value, mono = false }) {
  const [copied, setCopied] = useState(false);
  const text = value || '—';

  const copy = async () => {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="license-info-value">
      <span className={mono ? 'license-info-mono' : undefined}>{text}</span>
      {value && (
        <button type="button" className="btn btn-secondary license-info-copy" onClick={copy}>
          {copied ? <Check size={14} /> : <Copy size={14} />}
          {copied ? 'Tersalin' : 'Salin'}
        </button>
      )}
    </div>
  );
}

export default function LicenseInfo() {
  const license = useLicense();
  const active = Boolean(license?.ok);
  const validity = !active
    ? '—'
    : license?.perpetual || !license?.expires_at
      ? 'Tanpa batas waktu'
      : formatDate(license.expires_at);

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Informasi Lisensi</h1>
          <p className="page-subtitle">Lisensi yang terpasang di komputer ini.</p>
        </div>
        <span className={`badge ${active ? 'badge-green' : 'badge-red'}`}>
          {active ? 'Aktif' : 'Tidak aktif'}
        </span>
      </div>

      <div className="glass-panel license-info-card">
        {license?.message && <p className="license-info-message">{license.message}</p>}
        <dl className="license-info-list">
          <div>
            <dt>Nomor lisensi</dt>
            <dd>
              <CopyableValue value={license?.license_id} mono />
            </dd>
          </div>
          <div>
            <dt>Nama pemegang</dt>
            <dd>{license?.customer_name || '—'}</dd>
          </div>
          <div>
            <dt>Tanggal terbit</dt>
            <dd>{formatDate(license?.issued_at)}</dd>
          </div>
          <div>
            <dt>Berlaku sampai</dt>
            <dd>{validity}</dd>
          </div>
          <div>
            <dt>Hardware ID</dt>
            <dd>
              <CopyableValue value={license?.hardware_id} mono />
            </dd>
          </div>
        </dl>
      </div>
    </div>
  );
}
