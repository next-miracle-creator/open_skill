"""Small local wire format, shared by two Python environments.

The worker and its client share only stdlib and NumPy here. Frames use raw
lossless arrays, not pickle.
An interrupted transaction closes the connection; effectful commands are never
automatically retried. This is a local trusted-process transport, not a server
to expose on the network.
"""

from dataclasses import dataclass, field
import json
import math
import select
import socket
import struct
from typing import Mapping

import numpy as np


_PREFIX = struct.Struct("!4sIQ")
_MAGIC = b"OSK1"
_DTYPES = {"|u1", "<f4", "<f8", "<i4", "<i8"}


class ProtocolError(RuntimeError):
    pass


@dataclass(frozen=True)
class Message:
    metadata: dict
    arrays: Mapping[str, np.ndarray] = field(default_factory=dict)


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError(f"duplicate wire key: {key}")
        result[key] = value
    return result


class Connection:
    def __init__(self, sock: socket.socket, *, timeout_sec: float = 120.,
                 max_payload_bytes: int = 256*1024*1024):
        if not math.isfinite(timeout_sec) or timeout_sec <= 0 or max_payload_bytes <= 0:
            raise ValueError("positive transport timeout and payload limit required")
        self.socket = sock
        self.socket.settimeout(timeout_sec)
        self.max_payload_bytes = max_payload_bytes
        self.closed = False

    def close(self):
        if not self.closed:
            self.closed = True
            self.socket.close()

    def _read(self, size):
        result = bytearray(size)
        view = memoryview(result)
        offset = 0
        while offset < size:
            count = self.socket.recv_into(view[offset:])
            if count == 0:
                raise EOFError("Isaac peer disconnected; last command outcome may be unknown")
            offset += count
        return result

    def send(self, metadata: dict, arrays: Mapping[str, np.ndarray] | None = None):
        if self.closed:
            raise ProtocolError("connection is closed; commands are not retried")
        try:
            descriptors, buffers, total = [], [], 0
            for name, value in (arrays or {}).items():
                if not isinstance(name, str) or not name:
                    raise ProtocolError("arrays need distinct nonempty names")
                value = np.asarray(value)
                dtype = value.dtype.newbyteorder("<")
                if dtype.str not in _DTYPES or value.ndim > 4:
                    raise ProtocolError("unsupported wire array dtype or rank")
                value = np.ascontiguousarray(value, dtype=dtype)
                total += value.nbytes
                descriptors.append(dict(name=name, dtype=dtype.str, shape=list(value.shape)))
                buffers.append(memoryview(value.reshape(-1)).cast("B"))
            header = json.dumps(dict(metadata=metadata, arrays=descriptors),
                allow_nan=False, separators=(",", ":")).encode("utf-8")
            if len(header) > 65536 or total > self.max_payload_bytes:
                raise ProtocolError("wire message exceeds the bounded frame size")
            self.socket.sendall(_PREFIX.pack(_MAGIC, len(header), total))
            self.socket.sendall(header)
            for buffer in buffers:
                self.socket.sendall(buffer)
        except BaseException:
            self.close()
            raise

    def receive(self, *, wait_for_message: bool = False) -> Message:
        if self.closed:
            raise ProtocolError("connection is closed")
        try:
            if wait_for_message:
                # Idle Planning has no execution-time deadline. Once a peer
                # starts a message, normal finite read deadlines apply.
                select.select([self.socket], [], [])
            magic, size, payload_size = _PREFIX.unpack(self._read(_PREFIX.size))
            if magic != _MAGIC or size > 65536 or payload_size > self.max_payload_bytes:
                raise ProtocolError("invalid wire prefix or bounded frame size")
            header = json.loads(self._read(size), object_pairs_hook=_no_duplicates,
                parse_constant=lambda _: (_ for _ in ()).throw(ProtocolError("nonfinite JSON")))
            if set(header) != {"metadata", "arrays"} or not isinstance(header["metadata"], dict):
                raise ProtocolError("invalid wire header")
            descriptors, count = [], 0
            for item in header["arrays"]:
                name, shape, dtype = item["name"], item["shape"], item["dtype"]
                if (not isinstance(name, str) or not name or name in {x[0] for x in descriptors}
                        or dtype not in _DTYPES or not isinstance(shape, list) or len(shape) > 4
                        or any(type(v) is not int or v < 0 for v in shape)):
                    raise ProtocolError("invalid wire array descriptor")
                nbytes = math.prod(shape)*np.dtype(dtype).itemsize
                count += nbytes
                if count > payload_size:
                    raise ProtocolError("array shape exceeds payload")
                descriptors.append((name, shape, dtype, nbytes))
            if count != payload_size:
                raise ProtocolError("array sizes disagree with payload")
            # One owned payload per message; immutable views avoid per-array copies.
            payload = bytes(self._read(payload_size))
            arrays, offset = {}, 0
            for name, shape, dtype, nbytes in descriptors:
                arrays[name] = np.frombuffer(payload, dtype=dtype, count=math.prod(shape),
                    offset=offset).reshape(shape)
                offset += nbytes
            return Message(header["metadata"], arrays)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
