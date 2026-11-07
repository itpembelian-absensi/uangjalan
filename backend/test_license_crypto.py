"""Uji tanda tangan lisensi, kunci hardware, dan penolakan jam mundur."""

from __future__ import annotations

import base64
import json
import secrets
import threading
from datetime import date, timedelta

from app.licensing.codec import (
    LicenseError,
    build_payload,
    parse_license_text,
    render_license,
    verify_license_document,
)
from app.licensing.ed25519 import public_from_seed, sign_message, verify_signature
from app.licensing.gate import is_license_exempt
from app.licensing.hardware import format_hardware_id
from app.licensing.registry import claim, serve_activation
from app.licensing import service


HW = format_hardware_id(
    {
        "machine_guid": "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE",
        "smbios_uuid": "11111111-2222-3333-4444-555555555555",
        "board_serial": "BOARD-12345",
        "cpu_id": "BFEBFBFF000906EA",
    }
)


def _keys():
    seed = secrets.token_bytes(32)
    return seed, public_from_seed(seed)


def _license(
    private,
    *,
    hw=HW,
    expires: date | None = None,
    issued: date | None = None,
    activation_url: str | None = None,
) -> str:
    today = issued or date(2026, 10, 10)
    return render_license(
        private,
        build_payload(
            customer_name="PT Contoh",
            hardware_id=hw,
            issued_on=today,
            expires_on=expires,
            activation_url=activation_url,
        ),
    )


def _use_license_dir(tmp_path, monkeypatch, public) -> None:
    public_path = tmp_path / "vendor_public.pem"
    body = base64.b64encode(public).decode("ascii")
    public_path.write_text(
        f"{service.PUBLIC_HEADER}\n{body}\n{service.PUBLIC_FOOTER}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(service, "PUBLIC_KEY_PATH", public_path)
    monkeypatch.setattr(service, "LICENSE_PATH", tmp_path / "license.lic")
    monkeypatch.setattr(service, "STATE_PATH", tmp_path / ".license_state.json")
    monkeypatch.setattr(service, "BIND_PATH", tmp_path / ".license_bind.json")
    monkeypatch.setattr(service, "hardware_id", lambda: HW)
    service._verified_cache = None


def test_ed25519_matches_rfc8032():
    seed = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    public = public_from_seed(seed)
    assert public.hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    signature = sign_message(b"", seed)
    assert (
        signature.hex()
        == "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
    )
    assert verify_signature(b"", signature, public) is True
    other = format_hardware_id({"machine_guid": "ZZZZZZZZ-YYYY-XXXX-WWWW-VVVVVVVVVVVV"})
    assert HW.startswith("UP-")
    assert HW != other
    assert len(HW.split("-")) == 9


def test_hardware_id_stays_when_other_parts_appear():
    guid = {"machine_guid": "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE"}
    with_parts = {
        **guid,
        "smbios_uuid": "11111111-2222-3333-4444-555555555555",
        "board_serial": "BOARD-12345",
        "cpu_id": "BFEBFBFF000906EA",
    }
    assert format_hardware_id(guid) == format_hardware_id(with_parts)


def test_hardware_id_stays_when_guid_read_fails(tmp_path, monkeypatch):
    from app.licensing import hardware

    anchor = tmp_path / "hardware-anchor.json"
    monkeypatch.setenv("UP_HW_ANCHOR", str(anchor))
    monkeypatch.setattr(hardware.os, "name", "nt")
    guid = "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE"
    monkeypatch.setattr(hardware, "_windows_machine_guid", lambda: guid)
    monkeypatch.setattr(hardware, "_powershell_components", lambda: {})
    hardware.reset_hardware_cache()
    try:
        first = hardware.hardware_id()
        monkeypatch.setattr(hardware, "_windows_machine_guid", lambda: "")
        monkeypatch.setattr(
            hardware,
            "_powershell_components",
            lambda: {"board_serial": "BOARD-999", "cpu_id": "DEADBEEF"},
        )
        hardware.reset_hardware_cache()
        assert hardware.hardware_id() == first
        assert first == format_hardware_id({"machine_guid": guid})
    finally:
        hardware.reset_hardware_cache()


def test_live_machine_guid_replaces_saved_anchor(tmp_path, monkeypatch):
    from app.licensing import hardware

    monkeypatch.setenv("UP_HW_ANCHOR", str(tmp_path / "hardware-anchor.json"))
    monkeypatch.setattr(hardware.os, "name", "nt")
    monkeypatch.setattr(hardware, "_powershell_components", lambda: {})
    monkeypatch.setattr(hardware, "_windows_machine_guid", lambda: "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE")
    hardware.reset_hardware_cache()
    try:
        first = hardware.hardware_id()
        monkeypatch.setattr(hardware, "_windows_machine_guid", lambda: "BBBBBBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF")
        hardware.reset_hardware_cache()
        second = hardware.hardware_id()
        assert second != first
        assert second == format_hardware_id({"machine_guid": "BBBBBBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF"})
    finally:
        hardware.reset_hardware_cache()


def test_valid_license_verifies():
    private, public = _keys()
    raw, signature = parse_license_text(_license(private, expires=date(2027, 10, 10)))
    payload = verify_license_document(
        raw, signature, public_key=public, hardware_id=HW, today=date(2026, 10, 10)
    )
    assert payload["customer_name"] == "PT Contoh"
    assert payload["hardware_id"] == HW


def test_tampered_license_is_rejected():
    private, public = _keys()
    raw, signature = parse_license_text(_license(private))
    flipped = bytearray(raw)
    flipped[20] ^= 0x01
    try:
        verify_license_document(
            bytes(flipped), signature, public_key=public, hardware_id=HW, today=date(2026, 10, 10)
        )
    except LicenseError as exc:
        assert "tidak sah" in str(exc)
    else:
        raise AssertionError("lisensi yang diubah harus ditolak")


def test_wrong_computer_is_rejected():
    private, public = _keys()
    other = format_hardware_id({"machine_guid": "FEDCBA98-7654-3210-ABCD-ABCDEFABCDEF"})
    raw, signature = parse_license_text(_license(private, hw=other))
    try:
        verify_license_document(
            raw, signature, public_key=public, hardware_id=HW, today=date(2026, 10, 10)
        )
    except LicenseError as exc:
        assert "tidak cocok" in str(exc)
    else:
        raise AssertionError("hardware lain harus ditolak")


def test_expired_license_is_rejected():
    private, public = _keys()
    raw, signature = parse_license_text(
        _license(private, issued=date(2025, 1, 1), expires=date(2025, 12, 31))
    )
    try:
        verify_license_document(
            raw, signature, public_key=public, hardware_id=HW, today=date(2026, 10, 10)
        )
    except LicenseError as exc:
        assert "kedaluwarsa" in str(exc)
    else:
        raise AssertionError("lisensi kedaluwarsa harus ditolak")


def test_activate_and_clock_rollback(tmp_path, monkeypatch):
    private, public = _keys()
    public_path = tmp_path / "vendor_public.pem"
    body = base64.b64encode(public).decode("ascii")
    public_path.write_text(
        f"{service.PUBLIC_HEADER}\n{body}\n{service.PUBLIC_FOOTER}\n",
        encoding="utf-8",
    )
    license_path = tmp_path / "license.lic"
    state_path = tmp_path / ".license_state.json"
    monkeypatch.setattr(service, "PUBLIC_KEY_PATH", public_path)
    monkeypatch.setattr(service, "LICENSE_PATH", license_path)
    monkeypatch.setattr(service, "STATE_PATH", state_path)
    monkeypatch.setattr(service, "hardware_id", lambda: HW)

    text = _license(private, issued=date.today(), expires=date.today() + timedelta(days=30))
    status = service.activate_license(text)
    assert status["ok"] is True
    assert status["customer_name"] == "PT Contoh"

    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["last_seen"] = int(state["last_seen"]) + service.CLOCK_GRACE_SECONDS + 3600
    state["mac"] = service._mac(state["license_id"], state["last_seen"], HW)
    state_path.write_text(json.dumps(state), encoding="utf-8")

    blocked = service.current_status()
    assert blocked["ok"] is False
    assert "mundur" in blocked["message"]


def test_unbound_license_locks_to_first_computer(tmp_path, monkeypatch):
    private, public = _keys()
    _use_license_dir(tmp_path, monkeypatch, public)
    text = _license(private, hw=None, issued=date.today(), expires=date.today() + timedelta(days=30))
    assert service.activate_license(text)["ok"] is True
    assert service.activate_license(text)["ok"] is True
    assert service.current_status()["ok"] is True

    other = format_hardware_id({"machine_guid": "FEDCBA98-7654-3210-ABCD-ABCDEFABCDEF"})
    monkeypatch.setattr(service, "hardware_id", lambda: other)
    service._verified_cache = None
    try:
        service.activate_license(text)
    except LicenseError as exc:
        assert "komputer lain" in str(exc)
    else:
        raise AssertionError("komputer lain harus ditolak")


def test_activation_server_rejects_second_computer(tmp_path, monkeypatch):
    private, public = _keys()
    store = tmp_path / "activations.json"
    server = serve_activation("127.0.0.1", 0, private, public, store)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        _use_license_dir(tmp_path, monkeypatch, public)
        text = _license(
            private,
            hw=None,
            issued=date.today(),
            expires=date.today() + timedelta(days=30),
            activation_url=f"http://127.0.0.1:{port}",
        )
        assert service.activate_license(text)["ok"] is True

        other = format_hardware_id({"machine_guid": "FEDCBA98-7654-3210-ABCD-ABCDEFABCDEF"})
        monkeypatch.setattr(service, "BIND_PATH", tmp_path / "other-bind.json")
        monkeypatch.setattr(service, "LICENSE_PATH", tmp_path / "other-license.lic")
        monkeypatch.setattr(service, "STATE_PATH", tmp_path / "other-state.json")
        monkeypatch.setattr(service, "hardware_id", lambda: other)
        service._verified_cache = None
        try:
            service.activate_license(text)
        except LicenseError as exc:
            assert "komputer lain" in str(exc)
        else:
            raise AssertionError("komputer kedua harus ditolak")

        monkeypatch.setattr(service, "BIND_PATH", tmp_path / "reinstall-bind.json")
        monkeypatch.setattr(service, "hardware_id", lambda: HW)
        service._verified_cache = None
        assert service.activate_license(text)["ok"] is True
    finally:
        server.shutdown()
        server.server_close()


def test_registry_claim_is_single_use(tmp_path):
    private, public = _keys()
    store = tmp_path / "activations.json"
    text = _license(private, hw=None, issued=date.today(), expires=date.today() + timedelta(days=10))
    other = format_hardware_id({"machine_guid": "FEDCBA98-7654-3210-ABCD-ABCDEFABCDEF"})
    claim(store, text, HW, private_seed=private, public_key=public, today=date.today())
    claim(store, text, HW, private_seed=private, public_key=public, today=date.today())
    try:
        claim(store, text, other, private_seed=private, public_key=public, today=date.today())
    except LicenseError as exc:
        assert "komputer lain" in str(exc)
    else:
        raise AssertionError("klaim kedua harus ditolak")


def test_license_routes_stay_open_when_locked(monkeypatch):
    monkeypatch.setenv("MODE", "production")
    monkeypatch.delenv("UP_DESKTOP", raising=False)
    assert is_license_exempt("/api/license/status", "GET")
    assert is_license_exempt("/api/license/install/", "POST")
    assert is_license_exempt("/api/auth/login", "OPTIONS")
    assert not is_license_exempt("/api/auth/login", "POST")
    assert not is_license_exempt("/api/customers", "GET")


def test_local_development_skips_license(monkeypatch):
    monkeypatch.setenv("MODE", "development")
    monkeypatch.delenv("UP_DESKTOP", raising=False)
    assert is_license_exempt("/docs", "GET")
    assert is_license_exempt("/api/customers", "GET")


def test_desktop_shell_opens_before_license(monkeypatch):
    monkeypatch.setenv("UP_DESKTOP", "1")
    monkeypatch.setenv("MODE", "development")
    assert is_license_exempt("/", "GET")
    assert is_license_exempt("/login", "GET")
    assert not is_license_exempt("/api/customers", "GET")
    assert not is_license_exempt("/login", "POST")
