"""Hardware ID stabil untuk mengunci lisensi ke satu komputer."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

PRODUCT_MARK = "uang-pengiriman-hw-v1"
_COMPONENT_ORDER = ("machine_guid", "smbios_uuid", "board_serial", "cpu_id")
_BAD_VALUES = {
    "",
    "NONE",
    "NULL",
    "N/A",
    "NA",
    "OEM",
    "O.E.M.",
    "DEFAULT STRING",
    "TO BE FILLED BY O.E.M.",
    "TO BE FILLED BY OEM",
    "SYSTEM SERIAL NUMBER",
    "NOT SPECIFIED",
    "NOT AVAILABLE",
    "UNKNOWN",
    "0",
    "00000000",
    "FFFFFFFF",
    "00000000-0000-0000-0000-000000000000",
    "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF",
}

_cached_parts: dict[str, str] | None = None


class HardwareIdError(RuntimeError):
    pass


def reset_hardware_cache() -> None:
    global _cached_parts
    _cached_parts = None


def format_hardware_id(parts: dict[str, str]) -> str:
    """ID mengikuti MachineGuid saja bila ada, supaya pembacaan perangkat lain tidak mengubahnya."""
    lines = [PRODUCT_MARK]
    guid = parts.get("machine_guid") or ""
    if guid:
        lines.append(f"machine_guid={guid}")
    else:
        for key in _COMPONENT_ORDER:
            if key == "machine_guid":
                continue
            value = parts.get(key) or ""
            if value:
                lines.append(f"{key}={value}")
    if len(lines) < 2:
        raise HardwareIdError(
            "Identitas komputer tidak terbaca. Jalankan aplikasi di komputer Windows pelanggan."
        )
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest().upper()
    body = digest[:32]
    groups = [body[i : i + 4] for i in range(0, 32, 4)]
    return "UP-" + "-".join(groups)


def collect_components() -> dict[str, str]:
    global _cached_parts
    if _cached_parts is not None:
        return dict(_cached_parts)
    if os.name == "nt":
        parts = _windows_components()
    else:
        parts = _posix_components()
    _cached_parts = parts
    return dict(parts)


def hardware_id() -> str:
    return format_hardware_id(collect_components())


def hardware_source_names() -> list[str]:
    parts = collect_components()
    if parts.get("machine_guid"):
        return ["machine_guid"]
    return [key for key in _COMPONENT_ORDER if key != "machine_guid" and parts.get(key)]


def _clean(value: str) -> str:
    text = " ".join(str(value).strip().upper().split())
    text = text.strip("{}")
    if text in _BAD_VALUES or len(text) < 4:
        return ""
    if len(set(text.replace("-", "").replace(" ", ""))) <= 1:
        return ""
    return text


def _windows_components() -> dict[str, str]:
    guid = _windows_machine_guid()
    if guid:
        return _prefer_stable_guid({"machine_guid": guid})
    return _prefer_stable_guid(_powershell_components())


def _windows_machine_guid() -> str:
    try:
        import winreg

        access = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            access,
        ) as key:
            raw, _ = winreg.QueryValueEx(key, "MachineGuid")
        return _clean(str(raw))
    except OSError:
        return ""


def _powershell_components() -> dict[str, str]:
    script = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
function Emit([string]$k, $v) {
  if ($null -eq $v) { return }
  $text = ([string]$v).Trim()
  if ($text.Length -gt 0) { Write-Output ($k + '=' + $text) }
}
$guid = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Cryptography' -Name MachineGuid).MachineGuid
Emit 'machine_guid' $guid
$uuid = (Get-CimInstance -ClassName Win32_ComputerSystemProduct).UUID
Emit 'smbios_uuid' $uuid
$board = (Get-CimInstance -ClassName Win32_BaseBoard).SerialNumber
Emit 'board_serial' $board
$cpu = (Get-CimInstance -ClassName Win32_Processor | Select-Object -First 1).ProcessorId
Emit 'cpu_id' $cpu
"""
    kwargs: dict = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 20,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            check=False,
            **kwargs,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return _parse_component_lines(proc.stdout or "")


def _parse_component_lines(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    allowed = set(_COMPONENT_ORDER)
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().lower()
        if key not in allowed:
            continue
        cleaned = _clean(value)
        if cleaned:
            found[key] = cleaned
    return found


def _posix_components() -> dict[str, str]:
    for path in (
        Path("/host-machine-id"),
        Path("/etc/machine-id"),
        Path("/var/lib/dbus/machine-id"),
    ):
        cleaned = _read_text(path)
        if cleaned:
            return _prefer_stable_guid({"machine_guid": cleaned})
    mapping = {
        "smbios_uuid": Path("/sys/class/dmi/id/product_uuid"),
        "board_serial": Path("/sys/class/dmi/id/board_serial"),
        "cpu_id": Path("/sys/class/dmi/id/product_serial"),
    }
    parts: dict[str, str] = {}
    for key, path in mapping.items():
        cleaned = _read_text(path)
        if cleaned:
            parts[key] = cleaned
    return _prefer_stable_guid(parts)


def _prefer_stable_guid(parts: dict[str, str]) -> dict[str, str]:
    """Kunci ID ke MachineGuid. Kalau pembacaan gagal sesaat, pakai nilai yang terakhir berhasil."""
    guid = parts.get("machine_guid") or ""
    if guid:
        _remember_guid(guid)
        return {"machine_guid": guid}
    anchored = _read_anchored_guid()
    if anchored:
        return {"machine_guid": anchored}
    return {key: value for key, value in parts.items() if key != "machine_guid" and value}


def _anchor_path() -> Path:
    override = os.environ.get("UP_HW_ANCHOR", "").strip()
    if override:
        return Path(override)
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        return Path(local) / "UangPengiriman" / "hardware-anchor.json"
    return Path.home() / ".local" / "share" / "UangPengiriman" / "hardware-anchor.json"


def _read_anchored_guid() -> str:
    try:
        data = json.loads(_anchor_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(data, dict):
        return ""
    return _clean(str(data.get("machine_guid") or ""))


def _remember_guid(guid: str) -> None:
    if _read_anchored_guid() == guid:
        return
    path = _anchor_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps({"machine_guid": guid}, separators=(",", ":")),
            encoding="utf-8",
        )
        temporary.replace(path)
    except OSError:
        return


def _read_text(path: Path) -> str:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return _clean(raw)
