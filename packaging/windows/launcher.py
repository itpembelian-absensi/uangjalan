"""Menjalankan Uang Pengiriman beserta database PostgreSQL di komputer pelanggan."""

from __future__ import annotations

import ctypes
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from contextlib import contextmanager
from pathlib import Path

APP_PORT = 8765
DB_PORT = 54329
DB_NAME = "uang_pengiriman"
MUTEX_NAME = "Local\\UangPengirimanDesktop"
# Jendela tersembunyi + grup proses baru, supaya pg_ctl tidak mengirim Ctrl+C
# ke jendela aplikasi. Tanpa ini cmd menampilkan "Terminate batch job".
_HIDDEN_PROCESS = 0x08000000 | 0x00000200
_console = {"ignore_cancel": False}


def install_root() -> Path:
    return Path(__file__).resolve().parent


def data_root() -> Path:
    program_data = os.environ.get("PROGRAMDATA", "").strip()
    if program_data:
        return Path(program_data) / "Uang Pengiriman"
    return Path.home() / "AppData" / "Local" / "Uang Pengiriman"


def app_dir() -> Path:
    return install_root() / "app"


def postgres_bin() -> Path:
    return install_root() / "pgsql" / "bin"


def python_exe() -> Path:
    return install_root() / "python" / "python.exe"


def log(message: str) -> None:
    line = message.rstrip()
    print(line, flush=True)
    path = data_root() / "log.txt"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


def fail(message: str) -> None:
    log(message)
    ctypes.windll.user32.MessageBoxW(0, message, "Uang Pengiriman", 0x10)
    raise SystemExit(1)


def already_running() -> bool:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return False
    if kernel32.GetLastError() == 183:
        return True
    return False


def load_runtime() -> dict[str, str]:
    path = data_root() / "runtime.env"
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text or text.startswith("#") or "=" not in text:
                continue
            key, value = text.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def save_runtime(values: dict[str, str]) -> None:
    path = data_root() / "runtime.env"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}={values[key]}" for key in sorted(values)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ensure_runtime() -> tuple[dict[str, str], bool]:
    values = load_runtime()
    first = "ADMIN_PASSWORD" not in values
    values.setdefault("ADMIN_USERNAME", "admin")
    values.setdefault("ADMIN_PASSWORD", secrets.token_urlsafe(9))
    values.setdefault("SESSION_SECRET", secrets.token_urlsafe(32))
    values["DATABASE_URL"] = f"postgresql+pg8000://postgres@127.0.0.1:{DB_PORT}/{DB_NAME}"
    values["APP_NAME"] = "Uang Pengiriman"
    values["ALLOW_ORIGINS"] = f"http://127.0.0.1:{APP_PORT}"
    values["MODE"] = "production"
    values["UP_DESKTOP"] = "1"
    values["UP_DATA_DIR"] = str(data_root())
    values["UP_FRONTEND_DIST"] = str(app_dir() / "frontend" / "dist")
    save_runtime(values)
    if first:
        note = data_root() / "akun-awal.txt"
        note.write_text(
            "Akun awal Uang Pengiriman\n"
            f"Nama pengguna: {values['ADMIN_USERNAME']}\n"
            f"Kata sandi: {values['ADMIN_PASSWORD']}\n\n"
            "Ganti kata sandi ini setelah masuk.\n"
            "File ini hanya ada di komputer Anda.\n",
            encoding="utf-8",
        )
    return values, first


def _exe(name: str) -> Path:
    path = postgres_bin() / name
    if not path.is_file():
        fail(
            "Database bawaan tidak ditemukan.\n"
            "Pasang ulang aplikasi dari file installer."
        )
    return path


def _run_tool(
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    # pg_ctl start meninggalkan cmd.exe yang mewarisi pipa stdout.
    # Kalau pipa itu ditunggu, aplikasi menggantung selamanya meski database sudah hidup.
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "env": env,
        "creationflags": _HIDDEN_PROCESS,
    }
    if capture:
        kwargs.update(capture_output=True, text=True, encoding="utf-8", errors="replace")
    else:
        kwargs.update(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return subprocess.run(args, **kwargs)


def _tail_text(path: Path, limit: int = 700) -> str:
    try:
        data = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    if len(data) <= limit:
        return data
    return data[-limit:]


@contextmanager
def _ignore_console_cancel():
    previous = _console["ignore_cancel"]
    _console["ignore_cancel"] = True
    try:
        yield
    finally:
        _console["ignore_cancel"] = previous


def postgres_ready() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", DB_PORT), timeout=1):
            return True
    except OSError:
        return False


def _initdb(pgdata: Path) -> bool:
    locales = ("C", "en-US", "English_United States.1252")
    for locale in locales:
        _clear_dir(pgdata)
        result = _run_tool(
            [
                str(_exe("initdb.exe")),
                "-D",
                str(pgdata),
                "-U",
                "postgres",
                "-E",
                "UTF8",
                f"--locale={locale}",
                "--auth-local=trust",
                "--auth-host=trust",
            ]
        )
        if result.returncode == 0 and (pgdata / "PG_VERSION").is_file():
            return True
        detail = (result.stderr or result.stdout or "").strip()
        log(f"initdb locale {locale} gagal: {detail}")
    return False


def _clear_dir(path: Path) -> None:
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
        return
    for child in path.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def ensure_database() -> None:
    pgdata = data_root() / "pgdata"
    pgdata.mkdir(parents=True, exist_ok=True)
    if not (pgdata / "PG_VERSION").is_file():
        log("Menyiapkan database untuk pertama kali...")
        if not _initdb(pgdata):
            fail("Database gagal disiapkan. Lihat log.txt di folder data aplikasi.")
        conf = pgdata / "postgresql.conf"
        with conf.open("a", encoding="utf-8") as handle:
            handle.write(
                "\nlisten_addresses = '127.0.0.1'\n"
                f"port = {DB_PORT}\n"
                "max_connections = 20\n"
            )
    if not postgres_ready():
        log("Menyalakan database...")
        db_log = data_root() / "postgres.log"
        result = _run_tool(
            [
                str(_exe("pg_ctl.exe")),
                "-D",
                str(pgdata),
                "-l",
                str(db_log),
                "start",
                "-w",
                "-t",
                "40",
            ],
            capture=False,
        )
        if result.returncode != 0 or not postgres_ready():
            detail = (result.stderr or result.stdout or "").strip()
            extra = _tail_text(db_log)
            if extra:
                detail = f"{detail}\n{extra}".strip()
            fail("Database gagal dinyalakan.\n" + detail)
    _ensure_db_exists()
    _ensure_schema()


def _psql(database: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PGPASSWORD"] = ""
    return _run_tool(
        [
            str(_exe("psql.exe")),
            "-h",
            "127.0.0.1",
            "-p",
            str(DB_PORT),
            "-U",
            "postgres",
            "-d",
            database,
            "-v",
            "ON_ERROR_STOP=1",
            *args,
        ],
        env=env,
    )


def _ensure_db_exists() -> None:
    probe = _psql(DB_NAME, "-c", "SELECT 1")
    if probe.returncode == 0:
        return
    created = _psql("postgres", "-c", f"CREATE DATABASE {DB_NAME}")
    if created.returncode != 0:
        fail("Database aplikasi gagal dibuat.\n" + (created.stderr or created.stdout or "").strip())


def _ensure_schema() -> None:
    probe = _psql(DB_NAME, "-tAc", "SELECT to_regclass('public.users')")
    if probe.returncode == 0 and (probe.stdout or "").strip() == "users":
        return
    schema = app_dir() / "schema.sql"
    if not schema.is_file():
        fail("Berkas struktur database tidak ada di instalasi.")
    log("Membuat tabel aplikasi...")
    applied = _psql(DB_NAME, "-f", str(schema))
    if applied.returncode != 0:
        fail("Struktur database gagal dibuat.\n" + (applied.stderr or applied.stdout or "").strip())


def stop_database() -> None:
    pgdata = data_root() / "pgdata"
    pg_ctl = postgres_bin() / "pg_ctl.exe"
    if not pg_ctl.is_file() or not (pgdata / "PG_VERSION").is_file():
        return
    _run_tool(
        [str(pg_ctl), "-D", str(pgdata), "stop", "-m", "fast", "-w", "-t", "20"],
        capture=False,
    )


def wait_for_app() -> bool:
    url = f"http://127.0.0.1:{APP_PORT}/api/license/status"
    for _ in range(60):
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return True
        except (OSError, urllib.error.URLError):
            time.sleep(0.5)
    return False


def show_first_account(values: dict[str, str]) -> None:
    ctypes.windll.user32.MessageBoxW(
        0,
        "Aplikasi siap.\n\n"
        f"Nama pengguna: {values['ADMIN_USERNAME']}\n"
        f"Kata sandi: {values['ADMIN_PASSWORD']}\n\n"
        "Kata sandi ini juga tersimpan di file akun-awal.txt.\n"
        "Layar pertama meminta lisensi. Salin Hardware ID, lalu kirim ke penjual.",
        "Uang Pengiriman",
        0x40,
    )


def run_server(values: dict[str, str], *, first: bool) -> int:
    env = os.environ.copy()
    env.update(values)
    backend = app_dir() / "backend"
    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(APP_PORT),
        ],
        cwd=str(backend),
        env=env,
        creationflags=creationflags,
    )
    try:
        if wait_for_app():
            webbrowser.open(f"http://127.0.0.1:{APP_PORT}/")
            if first:
                show_first_account(values)
        else:
            log("Aplikasi belum menjawab. Periksa log.txt di folder data.")
        return process.wait()
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def install_close_handler() -> None:
    kernel32 = ctypes.windll.kernel32
    handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)

    def _handle(ctrl_type: int) -> bool:
        # 0 = Ctrl+C, 1 = Ctrl+Break. Abaikan hanya saat database sedang dinyalakan.
        if ctrl_type in (0, 1) and _console["ignore_cancel"]:
            return True
        stop_database()
        return False

    handler = handler_type(_handle)
    kernel32.SetConsoleCtrlHandler(handler, True)
    # Simpan referensi agar tidak dihapus garbage collector.
    install_close_handler.handler = handler  # type: ignore[attr-defined]


def main() -> None:
    os.system("title Uang Pengiriman")
    if not python_exe().is_file():
        fail("Berkas aplikasi tidak lengkap. Pasang ulang dari installer.")
    if already_running():
        webbrowser.open(f"http://127.0.0.1:{APP_PORT}/")
        return
    install_close_handler()
    data_root().mkdir(parents=True, exist_ok=True)
    values, first = ensure_runtime()
    try:
        with _ignore_console_cancel():
            ensure_database()
            time.sleep(0.5)
        log("Uang Pengiriman berjalan. Jangan tutup jendela ini.")
        log(f"Buka http://127.0.0.1:{APP_PORT}/ bila browser tidak muncul.")
        run_server(values, first=first)
    finally:
        log("Menghentikan database...")
        stop_database()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        stop_database()
        sys.exit(0)
