"""Tiny networking layer for LAN play.

Messages are length-prefixed JSON: a 4-byte big-endian length, then that many
bytes of UTF-8 JSON. That's all we need for a host and one friend on the same
Wi-Fi network.
"""

import json
import socket
import struct

PORT = 50007


def send_msg(sock, obj):
    data = json.dumps(obj).encode("utf-8")
    sock.sendall(struct.pack("!I", len(data)) + data)


def _recv_exactly(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("connection closed")
        buf += chunk
    return buf


def recv_msg(sock):
    (length,) = struct.unpack("!I", _recv_exactly(sock, 4))
    return json.loads(_recv_exactly(sock, length).decode("utf-8"))


def get_lan_ip():
    """Best-effort local network IP address to share with the friend."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))   # no packets sent; just picks the interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ---- frame (de)serialisation: sets/tuples aren't JSON-friendly --------------
def serialize_frame(fr):
    return {
        "cells": fr["cells"],
        "land_owners": fr["land_owners"],
        "selected": list(fr["selected"]) if fr["selected"] else None,
        "selected_info": fr["selected_info"],
        "status": fr["status"],
        "desc": fr["desc"],
        "log": fr["log"],
        "blasts": [list(c) for c in fr["blasts"]],
        "irradiated": [list(c) for c in fr["irradiated"]],
        "walled": [list(c) for c in fr["walled"]],
        "game_over": fr["game_over"],
    }


def deserialize_frame(d):
    d = dict(d)
    d["selected"] = tuple(d["selected"]) if d["selected"] else None
    d["cells"] = [[tuple(cell) for cell in row] for row in d["cells"]]
    d["blasts"] = {tuple(c) for c in d["blasts"]}
    d["irradiated"] = {tuple(c) for c in d["irradiated"]}
    d["walled"] = {tuple(c) for c in d["walled"]}
    return d


def blank_frame():
    return {
        "cells": [[(".", "neutral")] * 25 for _ in range(25)],
        "land_owners": [["neutral"] * 25 for _ in range(25)],
        "selected": None, "selected_info": None,
        "status": ["Connecting..."], "desc": "", "log": [],
        "blasts": set(), "irradiated": set(), "walled": set(),
        "game_over": None,
    }
