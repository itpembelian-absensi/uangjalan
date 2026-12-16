import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import GlassCard from '../components/GlassCard';
import CustomerSearchSelect from '../components/CustomerSearchSelect';
import { apiFetch } from '../api';

const BOOKED_BY = [
  { id: 'company', label: 'Perusahaan' },
  { id: 'customer', label: 'Customer' },
];

const GROUPS = [
  { id: 'day', label: 'Harian' },
  { id: 'week', label: 'Mingguan' },
  { id: 'month', label: 'Bulanan' },
];

function localToday() {
  const d = new Date();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${month}-${day}`;
}

function monthStart(isoDate) {
  return `${isoDate.slice(0, 7)}-01`;
}

function formatRp(value) {
  const amount = Number(value) || 0;
  return `Rp ${amount.toLocaleString('id-ID', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  })}`;
}

function UsageCells({ bucket }) {
  return (
    <>
      <td style={{ textAlign: 'right' }}>{bucket.order_count}</td>
      <td style={{ textAlign: 'right' }}>{bucket.company_count}</td>
      <td style={{ textAlign: 'right' }}>{bucket.customer_count}</td>
      <td style={{ textAlign: 'right' }}>{formatRp(bucket.ongkir)}</td>
      <td style={{ textAlign: 'right' }}>{formatRp(bucket.toll)}</td>
      <td style={{ textAlign: 'right', fontWeight: 600 }}>{formatRp(bucket.total)}</td>
    </>
  );
}

const CourierOrderReport = () => {
  const today = useMemo(() => localToday(), []);
  const [customers, setCustomers] = useState([]);
  const [providers, setProviders] = useState([]);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState('');
  const [fromDate, setFromDate] = useState(monthStart(today));
  const [toDate, setToDate] = useState(today);
  const [filterProvider, setFilterProvider] = useState('');
  const [filterBookedBy, setFilterBookedBy] = useState('');
  const [filterCustomer, setFilterCustomer] = useState('');
  const [group, setGroup] = useState('day');

  const query = useMemo(() => {
    const params = new URLSearchParams();
    if (fromDate) params.set('date_from', fromDate);
    if (toDate) params.set('date_to', toDate);
    if (filterProvider) params.set('provider_id', filterProvider);
    if (filterBookedBy) params.set('booked_by', filterBookedBy);
    if (filterCustomer) params.set('customer_id', filterCustomer);
    return params.toString();
  }, [fromDate, toDate, filterProvider, filterBookedBy, filterCustomer]);

  useEffect(() => {
    Promise.all([apiFetch('/api/customers'), apiFetch('/api/courier-providers')])
      .then(([customerRows, providerRows]) => {
        setCustomers(customerRows);
        setProviders(providerRows);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    apiFetch(`/api/courier-orders/summary?group=${group}&${query}`)
      .then((usage) => {
        setSummary(usage);
        setError('');
      })
      .catch((err) => setError(err.message));
  }, [query, group]);

  const summaryRows = [];
  (summary?.periods || []).forEach((period) => {
    (period.providers || []).forEach((bucket) => {
      if (!bucket.order_count) return;
      summaryRows.push({
        key: `${period.key}-${bucket.provider_id}`,
        label: period.label,
        provider: bucket.provider_name,
        bucket,
        strong: false,
      });
    });
    summaryRows.push({
      key: `${period.key}-all`,
      label: period.label,
      provider: 'Total',
      bucket: period.all,
      strong: true,
    });
  });

  const groupLabel = GROUPS.find((item) => item.id === group)?.label || '';

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Rekap pemakaian kurir</h1>
          <p>Pemakaian Lalamove, Deliveree, dan penyedia lain per hari, minggu, dan bulan.</p>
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

      <GlassCard style={{ marginBottom: '1.25rem' }}>
        <div style={{ display: 'flex', gap: '1rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
          <div className="form-group" style={{ marginBottom: 0, flex: '1 1 160px' }}>
            <label className="form-label">Dari tanggal</label>
            <input type="date" className="form-input" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
          </div>
          <div className="form-group" style={{ marginBottom: 0, flex: '1 1 160px' }}>
            <label className="form-label">Sampai tanggal</label>
            <input type="date" className="form-input" value={toDate} onChange={(e) => setToDate(e.target.value)} />
          </div>
          <div className="form-group" style={{ marginBottom: 0, flex: '1 1 160px' }}>
            <label className="form-label">Penyedia</label>
            <select className="form-input" value={filterProvider} onChange={(e) => setFilterProvider(e.target.value)}>
              <option value="">Semua</option>
              {providers.map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0, flex: '1 1 160px' }}>
            <label className="form-label">Pemesan</label>
            <select className="form-input" value={filterBookedBy} onChange={(e) => setFilterBookedBy(e.target.value)}>
              <option value="">Semua</option>
              {BOOKED_BY.map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0, flex: '1 1 220px' }}>
            <label className="form-label">Customer</label>
            <CustomerSearchSelect
              customers={customers}
              value={filterCustomer}
              onChange={setFilterCustomer}
              placeholder="Semua customer"
              compact
            />
          </div>
        </div>
      </GlassCard>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.75rem', marginBottom: '1.25rem' }}>
        {[
          ['Semua', summary?.all],
          ...((summary?.providers || []).map((item) => [item.provider_name, item])),
        ].map(([label, bucket]) => (
          <GlassCard key={label}>
            <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>{label}</div>
            <div style={{ fontSize: '1.25rem', fontWeight: 700, margin: '0.35rem 0' }}>
              {formatRp(bucket?.total)}
            </div>
            <div style={{ fontSize: '0.85rem' }}>
              {bucket?.order_count || 0} order · ongkir {formatRp(bucket?.ongkir)} · tol {formatRp(bucket?.toll)}
            </div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginTop: '0.25rem' }}>
              Perusahaan {bucket?.company_count || 0} · customer {bucket?.customer_count || 0}
            </div>
          </GlassCard>
        ))}
      </div>

      <GlassCard title={`Pemakaian ${groupLabel}`}>
        <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem' }}>
          {GROUPS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={group === item.id ? 'btn btn-primary' : 'btn btn-secondary'}
              onClick={() => setGroup(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="table-container" style={{ padding: 0 }}>
          <table className="glass-table">
            <thead>
              <tr>
                <th>Periode</th>
                <th>Penyedia</th>
                <th style={{ textAlign: 'right' }}>Order</th>
                <th style={{ textAlign: 'right' }}>Perusahaan</th>
                <th style={{ textAlign: 'right' }}>Customer</th>
                <th style={{ textAlign: 'right' }}>Ongkir</th>
                <th style={{ textAlign: 'right' }}>Tol</th>
                <th style={{ textAlign: 'right' }}>Total</th>
              </tr>
            </thead>
            <tbody>
              {summaryRows.map((row) => (
                <tr key={row.key} style={row.strong ? { background: 'var(--bg-secondary)' } : undefined}>
                  <td>{row.label}</td>
                  <td style={{ fontWeight: row.strong ? 700 : 500 }}>{row.provider}</td>
                  <UsageCells bucket={row.bucket} />
                </tr>
              ))}
              {summaryRows.length === 0 && (
                <tr>
                  <td colSpan={8} style={{ textAlign: 'center', opacity: 0.6, padding: '1.5rem' }}>
                    Belum ada order pada periode ini
                  </td>
                </tr>
              )}
            </tbody>
            {summary?.all && summaryRows.length > 0 && (
              <tfoot>
                <tr style={{ background: 'var(--bg-secondary)', fontWeight: 700 }}>
                  <td colSpan={2}>Total keseluruhan</td>
                  <UsageCells bucket={summary.all} />
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      </GlassCard>
    </div>
  );
};

export default CourierOrderReport;
