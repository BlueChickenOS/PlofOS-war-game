"""Host-side server: holds the authoritative game and serves one friend.

The host runs the game locally (as side 'player') and drives the simulation
from its own UI loop. This server just (a) collects the friend's commands into
a queue and (b) sends the friend the 'enemy'-perspective frame each tick.
"""

import socket
import threading

from . import net


class GameServer:
    def __init__(self, game, port=net.PORT):
        self.game = game
        self.port = port
        self.lock = threading.Lock()
        self.pending = []          # (side, command_text) from the friend
        self.client = None         # the friend's socket
        self.running = True
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("0.0.0.0", port))
        self._sock.listen(1)
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def _accept_loop(self):
        while self.running:
            try:
                conn, _addr = self._sock.accept()
            except OSError:
                return
            self.client = conn
            with self.lock:
                self.game.log_msg("A friend has joined the game!")
            threading.Thread(target=self._read_loop, args=(conn,),
                             daemon=True).start()

    def _read_loop(self, conn):
        while self.running:
            try:
                msg = net.recv_msg(conn)
            except (ConnectionError, OSError):
                with self.lock:
                    self.game.log_msg("The friend disconnected.")
                if self.client is conn:
                    self.client = None
                return
            if msg.get("type") == "cmd":
                with self.lock:
                    self.pending.append(("enemy", msg.get("text", "")))

    def apply_pending(self):
        """Call under self.lock: apply the friend's queued commands."""
        for side, text in self.pending:
            self.game.process_command(text, side)
        self.pending.clear()

    def send_frame(self, frame):
        conn = self.client
        if conn is None:
            return
        try:
            net.send_msg(conn, {"type": "frame",
                                "frame": net.serialize_frame(frame)})
        except (ConnectionError, OSError):
            self.client = None

    def stop(self):
        self.running = False
        try:
            self._sock.close()
        except OSError:
            pass
        if self.client:
            try:
                self.client.close()
            except OSError:
                pass
