import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Download, Edit2, FileBarChart, FileText, Plus, Printer, Trash2 } from 'lucide-react';
import GlassCard from '../components/GlassCard';
import CustomerSearchSelect, { customerLabel } from '../components/CustomerSearchSelect';
import {
  exportCourierOrdersExcel,
  exportCourierOrdersPdf,
  printCourierOrders,
} from '../utils/courierOrderExport';
import {
  CrudActionsCell,
  CrudActionsHeader,
  useCrudWrite,
} from '../components/CrudWriteAccess';
import { apiFetch } from '../api';

const BOOKED_BY = [
  { id: 'company', label: 'Perusahaan' },
  { id: 'customer', label: 'Customer' },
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

function bookedByLabel(id) {
  return BOOKED_BY.find((item) => item.id === id)?.label || id;
}

const FINANCE_STATUS = {
  pending: { label: 'Menunggu', className: 'badge-finance-pending' },
  approved: { label: 'Disetujui', className: 'badge-finance-paid' },
  rejected: { label: 'Ditolak', className: 'badge-finance-rejected' },
};

function financeBadge(status) {
  return FINANCE_STATUS[status] || FINANCE_STATUS.pending;
}

function orderStops(order) {
  if (order.stops?.length) {
    return [...order.stops].sort((a, b) => a.sort_order - b.sort_order);
  }
  return [{
    id: 'legacy',
    customer_id: order.customer_id,
    customer_code: order.customer_code,
    customer_name: order.customer_name,
    so_number: '',
    entity_code: '',
    items: [],
  }];
}

const CourierOrders = () => {
  const canWrite = useCrudWrite();
  const navigate = useNavigate();
  const today = useMemo(() => localToday(), []);
  const [customers, setCustomers] = useState([]);
  const [providers, setProviders] = useState([]);
  const [orders, setOrders] = useState([]);
  const [error, setError] = useState('');
  const [fromDate, setFromDate] = useState(monthStart(today));
  const [toDate, setToDate] = useState(today);
  const [filterProvider, setFilterProvider] = useState('');
  const [filterBookedBy, setFilterBookedBy] = useState('');
  const [filterFinance, setFilterFinance] = useState('');
  const [filterCustomer, setFilterCustomer] = useState('');
  const [pendingTotal, setPendingTotal] = useState(0);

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

  const load = async () => {
    try {
      const orderRows = await apiFetch(`/api/courier-orders?${query}`);
      setOrders(orderRows);
      setError('');
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    Promise.all([apiFetch('/api/customers'), apiFetch('/api/courier-providers')])
      .then(([customerRows, providerRows]) => {
        setCustomers(customerRows);
        setProviders(providerRows);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    load();
  }, [query]);

  useEffect(() => {
    let cancelled = false;
    const loadPending = () => {
      apiFetch('/api/courier-orders/approval-alert')
        .then((data) => {
          if (!cancelled) setPendingTotal(Number(data?.pending) || 0);
        })
        .catch(() => {});
    };
    loadPending();
    window.addEventListener('courier-approval-changed', loadPending);
    return () => {
      cancelled = true;
      window.removeEventListener('courier-approval-changed', loadPending);
    };
  }, []);

  const handleDelete = async (order) => {
    if (!window.confirm(`Hapus order ${order.order_no}?`)) return;
    setError('');
    try {
      await apiFetch(`/api/courier-orders/${order.id}`, { method: 'DELETE' });
      window.dispatchEvent(new Event('courier-approval-changed'));
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const exportFilters = {
    fromDate,
    toDate,
    providerName: providers.find((item) => String(item.id) === String(filterProvider))?.name || 'Semua',
    bookedByLabel: BOOKED_BY.find((item) => item.id === filterBookedBy)?.label || 'Semua',
    financeLabel: FINANCE_STATUS[filterFinance]?.label || 'Semua',
    customerLabel: filterCustomer
      ? customerLabel(customers.find((item) => String(item.id) === String(filterCustomer)))
      : '',
  };

  const runExport = (action) => {
    if (!orders.length) {
      window.alert('Tidak ada order pada filter ini untuk diekspor.');
      return;
    }
    action(orders, exportFilters);
  };

  const totalBiaya = orders.reduce((sum, order) => sum + (Number(order.total) || 0), 0);
  const showingAllPending = filterFinance === 'pending'
    && !fromDate
    && !toDate
    && !filterProvider
    && !filterBookedBy
    && !filterCustomer;

  const showPendingOrders = () => {
    setFromDate('');
    setToDate('');
    setFilterProvider('');
    setFilterBookedBy('');
    setFilterFinance('pending');
    setFilterCustomer('');
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Lalamove & Deliveree</h1>
          <p>Catat order kurir dari sales, lampirkan foto bukti, lalu finance menyetujui biayanya.</p>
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
          <Link to="/reports/lalamove" className="btn btn-secondary" style={{ textDecoration: 'none' }}>
            <FileBarChart size={18} /> Laporan
          </Link>
          {canWrite && (
            <Link to="/courier-orders/new" className="btn btn-primary" style={{ textDecoration: 'none' }}>
              <Plus size={18} /> Input
            </Link>
          )}
        </div>
      </div>

      {pendingTotal > 0 && (
        <div className="courier-approval-banner" role="status">
          <span>
            Ada <strong>{pendingTotal}</strong> order Lalamove & Deliveree yang belum disetujui finance.
          </span>
          {!showingAllPending && (
            <button type="button" className="btn btn-secondary" onClick={showPendingOrders}>
              Lihat yang menunggu
            </button>
          )}
        </div>
      )}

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
                  <CrudActionsHeader canWrite={canWrite} />
                </tr>
              </thead>
              <tbody>
                {orders.map((order) => (
                  <tr key={order.id}>
                    <td>{order.order_no}</td>
                    <td>{order.date}</td>
                    <td>{order.provider_name}</td>
                    <td>{bookedByLabel(order.booked_by)}</td>
                    <td>
                      {orderStops(order).map((stop, index) => (
                        <div key={`${stop.id ?? 'row'}-${index}`}>
                          {stop.customer_code ? `${stop.customer_code} — ${stop.customer_name}` : stop.customer_name || '—'}
                        </div>
                      ))}
                    </td>
                    <td>
                      {orderStops(order).map((stop, index) => (
                        <div key={`so-${stop.id ?? 'row'}-${index}`}>{stop.so_number || '—'}</div>
                      ))}
                    </td>
                    <td>{order.external_order_no || '—'}</td>
                    <td>{order.vehicle_plate || '—'}</td>
                    <td>{order.driver_name || '—'}</td>
                    <td style={{ textAlign: 'right', fontWeight: 600, whiteSpace: 'nowrap' }}>{formatRp(order.total)}</td>
                    <td>
                      <span className={financeBadge(order.finance_status).className}>
                        {financeBadge(order.finance_status).label}
                      </span>
                    </td>
                    <CrudActionsCell canWrite={canWrite}>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: '0.4rem 0.6rem', marginRight: '0.35rem' }}
                        onClick={() => navigate(`/courier-orders/${order.id}/edit`)}
                      >
                        <Edit2 size={16} />
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        style={{ padding: '0.4rem 0.6rem' }}
                        onClick={() => handleDelete(order)}
                      >
                        <Trash2 size={16} />
                      </button>
                    </CrudActionsCell>
                  </tr>
                ))}
                {orders.length === 0 && (
                  <tr>
                    <td colSpan={canWrite ? 12 : 11} style={{ textAlign: 'center', opacity: 0.6, padding: '1.5rem' }}>
                      Belum ada order
                    </td>
                  </tr>
                )}
              </tbody>
              {orders.length > 0 && (
                <tfoot>
                  <tr style={{ background: 'var(--bg-secondary)', fontWeight: 700 }}>
                    <td colSpan={9}>Total ({orders.length} order)</td>
                    <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>{formatRp(totalBiaya)}</td>
                    <td />
                    {canWrite && <td />}
                  </tr>
                </tfoot>
              )}
            </table>
      </div>
    </div>
  );
};

export default CourierOrders;
