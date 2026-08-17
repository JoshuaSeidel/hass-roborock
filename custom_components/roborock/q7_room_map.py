"""Room-segment map support for B01/Q7 vacuums.

The official ``python-roborock`` protocol library exposes the raw B01/Q7
``service.upload_by_mapid`` command and the ``MAP_RESPONSE`` (protocol=301)
message type, but (as pinned in this integration's manifest, python-roborock
==4.17.1) does not yet implement decoding of the returned payload for Q7
devices the way it does for Q10 (``B01MapParser`` / ``MapContentTrait`` were
only added upstream in python-roborock v5.30.0+, a large jump we can't take
without re-validating every other device type this integration supports).

This module reimplements just the Q7 map fetch + decrypt + decode pipeline
locally, so Q7 room-segment cleaning works against the currently pinned
library version. The algorithm (map key derivation, AES-ECB + hex + zlib
layering, and the SCMap protobuf schema) matches python-roborock's own
upstream implementation (``roborock/protocols/b01_q7_protocol.py`` and
``roborock/map/b01_map_parser.py`` as of v5.30.0+, Apache-2.0), reproduced
here with attribution rather than imported, to avoid the version bump.
Once this integration's python-roborock pin is updated past v5.30.0, this
module should be deleted in favor of the upstream trait.

The vendored ``proto/b01_scmap_pb2.py`` (generated from
``proto/b01_scmap.proto``) is copied unmodified from python-roborock
(Apache-2.0) for the same reason.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import logging
import zlib
from dataclasses import dataclass
from typing import Any

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from roborock.exceptions import RoborockException
from roborock.protocols.b01_q7_protocol import (
    B01_VERSION,
    Q7RequestMessage,
    encode_mqtt_payload,
)
from roborock.roborock_message import RoborockMessage, RoborockMessageProtocol
from roborock.roborock_typing import RoborockB01Q7Methods

from .proto.b01_scmap_pb2 import RobotMap  # type: ignore[attr-defined]

_LOGGER = logging.getLogger(__name__)
_MAP_FETCH_TIMEOUT = 10.0


@dataclass(frozen=True)
class Q7Room:
    """A single room decoded from a Q7 SCMap payload."""

    room_id: int
    name: str


def create_map_key(serial: str, model: str) -> bytes:
    """Derive the B01/Q7 map-payload decryption key from device serial + model.

    This is a distinct key from the device's ``local_key`` used for normal
    RPC commands - the map payload uses its own AES key derived from the
    device identity instead.
    """
    from Crypto.Util.Padding import pad

    model_suffix = model.split(".")[-1]
    model_key = (model_suffix + "0" * 16)[:16].encode()
    material = f"{serial}+{model_suffix}+{serial}".encode()

    cipher = AES.new(model_key, AES.MODE_ECB)
    encrypted = cipher.encrypt(pad(material, AES.block_size))
    digest = hashlib.md5(base64.b64encode(encrypted), usedforsecurity=False).hexdigest()  # noqa: S324
    return digest[8:24].encode()


def decode_map_payload(raw_payload: bytes, map_key: bytes) -> bytes:
    """Decode a raw B01/Q7 MAP_RESPONSE payload into inflated SCMap bytes.

    Layering (outer to inner): base64 -> AES-ECB decrypt (PKCS7 padded,
    keyed by ``map_key``) -> ASCII hex string -> raw bytes -> zlib inflate.
    """
    blob = raw_payload.strip()
    padded_b64 = blob + b"=" * (-len(blob) % 4)
    try:
        encrypted_payload = base64.b64decode(padded_b64, validate=True)
    except binascii.Error as err:
        raise RoborockException("Failed to base64-decode B01 map payload") from err

    if len(encrypted_payload) % AES.block_size != 0:
        raise RoborockException(
            f"Unexpected encrypted B01 map payload length: {len(encrypted_payload)} "
            "(not a multiple of AES block size)"
        )

    try:
        decipher = AES.new(map_key, AES.MODE_ECB)
        decrypted = unpad(decipher.decrypt(encrypted_payload), AES.block_size)
        compressed_hex = decrypted.decode("ascii")
        compressed_payload = bytes.fromhex(compressed_hex)
        return zlib.decompress(compressed_payload)
    except (ValueError, UnicodeDecodeError, zlib.error) as err:
        raise RoborockException("Failed to decode B01 map payload") from err


def parse_scmap_rooms(inflated_scmap: bytes) -> list[Q7Room]:
    """Parse room id/name pairs out of an inflated SCMap protobuf payload."""
    msg = RobotMap()
    try:
        msg.ParseFromString(inflated_scmap)
    except Exception as err:  # noqa: BLE001 - protobuf raises its own DecodeError type
        raise RoborockException("Failed to parse B01 SCMap protobuf") from err

    rooms: list[Q7Room] = []
    for room in msg.roomDataInfo:
        if not room.HasField("roomId"):
            continue
        room_id = room.roomId
        name = room.roomName if room.HasField("roomName") else f"Room {room_id}"
        rooms.append(Q7Room(room_id=room_id, name=name))
    return rooms


async def fetch_raw_map_payload(channel: Any, map_id: int) -> bytes:
    """Send ``upload_by_mapid`` and return the raw MAP_RESPONSE payload.

    Mirrors the request/response correlation pattern python-roborock uses
    internally (publish + subscribe, matched by protocol + version), since
    the pinned library version doesn't expose a public helper for it yet.
    """
    request_message = Q7RequestMessage(
        dps=10000,
        command=RoborockB01Q7Methods.UPLOAD_BY_MAPID,
        params={"map_id": map_id},
    )
    roborock_message = encode_mqtt_payload(request_message)

    future: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()

    def on_message(response_message: RoborockMessage) -> None:
        if future.done():
            return
        if (
            response_message.protocol == RoborockMessageProtocol.MAP_RESPONSE
            and response_message.payload
            and response_message.version == B01_VERSION
        ):
            future.set_result(response_message.payload)

    unsub = await channel.subscribe(on_message)
    try:
        await channel.publish(roborock_message)
        return await asyncio.wait_for(future, timeout=_MAP_FETCH_TIMEOUT)
    except TimeoutError as err:
        raise RoborockException(
            f"B01 map fetch timed out after {_MAP_FETCH_TIMEOUT}s (map_id={map_id})"
        ) from err
    finally:
        unsub()


async def fetch_rooms(channel: Any, map_id: int, serial: str, model: str) -> list[Q7Room]:
    """Fetch and decode the room list for a Q7 device's current map."""
    raw_payload = await fetch_raw_map_payload(channel, map_id)
    map_key = create_map_key(serial, model)
    inflated = decode_map_payload(raw_payload, map_key)
    return parse_scmap_rooms(inflated)
