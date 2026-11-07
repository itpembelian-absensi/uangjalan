"""Ed25519 (Bernstein, domain publik), disesuaikan untuk Python 3.

Dipakai untuk menandatangani lisensi tanpa pustaka native. Verifikasi memakai
kunci publik saja.
"""

from __future__ import annotations

import hashlib

_b = 256
_q = 2**255 - 19
_l = 2**252 + 27742317777372353535851937790883648493


def _H(message: bytes) -> bytes:
    return hashlib.sha512(message).digest()


def _inv(x: int) -> int:
    return pow(x, _q - 2, _q)


_d = (-121665 * _inv(121666)) % _q
_I = pow(2, (_q - 1) // 4, _q)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * _inv(_d * y * y + 1) % _q
    x = pow(xx, (_q + 3) // 8, _q)
    if (x * x - xx) % _q != 0:
        x = (x * _I) % _q
    if x % 2 != 0:
        x = _q - x
    return x


_By = (4 * _inv(5)) % _q
_Bx = _xrecover(_By)
_B = [_Bx, _By]


def _edwards(P, Q):
    x1, y1 = P
    x2, y2 = Q
    x3 = (x1 * y2 + x2 * y1) * _inv(1 + _d * x1 * x2 * y1 * y2)
    y3 = (y1 * y2 + x1 * x2) * _inv(1 - _d * x1 * x2 * y1 * y2)
    return [x3 % _q, y3 % _q]


def _scalarmult(P, e: int):
    result = [0, 1]
    base = [P[0], P[1]]
    while e:
        if e & 1:
            result = _edwards(result, base)
        base = _edwards(base, base)
        e >>= 1
    return result


def _encodeint(y: int) -> bytes:
    bits = [(y >> i) & 1 for i in range(_b)]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8)) for i in range(_b // 8))


def _encodepoint(P) -> bytes:
    x, y = P
    bits = [(y >> i) & 1 for i in range(_b - 1)] + [x & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8)) for i in range(_b // 8))


def _bit(h: bytes, i: int) -> int:
    return (h[i // 8] >> (i % 8)) & 1


def _hint(message: bytes) -> int:
    hashed = _H(message)
    return sum(2**i * _bit(hashed, i) for i in range(2 * _b))


def _public_point(seed: bytes):
    hashed = _H(seed)
    a = 2 ** (_b - 2) + sum(2**i * _bit(hashed, i) for i in range(3, _b - 2))
    return _scalarmult(_B, a), hashed, a


def _isoncurve(P) -> bool:
    x, y = P
    return (-x * x + y * y - 1 - _d * x * x * y * y) % _q == 0


def _decodeint(data: bytes) -> int:
    return sum(2**i * _bit(data, i) for i in range(_b))


def _decodepoint(data: bytes):
    y = sum(2**i * _bit(data, i) for i in range(_b - 1))
    x = _xrecover(y)
    if x & 1 != _bit(data, _b - 1):
        x = _q - x
    point = [x, y]
    if not _isoncurve(point):
        raise ValueError("poin tidak valid")
    return point


def public_from_seed(seed: bytes) -> bytes:
    if len(seed) != 32:
        raise ValueError("kunci privat harus 32 byte")
    point, _, _ = _public_point(seed)
    return _encodepoint(point)


def sign_message(message: bytes, seed: bytes) -> bytes:
    point, hashed, a = _public_point(seed)
    public = _encodepoint(point)
    nonce = _hint(hashed[_b // 8 : _b // 4] + message)
    R = _scalarmult(_B, nonce)
    S = (nonce + _hint(_encodepoint(R) + public + message) * a) % _l
    return _encodepoint(R) + _encodeint(S)


def verify_signature(message: bytes, signature: bytes, public: bytes) -> bool:
    if len(signature) != _b // 4 or len(public) != _b // 8:
        return False
    try:
        R = _decodepoint(signature[: _b // 8])
        A = _decodepoint(public)
        S = _decodeint(signature[_b // 8 : _b // 4])
        hashed = _hint(_encodepoint(R) + public + message)
        return _scalarmult(_B, S) == _edwards(R, _scalarmult(A, hashed))
    except (ValueError, IndexError):
        return False
