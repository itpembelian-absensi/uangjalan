"""Aplikasi lokal untuk menerbitkan lisensi. Hanya dibuka di komputer vendor."""

from __future__ import annotations

import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from app.licensing.codec import LicenseError
from vendor_store import (
    create_keys,
    issue_license,
    issued_file,
    key_status,
    list_issued,
)

PAGE = """<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Penerbit Lisensi</title>
  <style>
    :root { color-scheme: light; --blue: #1e3a8a; --line: #e2e8f0; --muted: #64748b; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: "Segoe UI", sans-serif; background: #f8fafc; color: #0f172a; }
    header { background: var(--blue); color: white; padding: 1.25rem 1.5rem; }
    header h1 { margin: 0; font-size: 1.35rem; }
    header p { margin: 0.35rem 0 0; color: #dbeafe; }
    main { max-width: 880px; margin: 0 auto; padding: 1.5rem; display: grid; gap: 1rem; }
    section { background: white; border: 1px solid var(--line); border-radius: 12px; padding: 1.25rem; }
    h2 { margin: 0 0 1rem; font-size: 1.05rem; }
    label { display: block; font-size: 0.85rem; font-weight: 600; margin-bottom: 0.85rem; }
    input, select { width: 100%; margin-top: 0.35rem; padding: 0.6rem 0.7rem; border: 1px solid #cbd5e1; border-radius: 8px; font: inherit; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.8rem; }
    button, .btn { border: 0; border-radius: 8px; padding: 0.7rem 1rem; font: inherit; font-weight: 600; cursor: pointer; }
    button.primary { background: #2563eb; color: white; }
    button.secondary, .btn { background: #e2e8f0; color: #1e293b; text-decoration: none; display: inline-flex; }
    .actions { display: flex; gap: 0.6rem; flex-wrap: wrap; align-items: center; }
    .note, .error, .ok { padding: 0.75rem 0.9rem; border-radius: 8px; margin-bottom: 0.9rem; }
    .note { background: #eff6ff; color: #1e3a8a; }
    .error { background: #fee2e2; color: #991b1b; }
    .ok { background: #dcfce7; color: #166534; }
    table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
    th, td { text-align: left; padding: 0.55rem 0.4rem; border-bottom: 1px solid var(--line); vertical-align: top; }
    th { color: var(--muted); font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.04em; }
    textarea { width: 100%; min-height: 110px; font-family: Consolas, monospace; font-size: 0.8rem; margin: 0.6rem 0; }
    .muted { color: var(--muted); font-size: 0.85rem; }
    @media (max-width: 700px) { .row { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <header>
    <h1>Penerbit Lisensi</h1>
    <p>Uang Pengiriman. Tempel Hardware ID dari pelanggan, lalu kirim file lisensi yang dihasilkan.</p>
  </header>
  <main>
    <section>
      <div id="banner" class="note">Memeriksa kunci vendor...</div>
      <h2>Buat lisensi</h2>
      <form id="form">
        <label>Nama pelanggan
          <input name="customer" required maxlength="120" placeholder="PT Contoh Logistik" />
        </label>
        <div class="row">
          <label>Masa berlaku
            <select name="term" id="term">
              <option value="365">365 hari</option>
              <option value="180">180 hari</option>
              <option value="90">90 hari</option>
              <option value="30">30 hari</option>
              <option value="custom">Jumlah hari sendiri</option>
              <option value="perpetual">Tanpa batas waktu</option>
            </select>
          </label>
          <label id="days-wrap">Jumlah hari
            <input name="days" id="days" type="number" min="1" max="3650" value="365" />
          </label>
        </div>
        <label>Hardware ID
          <input name="hardware_id" required spellcheck="false" placeholder="Tempel Hardware ID dari pelanggan" />
        </label>
        <p class="muted">Minta pelanggan menyalin Hardware ID di layar aktivasi. File yang dibuat hanya berlaku di komputer itu.</p>
        <div class="actions">
          <button class="primary" type="submit">Buat lisensi</button>
          <button class="secondary" id="keygen" type="button" hidden>Buat kunci vendor</button>
        </div>
      </form>
      <div id="result" hidden>
        <p class="ok" id="result-text"></p>
        <textarea id="license-text" readonly></textarea>
        <div class="actions">
          <a class="btn" id="download" href="#">Unduh file .lic</a>
          <button class="secondary" id="copy" type="button">Salin isi lisensi</button>
        </div>
      </div>
    </section>
    <section>
      <h2>Lisensi yang sudah dibuat</h2>
      <div id="list"><p class="muted">Belum ada.</p></div>
    </section>
  </main>
  <script>
    const banner = document.getElementById('banner');
    const form = document.getElementById('form');
    const term = document.getElementById('term');
    const daysWrap = document.getElementById('days-wrap');
    const days = document.getElementById('days');
    const result = document.getElementById('result');
    const keygen = document.getElementById('keygen');

    function showTerm() {
      const custom = term.value === 'custom';
      const perpetual = term.value === 'perpetual';
      daysWrap.style.display = perpetual ? 'none' : '';
      days.readOnly = !custom && !perpetual;
      if (!custom && !perpetual) days.value = term.value;
    }
    term.addEventListener('change', showTerm);
    showTerm();

    async function refresh() {
      const status = await fetch('/api/status').then((r) => r.json());
      keygen.hidden = status.keys !== 'missing';
      if (status.keys === 'private-missing') {
        banner.className = 'error';
        banner.textContent = 'Kunci privat hilang. Pulihkan file vendor_ed25519.pem. Jangan buat kunci baru.';
      } else if (status.keys === 'missing') {
        banner.className = 'note';
        banner.textContent = 'Kunci vendor belum ada. Buat sekali, lalu simpan cadangannya.';
      } else {
        banner.className = 'note';
        banner.textContent = 'Tempel Hardware ID dari komputer pelanggan, buat file lisensi, lalu kirim file itu ke pelanggan.';
      }
      const data = await fetch('/api/issued').then((r) => r.json());
      const items = data.items || [];
      const list = document.getElementById('list');
      if (!items.length) {
        list.innerHTML = '<p class="muted">Belum ada.</p>';
        return;
      }
      const rows = items.map((item) => {
        const until = item.expires_at ? item.expires_at : 'Tanpa batas';
        const file = item.filename ? '<a href="/files/' + encodeURIComponent(item.filename) + '">Unduh</a>' : '';
        return '<tr><td>' + escapeHtml(item.customer_name) + '</td><td>' + escapeHtml(until) + '</td><td>' + escapeHtml(item.hardware_id) + '</td><td>' + file + '</td></tr>';
      }).join('');
      list.innerHTML = '<table><thead><tr><th>Pelanggan</th><th>Berlaku</th><th>Hardware ID</th><th></th></tr></thead><tbody>' + rows + '</tbody></table>';
    }

    function escapeHtml(value) {
      return String(value ?? '').replace(/[&<>"']/g, (ch) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
    }

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const body = {
        customer: form.customer.value,
        hardware_id: form.hardware_id.value,
        perpetual: term.value === 'perpetual',
        days: term.value === 'perpetual' ? null : Number(days.value),
      };
      const response = await fetch('/api/issue', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await response.json();
      if (!response.ok) {
        banner.className = 'error';
        banner.textContent = data.detail || 'Lisensi gagal dibuat.';
        return;
      }
      result.hidden = false;
      document.getElementById('result-text').textContent = 'Lisensi untuk ' + data.customer_name + ' siap. Kirim file ini ke pelanggan. Nomor ' + data.license_id + '.';
      document.getElementById('license-text').value = data.license_text;
      const download = document.getElementById('download');
      download.href = '/files/' + encodeURIComponent(data.filename);
      download.download = data.filename;
      refresh();
    });

    document.getElementById('copy').addEventListener('click', async () => {
      await navigator.clipboard.writeText(document.getElementById('license-text').value);
      document.getElementById('copy').textContent = 'Tersalin';
    });

    keygen.addEventListener('click', async () => {
      const response = await fetch('/api/keygen', { method: 'POST' });
      const data = await response.json();
      banner.className = response.ok ? 'ok' : 'error';
      banner.textContent = data.detail || data.message;
      if (response.ok) refresh();
    });

    refresh();
  </script>
</body>
</html>
"""


def run_desk(*, port: int, open_browser: bool) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), _handler())
    url = f"http://127.0.0.1:{port}"
    print(f"Aplikasi pembuat lisensi: {url}", flush=True)
    print("Tekan Ctrl+C untuk berhenti.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Berhenti.")
    finally:
        server.server_close()


def _handler():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format: str, *_args: object) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                _send_bytes(self, 200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/api/status":
                _send_json(self, 200, {"keys": key_status()})
                return
            if path == "/api/issued":
                _send_json(self, 200, {"items": list_issued()})
                return
            if path.startswith("/files/"):
                target = issued_file(unquote(path.removeprefix("/files/")))
                if target is None:
                    _send_json(self, 404, {"detail": "File tidak ditemukan."})
                    return
                _send_bytes(self, 200, target.read_bytes(), "application/octet-stream", target.name)
                return
            _send_json(self, 404, {"detail": "Tidak ditemukan."})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/api/keygen":
                try:
                    message = create_keys()
                except LicenseError as exc:
                    _send_json(self, 400, {"detail": str(exc)})
                    return
                _send_json(self, 200, {"message": message})
                return
            if path != "/api/issue":
                _send_json(self, 404, {"detail": "Tidak ditemukan."})
                return
            try:
                body = _read_json(self)
                days = body.get("days")
                result = issue_license(
                    customer=str(body.get("customer") or ""),
                    hardware_id=str(body.get("hardware_id") or ""),
                    days=int(days) if days not in (None, "") else None,
                    perpetual=bool(body.get("perpetual")),
                )
            except (LicenseError, TypeError, ValueError) as exc:
                detail = str(exc) if str(exc) else "Data lisensi tidak valid."
                _send_json(self, 400, {"detail": detail})
                return
            payload = result["payload"]
            _send_json(self, 200, {
                "customer_name": payload["customer_name"],
                "license_id": payload["license_id"],
                "expires_at": payload["expires_at"],
                "filename": result["record"]["filename"],
                "license_text": result["text"],
            })

    return Handler


def _read_json(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    if length <= 0 or length > 20_000:
        raise LicenseError("Permintaan tidak valid.")
    data = json.loads(handler.rfile.read(length).decode("utf-8"))
    if not isinstance(data, dict):
        raise LicenseError("Permintaan tidak valid.")
    return data


def _send_json(handler: BaseHTTPRequestHandler, code: int, payload: dict) -> None:
    _send_bytes(handler, code, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")


def _send_bytes(
    handler: BaseHTTPRequestHandler,
    code: int,
    raw: bytes,
    content_type: str,
    download_name: str = "",
) -> None:
    handler.send_response(code)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(raw)))
    if download_name:
        handler.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
    handler.end_headers()
    handler.wfile.write(raw)
