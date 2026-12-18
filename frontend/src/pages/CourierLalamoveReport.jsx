import React, { useEffect, useMemo, useState } from 'react';
import { Download, FileText, Printer } from 'lucide-react';
import GlassCard from '../components/GlassCard';
import CustomerSearchSelect, { customerLabel } from '../components/CustomerSearchSelect';
import {
  exportCourierOrdersExcel,
  exportCourierOrdersPdf,
  printCourierOrders,
} from '../utils/courierOrderExport';
import { apiFetch } from '../api';

const BOOKED_BY = [
  { id: 'company', label: 'Perusahaan' },
  { id: 'customer', label: 'Customer' },
];

const FINANCE_STATUS = {
  pending: { label: 'Menunggu', className: 'badge-finance-pending' },
  approved: { label: 'Disetujui', className: 'badge-finance-paid' },
  rejected: { label: 'Ditolak', className: 'badge-finance-rejected' },
};

const GROUPS = [
  { id: 'day', label: 'Harian' },
  { id: 'week', label: 'Mingguan' },
  { id: 'month', label: 'Bulanan' },
];

const MONTHS = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];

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
  return `Rp ${amount.toLocaleString('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
}

function formatCompact(value) {
  const amount = Number(value) || 0;
  if (amount >= 1000000) return `${(amount / 1000000).toLocaleString('id-ID', { maximumFractionDigits: 1 })}jt`;
  if (amount >= 1000) return `${Math.round(amount / 1000)}rb`;
  return String(Math.round(amount));
}

function parseIso(iso) {
  const [year, month, day] = String(iso).slice(0, 10).split('-').map(Number);
  return new Date(year, (month || 1) - 1, day || 1);
}

function isoFromDate(date) {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

function periodOf(iso, group) {
  const date = parseIso(iso);
  if (group === 'month') {
    return {
      key: `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`,
      label: `${MONTHS[date.getMonth() + 1]} ${date.getFullYear()}`,
      shortLabel: MONTHS[date.getMonth() + 1],
    };
  }
  if (group === 'week') {
    const start = new Date(date);
    const mondayOffset = (start.getDay() + 6) % 7;
    start.setDate(start.getDate() - mondayOffset);
    const end = new Date(start);
    end.setDate(start.getDate() + 6);
    return {
      key: isoFromDate(start),
      label: `${start.getDate()} ${MONTHS[start.getMonth() + 1]} – ${end.getDate()} ${MONTHS[end.getMonth() + 1]}`,
      shortLabel: `${start.getDate()}/${start.getMonth() + 1}`,
    };
  }
  return {
    key: isoFromDate(date),
    label: `${date.getDate()} ${MONTHS[date.getMonth() + 1]} ${date.getFullYear()}`,
    shortLabel: `${date.getDate()}/${date.getMonth() + 1}`,
  };
}

function orderStops(order) {
  if (order.stops?.length) {
    return [...order.stops].sort((a, b) => a.sort_order - b.sort_order);
  }
  return [{
    customer_code: order.customer_code,
    customer_name: order.customer_name,
    so_number: '',
  }];
}

function CostChart({ series }) {
  const max = Math.max(...series.map((item) => item.total), 1);
  if (!series.length) {
    return <p style={{ margin: 0, opacity: 0.65 }}>Belum ada order pada periode ini.</p>;
  }
  return (
    <div className="courier-chart" role="img" aria-label="Grafik total biaya per periode">
      {series.map((item) => (
        <div key={item.key} className="courier-chart-col" title={`${item.label}: ${formatRp(item.total)}`}>
          <div className="courier-chart-value">{item.total ? formatCompact(item.total) : ''}</div>
          <div className="courier-chart-track">
            <div
              className="courier-chart-bar"
              style={{ height: `${Math.max(item.total ? 6 : 0, (item.total / max) * 100)}%` }}
            />
          </div>
          <div className="courier-chart-label">{item.shortLabel}</div>
        </div>
      ))}
    </div>
  );
}

const CourierLalamoveReport = () => {
  const today = useMemo(() => localToday(), []);
  const [customers, setCustomers] = useState([]);
  const [providers, setProviders] = useState([]);
  const [orders, setOrders] = useState([]);
  const [error, setError] = useState('');
  const [ready, setReady] = useState(false);
  const [fromDate, setFromDate] = useState(monthStart(today));
  const [toDate, setToDate] = useState(today);
  const [filterProvider, setFilterProvider] = useState('');
  const [filterBookedBy, setFilterBookedBy] = useState('');
  const [filterFinance, setFilterFinance] = useState('');
  const [filterCustomer, setFilterCustomer] = useState('');
  const [group, setGroup] = useState('day');

  useEffect(() => {
    Promise.all([apiFetch('/api/customers'), apiFetch('/api/courier-providers')])
      .then(([customerRows, providerRows]) => {
        setCustomers(customerRows);
        setProviders(providerRows);
        const lalamove = providerRows.find((item) => String(item.name).toLowerCase() === 'lalamove');
        if (lalamove) setFilterProvider(String(lalamove.id));
        setReady(true);
      })
      .catch((err) => setError(err.message));
  }, []);

  const query = useMemo(() => {
    const params = new URLSearchParams();
    if (fromDate) params.set('date_from', fromDate);
    if (toDate) params.set('date_to', toDate);
    if (filterProvider) params.set('provider_id', filterProvider);
    if (filterBookedBy) params.set('booked_by', filterBookedBy);
    if (filterFinance) params.set('finance_status', filterFinance);
    if (filterCustomer) params.set('customer_id', filterCustomer);
    return params.toString();
  }, [fromDate, toDate, filterProvider, filterBookedBy, filterFinance, filterCustomer]);

  useEffect(() => {
    if (!ready) return undefined;
    let cancelled = false;
    apiFetch(`/api/courier-orders?${query}`)
      .then((rows) => {
        if (!cancelled) {
          setOrders(rows);
          setError('');
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [query, ready]);

  const series = useMemo(() => {
    const map = new Map();
    orders.forEach((order) => {
      const period = periodOf(order.date, group);
      const current = map.get(period.key) || { ...period, total: 0, count: 0 };
      current.total += Number(order.total) || 0;
      current.count += 1;
      map.set(period.key, current);
    });
    return [...map.values()].sort((a, b) => a.key.localeCompare(b.key));
  }, [orders, group]);

  const approvalSeries = useMemo(() => (
    ['pending', 'approved', 'rejected'].map((status) => {
      const rows = orders.filter((order) => (order.finance_status || 'pending') === status);
      return {
        status,
        label: FINANCE_STATUS[status].label,
        count: rows.length,
        total: rows.reduce((sum, order) => sum + (Number(order.total) || 0), 0),
      };
    })
  ), [orders]);

  const totals = orders.reduce(
    (acc, order) => {
      acc.ongkir += Number(order.ongkir) || 0;
      acc.toll += Number(order.toll) || 0;
      acc.total += Number(order.total) || 0;
      return acc;
    },
    { ongkir: 0, toll: 0, total: 0 },
  );

  const providerName = providers.find((item) => String(item.id) === String(filterProvider))?.name || 'Semua';
  const filters = {
    fromDate,
    toDate,
    providerName,
    bookedByLabel: BOOKED_BY.find((item) => item.id === filterBookedBy)?.label || 'Semua',
    financeLabel: FINANCE_STATUS[filterFinance]?.label || 'Semua',
    customerLabel: filterCustomer
      ? customerLabel(customers.find((item) => String(item.id) === String(filterCustomer)))
      : '',
    title: 'Laporan Pengiriman Lalamove',
    filePrefix: 'laporan-lalamove',
    series,
  };

  const runExport = (action) => {
    if (!orders.length) {
      window.alert('Tidak ada order pada filter ini untuk diekspor.');
      return;
    }
    action(orders, filters);
  };

  const approvalMax = Math.max(...approvalSeries.map((item) => item.total), 1);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Laporan Pengiriman Lalamove</h1>
          <p>Rekap order kurir, grafik biaya, lalu cetak atau unduh PDF dan Excel.</p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-secondary" onClick={() => runExport(printCourierOrders)}>
            <Printer size={18} /> Print
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => runExport(exportCourierOrdersPdf)}
            style={{ background: '#dc2626', color: 'white', border: 'none' }}
          >
            <FileText size={18} /> PDF
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => runExport(exportCourierOrdersExcel)}>
            <Download size={18} /> Excel
          </button>
        </div>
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
          <div className="form-group" style={{ marginBottom: 0, flex: '1 1 160px' }}>
            <label className="form-label">Approval</label>
            <select className="form-input" value={filterFinance} onChange={(e) => setFilterFinance(e.target.value)}>
              <option value="">Semua</option>
              <option value="pending">Menunggu</option>
              <option value="approved">Disetujui</option>
              <option value="rejected">Ditolak</option>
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
        <GlassCard>
          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>Order</div>
          <div style={{ fontSize: '1.5rem', fontWeight: 700 }}>{orders.length}</div>
        </GlassCard>
        <GlassCard>
          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>Ongkir</div>
          <div style={{ fontSize: '1.25rem', fontWeight: 700 }}>{formatRp(totals.ongkir)}</div>
        </GlassCard>
        <GlassCard>
          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>Tol</div>
          <div style={{ fontSize: '1.25rem', fontWeight: 700 }}>{formatRp(totals.toll)}</div>
        </GlassCard>
        <GlassCard>
          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>Total biaya</div>
          <div style={{ fontSize: '1.25rem', fontWeight: 700 }}>{formatRp(totals.total)}</div>
        </GlassCard>
      </div>

      <div className="courier-report-charts" style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 2fr) minmax(240px, 1fr)', gap: '1rem', marginBottom: '1.25rem' }}>
        <GlassCard title="Grafik biaya">
          <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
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
          <CostChart series={series} />
        </GlassCard>
        <GlassCard title="Approval">
          <div className="courier-approval-chart">
            {approvalSeries.map((item) => (
              <div key={item.status}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '0.25rem' }}>
                  <span>{item.label}</span>
                  <span>{item.count} · {formatRp(item.total)}</span>
                </div>
                <div className="courier-approval-track">
                  <div
                    className={`courier-approval-fill courier-approval-fill-${item.status}`}
                    style={{ width: `${(item.total / approvalMax) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      </div>

      <div className="table-container glass-panel" style={{ padding: 0 }}>
        <table className="glass-table">
          <thead>
            <tr>
              <th>No</th>
              <th>Tanggal</th>
              <th>Penyedia</th>
              <th>Pemesan</th>
              <th>Customer</th>
              <th>Nomor SO</th>
              <th>Nomor order</th>
              <th>Plat nomor</th>
              <th>Supir</th>
              <th style={{ textAlign: 'right' }}>Total</th>
              <th>Approval</th>
            </tr>
          </thead>
          <tbody>
            {orders.map((order) => (
              <tr key={order.id}>
                <td>{order.order_no}</td>
                <td>{order.date}</td>
                <td>{order.provider_name}</td>
                <td>{BOOKED_BY.find((item) => item.id === order.booked_by)?.label || order.booked_by}</td>
                <td>
                  {orderStops(order).map((stop, index) => (
                    <div key={`${order.id}-c-${index}`}>
                      {stop.customer_code ? `${stop.customer_code} — ${stop.customer_name}` : stop.customer_name || '—'}
                    </div>
                  ))}
                </td>
                <td>
                  {orderStops(order).map((stop, index) => (
                    <div key={`${order.id}-s-${index}`}>{stop.so_number || '—'}</div>
                  ))}
                </td>
                <td>{order.external_order_no || '—'}</td>
                <td>{order.vehicle_plate || '—'}</td>
                <td>{order.driver_name || '—'}</td>
                <td style={{ textAlign: 'right', fontWeight: 600, whiteSpace: 'nowrap' }}>{formatRp(order.total)}</td>
                <td>
                  <span className={(FINANCE_STATUS[order.finance_status] || FINANCE_STATUS.pending).className}>
                    {(FINANCE_STATUS[order.finance_status] || FINANCE_STATUS.pending).label}
                  </span>
                </td>
              </tr>
            ))}
            {orders.length === 0 && (
              <tr>
                <td colSpan={11} style={{ textAlign: 'center', padding: '1.5rem', opacity: 0.65 }}>
                  Belum ada order pada filter ini.
                </td>
              </tr>
            )}
          </tbody>
          {orders.length > 0 && (
            <tfoot>
              <tr>
                <td colSpan={9}>Total ({orders.length} order)</td>
                <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>{formatRp(totals.total)}</td>
                <td />
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </div>
  );
};

export default CourierLalamoveReport;
