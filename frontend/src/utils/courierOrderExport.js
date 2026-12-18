import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import * as XLSX from 'xlsx';

const HEADERS = [
  'No',
  'Tanggal',
  'Penyedia',
  'Pemesan',
  'Customer',
  'Nomor SO',
  'Kode Entity',
  'Barang',
  'Nomor order',
  'Plat nomor',
  'Supir',
  'Ongkir',
  'Tol',
  'Total',
  'Approval',
  'Jumlah foto',
];

function financeText(order) {
  if (order.finance_status === 'approved') return 'Disetujui';
  if (order.finance_status === 'rejected') return 'Ditolak';
  return 'Menunggu';
}

function orderStops(order) {
  if (order.stops?.length) {
    return [...order.stops].sort((a, b) => a.sort_order - b.sort_order);
  }
  return [{
    customer_code: order.customer_code,
    customer_name: order.customer_name,
    so_number: '',
    entity_code: '',
    items: [],
  }];
}

function customerText(order) {
  return orderStops(order)
    .map((stop) => (
      stop.customer_code
        ? `${stop.customer_code} — ${stop.customer_name || ''}`.trim()
        : (stop.customer_name || '—')
    ))
    .join('\n');
}

function soText(order) {
  return orderStops(order).map((stop) => stop.so_number || '—').join('\n');
}

function entityText(order) {
  return orderStops(order).map((stop) => stop.entity_code || '—').join('\n');
}

function itemText(order) {
  return orderStops(order)
    .map((stop) => {
      const lines = (stop.items || []).map((line) => `${line.item_name} x ${line.quantity}`);
      return lines.length ? lines.join('\n') : '—';
    })
    .join('\n');
}

function formatRp(value) {
  const amount = Number(value) || 0;
  return `Rp ${amount.toLocaleString('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
}

function formatDate(value) {
  if (!value) return '—';
  const [year, month, day] = String(value).slice(0, 10).split('-');
  if (!year || !month || !day) return String(value);
  return `${day}/${month}/${year}`;
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function filterLine(filters) {
  const parts = [
    `Periode: ${formatDate(filters.fromDate)} – ${formatDate(filters.toDate)}`,
    `Penyedia: ${filters.providerName || 'Semua'}`,
    `Pemesan: ${filters.bookedByLabel || 'Semua'}`,
  ];
  if (filters.financeLabel) parts.push(`Approval: ${filters.financeLabel}`);
  if (filters.customerLabel) parts.push(`Customer: ${filters.customerLabel}`);
  return parts.join(' | ');
}

function totalsOf(orders) {
  return orders.reduce(
    (acc, order) => {
      acc.ongkir += Number(order.ongkir) || 0;
      acc.toll += Number(order.toll) || 0;
      acc.total += Number(order.total) || 0;
      return acc;
    },
    { ongkir: 0, toll: 0, total: 0 },
  );
}

function fileStamp(filters) {
  const from = filters.fromDate || 'awal';
  const to = filters.toDate || 'akhir';
  return `${from}_${to}`;
}

function reportTitle(filters) {
  return filters.title || 'Laporan Pengiriman Kurir';
}

function filePrefix(filters) {
  return filters.filePrefix || 'laporan-kurir';
}

function drawSeriesChart(pdf, series, y) {
  if (!series?.length) return y;
  const pageWidth = pdf.internal.pageSize.getWidth();
  pdf.setFontSize(11);
  pdf.setTextColor(0);
  pdf.text('Grafik total biaya', 8, y);
  const chartTop = y + 3;
  const chartHeight = 38;
  const max = Math.max(...series.map((item) => Number(item.total) || 0), 1);
  const gap = 2;
  const usable = pageWidth - 16;
  const barW = Math.min(16, Math.max(4, (usable - gap * series.length) / series.length));
  series.forEach((item, index) => {
    const value = Number(item.total) || 0;
    const h = Math.max(value > 0 ? 1.2 : 0, (value / max) * chartHeight);
    const x = 8 + index * (barW + gap);
    pdf.setFillColor(30, 58, 138);
    pdf.rect(x, chartTop + chartHeight - h, barW, Math.max(h, 0), 'F');
  });
  pdf.setFontSize(6.5);
  pdf.setTextColor(80);
  const labelY = chartTop + chartHeight + 4;
  series.forEach((item, index) => {
    const x = 8 + index * (barW + gap);
    const label = String(item.shortLabel || item.label || '');
    pdf.text(label.slice(0, 8), x, labelY, { maxWidth: barW + gap });
  });
  pdf.setTextColor(0);
  return labelY + 8;
}

function chartHtml(series) {
  if (!series?.length) return '';
  const max = Math.max(...series.map((item) => Number(item.total) || 0), 1);
  const bars = series.map((item) => {
    const value = Number(item.total) || 0;
    const height = Math.round((value / max) * 90);
    return `<div class="bar"><div class="fill" style="height:${height}px"></div><span>${escapeHtml(item.shortLabel || item.label)}</span></div>`;
  }).join('');
  return `<h2>Grafik total biaya</h2><div class="chart">${bars}</div>`;
}

export function exportCourierOrdersPdf(orders, filters) {
  const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' });
  const pageWidth = pdf.internal.pageSize.getWidth();
  const totals = totalsOf(orders);

  pdf.setFontSize(16);
  pdf.text(reportTitle(filters), pageWidth / 2, 12, { align: 'center' });
  pdf.setFontSize(9);
  pdf.setTextColor(80);
  pdf.text(
    `${filterLine(filters)} | Dicetak: ${new Date().toLocaleString('id-ID')}`,
    pageWidth / 2,
    18,
    { align: 'center' },
  );
  pdf.setTextColor(0);
  const tableStart = drawSeriesChart(pdf, filters.series, 24);

  autoTable(pdf, {
    startY: tableStart,
    margin: { left: 8, right: 8 },
    styles: { fontSize: 7, cellPadding: 1.4, valign: 'top', overflow: 'linebreak' },
    headStyles: { fillColor: [30, 58, 138], textColor: 255, fontStyle: 'bold' },
    footStyles: { fillColor: [241, 245, 249], textColor: [15, 23, 42], fontStyle: 'bold' },
    head: [HEADERS],
    body: orders.map((order) => [
      order.order_no,
      formatDate(order.date),
      order.provider_name || '—',
      order.booked_by === 'customer' ? 'Customer' : 'Perusahaan',
      customerText(order),
      soText(order),
      entityText(order),
      itemText(order),
      order.external_order_no || '—',
      order.vehicle_plate || '—',
      order.driver_name || '—',
      formatRp(order.ongkir),
      formatRp(order.toll),
      formatRp(order.total),
      financeText(order),
      String(order.photo_count || 0),
    ]),
    foot: [[
      { content: `Total (${orders.length} order)`, colSpan: 11 },
      formatRp(totals.ongkir),
      formatRp(totals.toll),
      formatRp(totals.total),
      '',
      '',
    ]],
    columnStyles: {
      11: { halign: 'right' },
      12: { halign: 'right' },
      13: { halign: 'right' },
    },
  });

  pdf.save(`${filePrefix(filters)}-${fileStamp(filters)}.pdf`);
}

export function exportCourierOrdersExcel(orders, filters) {
  const totals = totalsOf(orders);
  const rows = [
    [reportTitle(filters)],
    [filterLine(filters)],
    [`Dicetak: ${new Date().toLocaleString('id-ID')}`],
    [],
    HEADERS,
    ...orders.map((order) => [
      order.order_no,
      formatDate(order.date),
      order.provider_name || '',
      order.booked_by === 'customer' ? 'Customer' : 'Perusahaan',
      customerText(order),
      soText(order),
      entityText(order).replaceAll('—', ''),
      itemText(order) === '—' ? '' : itemText(order),
      order.external_order_no || '',
      order.vehicle_plate || '',
      order.driver_name || '',
      Number(order.ongkir) || 0,
      Number(order.toll) || 0,
      Number(order.total) || 0,
      financeText(order),
      order.photo_count || 0,
    ]),
    [
      `Total (${orders.length} order)`,
      '',
      '',
      '',
      '',
      '',
      '',
      '',
      '',
      '',
      '',
      totals.ongkir,
      totals.toll,
      totals.total,
      '',
      '',
    ],
  ];

  const sheet = XLSX.utils.aoa_to_sheet(rows);
  sheet['!cols'] = [
    { wch: 16 },
    { wch: 12 },
    { wch: 14 },
    { wch: 14 },
    { wch: 36 },
    { wch: 18 },
    { wch: 16 },
    { wch: 16 },
    { wch: 22 },
    { wch: 14 },
    { wch: 16 },
    { wch: 14 },
    { wch: 14 },
    { wch: 14 },
    { wch: 14 },
    { wch: 12 },
  ];
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, sheet, 'Pengiriman Kurir');
  if (filters.series?.length) {
    const chartSheet = XLSX.utils.aoa_to_sheet([
      ['Periode', 'Total'],
      ...filters.series.map((item) => [item.label, Number(item.total) || 0]),
    ]);
    chartSheet['!cols'] = [{ wch: 28 }, { wch: 16 }];
    XLSX.utils.book_append_sheet(workbook, chartSheet, 'Grafik');
  }
  XLSX.writeFile(workbook, `${filePrefix(filters)}-${fileStamp(filters)}.xlsx`);
}

export function printCourierOrders(orders, filters) {
  const printWindow = window.open('', '_blank', 'width=1200,height=800');
  if (!printWindow) {
    alert('Popup diblokir. Izinkan popup untuk mencetak.');
    return;
  }
  const totals = totalsOf(orders);
  const body = orders.map((order) => `
    <tr>
      <td>${escapeHtml(order.order_no)}</td>
      <td>${escapeHtml(formatDate(order.date))}</td>
      <td>${escapeHtml(order.provider_name || '—')}</td>
      <td>${order.booked_by === 'customer' ? 'Customer' : 'Perusahaan'}</td>
      <td class="wrap">${escapeHtml(customerText(order))}</td>
      <td class="wrap">${escapeHtml(soText(order))}</td>
      <td class="wrap">${escapeHtml(entityText(order))}</td>
      <td class="wrap">${escapeHtml(itemText(order))}</td>
      <td>${escapeHtml(order.external_order_no || '—')}</td>
      <td>${escapeHtml(order.vehicle_plate || '—')}</td>
      <td>${escapeHtml(order.driver_name || '—')}</td>
      <td class="right">${escapeHtml(formatRp(order.ongkir))}</td>
      <td class="right">${escapeHtml(formatRp(order.toll))}</td>
      <td class="right">${escapeHtml(formatRp(order.total))}</td>
      <td>${escapeHtml(financeText(order))}</td>
      <td class="right">${escapeHtml(order.photo_count || 0)}</td>
    </tr>
  `).join('');

  printWindow.document.write(`<!DOCTYPE html><html><head>
    <title>${escapeHtml(reportTitle(filters))}</title>
    <style>
      body { font-family: Arial, sans-serif; padding: 16px; color: #111; }
      h1 { text-align: center; font-size: 18px; margin: 0 0 4px; }
      .meta { text-align: center; color: #555; font-size: 12px; margin-bottom: 14px; }
      table { width: 100%; border-collapse: collapse; font-size: 11px; }
      th, td { border: 1px solid #cbd5e1; padding: 5px 6px; vertical-align: top; }
      th { background: #1e3a8a; color: white; }
      .right { text-align: right; white-space: nowrap; }
      .wrap { white-space: pre-line; }
      tfoot td { background: #f1f5f9; font-weight: 700; }
      h2 { font-size: 14px; margin: 16px 0 8px; }
      .chart { display: flex; align-items: flex-end; gap: 6px; height: 120px; margin-bottom: 16px; }
      .bar { display: flex; flex-direction: column; justify-content: flex-end; align-items: center; min-width: 28px; height: 100%; }
      .fill { width: 18px; background: #1e3a8a; }
      .bar span { font-size: 9px; margin-top: 4px; text-align: center; }
      @media print { body { padding: 0; } }
    </style>
  </head><body>
    <h1>${escapeHtml(reportTitle(filters))}</h1>
    <p class="meta">${escapeHtml(filterLine(filters))} | Dicetak: ${escapeHtml(new Date().toLocaleString('id-ID'))}</p>
    ${chartHtml(filters.series)}
    <table>
      <thead><tr>${HEADERS.map((header) => `<th>${header}</th>`).join('')}</tr></thead>
      <tbody>${body}</tbody>
      <tfoot>
        <tr>
          <td colspan="11">Total (${orders.length} order)</td>
          <td class="right">${escapeHtml(formatRp(totals.ongkir))}</td>
          <td class="right">${escapeHtml(formatRp(totals.toll))}</td>
          <td class="right">${escapeHtml(formatRp(totals.total))}</td>
          <td></td>
          <td></td>
        </tr>
      </tfoot>
    </table>
  </body></html>`);
  printWindow.document.close();
  printWindow.onload = () => {
    printWindow.focus();
    printWindow.print();
  };
}
