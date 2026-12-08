"""ZEGO client join token (token04).

This mirrors ZEGOCLOUD's official `zego_server_assistant` token04 implementation
(the package is not published on PyPI), using `cryptography` instead of pycryptodome.
Binary layout, before base64:

    "04" + base64(
        expire (int64 big-endian, 8 bytes)
        iv_len (int16 big-endian, 2 bytes)
        iv     (16 ASCII bytes)
        cipher_len (int16 big-endian, 2 bytes)
        cipher (AES-256-CBC/PKCS#7 of the JSON payload, UTF-8)
    )
"""

import base64
import json
import secrets
import struct
import time

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.core.config import settings

IV_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyz"
BLOCK_SIZE = 16


class ZegoNotConfigured(RuntimeError):
    """ZEGO credentials are missing or malformed."""


def _pad(data: bytes, block_size: int = BLOCK_SIZE) -> bytes:
    padding = block_size - len(data) % block_size
    return data + bytes([padding]) * padding


def generate_token04(
    app_id: int,
    user_id: str,
    secret: str,
    effective_time_in_seconds: int,
    payload: str = "",
) -> str:
    """Build a ZEGO token04 string for `user_id`."""
    if not isinstance(app_id, int) or app_id <= 0:
        raise ValueError("app_id must be a positive integer")
    if not user_id:
        raise ValueError("user_id must not be empty")
    if len(secret) != 32:
        raise ValueError("server secret must be exactly 32 characters")
    if effective_time_in_seconds <= 0:
        raise ValueError("effective_time_in_seconds must be positive")

    create_time = int(time.time())
    expire_time = create_time + effective_time_in_seconds

    token_info = {
        "app_id": app_id,
        "user_id": user_id,
        "nonce": secrets.randbits(31),
        "ctime": create_time,
        "expire": expire_time,
        "payload": payload,
    }
    plaintext = json.dumps(token_info, separators=(",", ":"), ensure_ascii=False)

    iv = "".join(secrets.choice(IV_ALPHABET) for _ in range(BLOCK_SIZE)).encode()
    encryptor = Cipher(
        algorithms.AES(secret.encode("utf-8")), modes.CBC(iv)
    ).encryptor()
    ciphertext = encryptor.update(_pad(plaintext.encode("utf-8"))) + encryptor.finalize()

    packed = (
        struct.pack("!q", expire_time)
        + struct.pack("!h", len(iv))
        + iv
        + struct.pack("!h", len(ciphertext))
        + ciphertext
    )
    return "04" + base64.b64encode(packed).decode()


def generate_room_token(user_id: str, room_id: str) -> tuple[str, int]:
    """Token scoped to one call room.

    The payload restricts the holder to this room and grants login + publish, so a
    leaked token cannot be replayed to join another call.
    """
    if not settings.zego_configured:
        raise ZegoNotConfigured(
            "ZEGO is not configured: set ZEGO_APP_ID and a 32-character ZEGO_SERVER_SECRET"
        )

    ttl = settings.ZEGO_TOKEN_TTL_SECONDS
    payload = json.dumps(
        {
            "room_id": room_id,
            "privilege": {1: 1, 2: 1},  # 1 = log in to room, 2 = publish stream
            "stream_id_list": None,
        }
    )
    token = generate_token04(
        app_id=int(settings.ZEGO_APP_ID),
        user_id=user_id,
        secret=settings.ZEGO_SERVER_SECRET,
        effective_time_in_seconds=ttl,
        payload=payload,
    )
    return token, ttl
