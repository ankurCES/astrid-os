#!/usr/bin/env python3
"""Seals a small text for one phone, the way ai-runtimed opens it (vela-rs/ai-runtimed: vault_open). usage: seal.py <serial number> < text > sealed
The key comes from the serial number alone. That keeps the text out of sight in an image, but it does not protect it from someone who has the phone."""
import hashlib, os, struct, sys


def chacha20(key, nonce, data, n=1):
    out = bytearray()
    for at in range(0, len(data), 64):
        s = [0x61707865, 0x3320646e, 0x79622d32, 0x6b206574, *struct.unpack('<8I', key), n + at // 64, *struct.unpack('<3I', nonce)]; x = s[:]
        def turn(a, b, c, d):
            for p, q, r, k in ((a, b, d, 16), (c, d, b, 12), (a, b, d, 8), (c, d, b, 7)): x[p] = (x[p] + x[q]) & 0xffffffff; v = x[r] ^ x[p]; x[r] = (v << k | v >> 32 - k) & 0xffffffff
        for _ in range(10):
            for q in ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15), (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)): turn(*q)
        out += bytes(a ^ b for a, b in zip(data[at:at + 64], struct.pack('<16I', *((a + b) & 0xffffffff for a, b in zip(x, s)))))
    return bytes(out)


def seal(serial, text):
    nonce = os.urandom(12); return b'VELA1' + nonce + chacha20(hashlib.sha256(b'vela-vault-v1:' + serial.encode()).digest(), nonce, hashlib.sha256(text).digest() + text)


if __name__ == '__main__':
    assert chacha20(bytes(range(32)), bytes.fromhex('000000090000004a00000000'), bytes(64))[:16].hex() == '10f1e7e4d13b5915500fdd1fa32071c4'  # RFC 8439, 2.3.2
    sys.stdout.buffer.write(seal(sys.argv[1], sys.stdin.buffer.read()))
