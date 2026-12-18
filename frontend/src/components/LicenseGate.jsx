import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { KeyRound, Copy, Check } from 'lucide-react';
import { apiFetch } from '../api';

const LicenseContext = createContext(null);

export function useLicense() {
  const ctx = useContext(LicenseContext);
  if (!ctx) {
    throw new Error('useLicense harus dipakai di dalam LicenseGate');
  }
  return ctx;
}

export default function LicenseGate({ children }) {
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState('');
  const [booting, setBooting] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const data = await apiFetch('/api/license/status');
      setStatus(data);
      setOffline('');
      return data;
    } catch (err) {
      setOffline(err.message || 'Tidak dapat terhubung ke server.');
      return null;
    } finally {
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 60000);
    return () => clearInterval(timer);
  }, [refresh]);

  const value = useMemo(() => status, [status]);

  if (booting) {
    return (
      <div className="login-page">
        <div className="login-card glass-panel">
          <p>Memeriksa lisensi...</p>
        </div>
      </div>
    );
  }

  if (!status && offline) {
    return (
      <div className="login-page">
        <div className="login-card glass-panel">
          <div className="alert-error">{offline}</div>
          <button type="button" className="btn btn-primary login-submit" onClick={refresh}>
            Coba lagi
          </button>
        </div>
      </div>
    );
  }

  if (!status?.ok && status?.enforced !== false) {
    return (
      <LicenseContext.Provider value={value}>
        <LicenseActivate status={status} onActivated={setStatus} />
      </LicenseContext.Provider>
    );
  }

  return <LicenseContext.Provider value={value}>{children}</LicenseContext.Provider>;
}

function LicenseActivate({ status, onActivated }) {
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const hardwareId = status?.hardware_id || '';

  const copyId = async () => {
    if (!hardwareId) return;
    try {
      await navigator.clipboard.writeText(hardwareId);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError('Salin Hardware ID secara manual.');
    }
  };

  const onFile = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const content = await file.text();
    setText(content);
    setError('');
  };

  const onSubmit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    setError('');
    try {
      const data = await apiFetch('/api/license/install', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ license_text: text }),
      });
      onActivated(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card license-card glass-panel">
        <div className="login-header">
          <div className="login-icon">
            <KeyRound size={28} />
          </div>
          <h1>Aktivasi Lisensi</h1>
          <p>Salin Hardware ID di bawah, lalu kirim ke penerbit lisensi. Pasang file lisensi yang dikirim kembali. File itu hanya berlaku di komputer ini.</p>
        </div>

        {error && <div className="alert-error">{error}</div>}
        {status?.message && <div className="alert-info">{status.message}</div>}

        <div className="license-id-block">
          <span className="license-id-label">Hardware ID</span>
          <div className="license-id">{hardwareId || 'Tidak terbaca'}</div>
          <button type="button" className="btn btn-secondary" onClick={copyId} disabled={!hardwareId}>
            {copied ? <Check size={16} /> : <Copy size={16} />}
            {copied ? 'Tersalin' : 'Salin Hardware ID'}
          </button>
        </div>

        <form onSubmit={onSubmit} className="login-form">
          <label>
            File lisensi
            <input className="login-input" type="file" accept=".lic,text/plain" onChange={onFile} />
          </label>
          <label>
            Atau tempel isi lisensi
            <textarea
              className="login-input license-paste"
              rows={5}
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="UP-LIC1"
              spellCheck={false}
            />
          </label>
          <button type="submit" className="btn btn-primary login-submit" disabled={submitting || text.trim().length < 20}>
            {submitting ? 'Memeriksa...' : 'Pasang lisensi'}
          </button>
        </form>
      </div>
    </div>
  );
}
