"""Graphical front-end (Tkinter).

Starting the GUI shows a small menu: Single Player, Host a LAN Game, or Join a
LAN Game. In multiplayer, one player hosts (their machine runs the world and
reads out its IP) and the friend joins by typing that IP. Each player controls
their own side and sees the opponent through fog of war.

Layout once in a game:
  - top-left: all the commands as buttons
  - left:     the event log, a selected-unit health bar, and a type-in box
  - right:    the map. CLICK a square to select it.

Run with:  python gui.py
Tkinter is included with standard Python on Windows and macOS. On some Linux
systems install it once with:  sudo apt install python3-tk
"""

import tkinter as tk
from tkinter import ttk

from engine.grid import WORLD, rc_to_num, land_num, land_index

# ---- map geometry (kept as plain functions so they can be unit-tested) -------
MARGIN = 14
CELL = 22
GAP = 6
GROUP = 5  # land piece is 5x5 squares


def cell_pos(i):
    """Pixel offset of grid line i (used for both rows and columns)."""
    return MARGIN + i * CELL + (i // GROUP) * GAP


CANVAS_W = cell_pos(WORLD - 1) + CELL + MARGIN
CANVAS_H = CANVAS_W


def hit_test(x, y):
    """Pixel (x, y) -> (row, col) or None if the click missed a square."""
    col = row = None
    for i in range(WORLD):
        if cell_pos(i) <= x < cell_pos(i) + CELL:
            col = i
            break
    for i in range(WORLD):
        if cell_pos(i) <= y < cell_pos(i) + CELL:
            row = i
            break
    if row is None or col is None:
        return None
    return row, col


LAND_FILL = {"player": "#cfe8cf", "enemy": "#e8cfcf", "neutral": "#ececec"}
INK = {"player": "#0a6b0a", "enemy": "#a31515", "neutral": "#444444"}


class App:
    def __init__(self, root, controller):
        self.root = root
        self.controller = controller
        self.pending = None  # None, "move", "fire", "nuke" or "drone"
        self.fr = controller.step()

        root.title("War Game")
        root.configure(bg="#f4f4f4")

        left = tk.Frame(root, bg="#f4f4f4", width=420)
        left.pack(side="left", fill="y", padx=8, pady=8)
        left.pack_propagate(False)

        right = tk.Frame(root, bg="#f4f4f4")
        right.pack(side="left", fill="both", expand=True, padx=(0, 8), pady=8)

        self._build_commands(left)
        self._build_log(left)
        self._build_map(right)

        root.bind("<Escape>", lambda e: self._set_pending(None))
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._schedule()

    def _on_close(self):
        try:
            self.controller.stop()
        except Exception:
            pass
        self.root.destroy()

    # ----------------------------------------------------------- left panel
    def _build_commands(self, parent):
        box = tk.LabelFrame(parent, text="Commands", bg="#f4f4f4", padx=6, pady=6)
        box.pack(fill="x")

        def grid_buttons(row_label, entries):
            tk.Label(box, text=row_label, bg="#f4f4f4", anchor="w",
                     font=("TkDefaultFont", 9, "bold")).pack(fill="x", pady=(4, 0))
            frame = tk.Frame(box, bg="#f4f4f4")
            frame.pack(fill="x")
            cols = 3
            for i in range(cols):
                frame.grid_columnconfigure(i, weight=1, uniform="cmd")
            for i, (text, cmd) in enumerate(entries):
                ttk.Button(frame, text=text, command=cmd).grid(
                    row=i // cols, column=i % cols, sticky="ew", padx=2, pady=2)

        # buttons are generated from the loaded files, so new units/buildings
        # show up here automatically; labels are just the name, so they fit and
        # the rows wrap when there are many.
        grid_buttons("Build:", [
            (data["name"], (lambda k=key: self._do(f"build {k}")))
            for key, data in self.controller.buildings()
        ])
        grid_buttons("Make (from selected building):", [
            (data["name"], (lambda k=key: self._do(f"produce {k}")))
            for key, data in self.controller.units()
        ])
        grid_buttons("Actions:", [
            ("Move", lambda: self._set_pending("move")),
            ("Fire", lambda: self._set_pending("fire")),
            ("Nuke", lambda: self._set_pending("nuke")),
            ("Drone", lambda: self._set_pending("drone")),
            ("Upgrade", lambda: self._do("upgrade")),
            ("Delete", lambda: self._do("delete")),
        ])

        self.hint_var = tk.StringVar(value="Click a square on the map to select it.")
        tk.Label(box, textvariable=self.hint_var, bg="#f4f4f4", fg="#1565ff",
                 anchor="w", wraplength=390, justify="left").pack(fill="x", pady=(6, 0))

    def _build_log(self, parent):
        self.status_var = tk.StringVar(value="")
        tk.Label(parent, textvariable=self.status_var, bg="#222", fg="#eee",
                 anchor="w", padx=6, pady=3, font=("TkFixedFont", 10)
                 ).pack(fill="x", pady=(8, 0))

        # selected-entity health readout (shows when you click a unit/building)
        self.sel_var = tk.StringVar(value="Click a unit or building to inspect it.")
        tk.Label(parent, textvariable=self.sel_var, bg="#f4f4f4", anchor="w",
                 font=("TkDefaultFont", 9, "bold")).pack(fill="x", pady=(6, 0))
        self.hpbar = tk.Canvas(parent, height=18, bg="#e6e6e6",
                               highlightthickness=1, highlightbackground="#bbb")
        self.hpbar.pack(fill="x", pady=(0, 4))

        self.log = tk.Text(parent, height=14, bg="#111", fg="#ddd",
                           insertbackground="#ddd", font=("TkFixedFont", 10),
                           state="disabled", wrap="word", padx=6, pady=6)
        self.log.pack(fill="both", expand=True, pady=4)

        entry_row = tk.Frame(parent, bg="#f4f4f4")
        entry_row.pack(fill="x")
        tk.Label(entry_row, text=">", bg="#f4f4f4").pack(side="left")
        self.entry = tk.Entry(entry_row, font=("TkFixedFont", 11))
        self.entry.pack(side="left", fill="x", expand=True, padx=4)
        self.entry.bind("<Return>", self._on_entry)
        self.entry.focus_set()

    def _build_map(self, parent):
        self.canvas = tk.Canvas(parent, width=CANVAS_W, height=CANVAS_H,
                                bg="#f8f8f8", highlightthickness=1,
                                highlightbackground="#ccc")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_click)

    # ----------------------------------------------------------- actions
    def _do(self, command):
        self.controller.send(command)
        self._set_pending(None)
        self.entry.focus_set()

    def _on_entry(self, _event):
        cmd = self.entry.get().strip()
        self.entry.delete(0, "end")
        if cmd:
            self._do(cmd)

    def _set_pending(self, mode):
        self.pending = mode
        if mode == "move":
            self.hint_var.set("Move: now click the destination square.")
        elif mode == "fire":
            self.hint_var.set("Fire: select your artillery/silo, then click the "
                              "target. The blast hits a whole zone - including "
                              "your own troops.")
        elif mode == "nuke":
            self.hint_var.set("Nuke: select your missile silo, then click a "
                              "square. It wipes that whole land area and seals "
                              "it for 4 minutes (not the enemy's home).")
        elif mode == "drone":
            self.hint_var.set("Drone: now click any square in the land to scan ($10).")
        else:
            self.hint_var.set("Click a square on the map to select it.")

    def _on_click(self, event):
        hit = hit_test(event.x, event.y)
        if hit is None:
            return
        r, c = hit
        if self.pending == "move":
            self._do(f"move {rc_to_num(r, c)}")
        elif self.pending == "fire":
            self._do(f"fire {rc_to_num(r, c)}")
        elif self.pending == "nuke":
            self._do(f"nuke {rc_to_num(r, c)}")
        elif self.pending == "drone":
            self._do(f"drone {land_num(r, c)}")
        else:
            self._do(f"select {rc_to_num(r, c)}")

    # ----------------------------------------------------------- loop / draw
    def _schedule(self):
        try:
            if not self.root.winfo_exists():
                return
            self.fr = self.controller.step()
            self._redraw()
            self._refresh_log()
        except tk.TclError:
            return
        except Exception:
            pass
        self.root.after(150, self._schedule)

    def _redraw(self):
        cv = self.canvas
        cv.delete("all")
        fr = self.fr
        cells = fr["cells"]
        land_owners = fr["land_owners"]
        selected = fr["selected"]
        irradiated = fr.get("irradiated", set())
        walled = fr.get("walled", set())
        for r in range(WORLD):
            y0 = cell_pos(r)
            for c in range(WORLD):
                x0 = cell_pos(c)
                land = land_owners[r][c]
                if (r, c) in irradiated:
                    fill = "#7a4fa3"
                elif (r, c) in walled:
                    fill = "#b9b2a6"
                else:
                    fill = LAND_FILL[land]
                cv.create_rectangle(x0, y0, x0 + CELL, y0 + CELL,
                                    fill=fill, outline="#d2d2d2")
                ch, owner = cells[r][c]
                if ch != ".":
                    weight = "bold" if ch.isupper() else "normal"
                    cv.create_text(x0 + CELL / 2, y0 + CELL / 2, text=ch,
                                   fill=INK.get(owner, "#000"),
                                   font=("TkFixedFont", 12, weight))
        if selected is not None:
            sr, sc = selected
            x0, y0 = cell_pos(sc), cell_pos(sr)
            cv.create_rectangle(x0 + 1, y0 + 1, x0 + CELL - 1, y0 + CELL - 1,
                                outline="#1565ff", width=3)

        # active explosion zones (last ~1.5s after firing)
        for (br, bc) in fr.get("blasts", ()):
            x0, y0 = cell_pos(bc), cell_pos(br)
            cv.create_rectangle(x0, y0, x0 + CELL, y0 + CELL,
                                outline="#ff6a00", width=2)

        # win / lose banner
        over = fr.get("game_over")
        if over:
            msg, col = (("VICTORY", "#1a7d1a") if over == "win"
                        else ("DEFEAT", "#b01515"))
            cx, cy = CANVAS_W / 2, CANVAS_H / 2
            cv.create_rectangle(cx - 170, cy - 55, cx + 170, cy + 55,
                                fill="#000000", stipple="gray50", outline="")
            cv.create_text(cx, cy - 12, text=msg, fill=col,
                           font=("TkDefaultFont", 40, "bold"))
            cv.create_text(cx, cy + 30, fill="#ffffff",
                           text="Close the window to exit.",
                           font=("TkDefaultFont", 11))

    def _refresh_log(self):
        fr = self.fr
        self.status_var.set("    ".join(fr["status"]))

        # selected-entity health bar (from the frame, so it works over network)
        self.hpbar.delete("all")
        info = fr.get("selected_info")
        if info is not None:
            frac = max(0.0, min(1.0, info["health"] / max(1, info["max_health"])))
            w = self.hpbar.winfo_width() or 330
            col = "#1a9e1a" if frac > 0.5 else ("#d08a00" if frac > 0.25
                                                else "#c01818")
            self.hpbar.create_rectangle(0, 0, w * frac, 18, fill=col, outline="")
            lvl = f" L{info['level']}" if info.get("level") else ""
            self.sel_var.set(f"{info['owner']} {info['name']}{lvl}")
            self.hpbar.create_text(w / 2, 9,
                                   text=f"HP {info['health']} / {info['max_health']}",
                                   font=("TkDefaultFont", 9))
        else:
            self.sel_var.set("Click a unit or building to inspect it.")

        text = ""
        if fr["desc"]:
            text += "» " + fr["desc"] + "\n\n"
        text += "\n".join(fr["log"][-12:])
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", text)
        self.log.config(state="disabled")


class LocalController:
    """Single-player: the sim runs locally with the AI on."""
    def __init__(self, game):
        self.game = game
        game.ai_enabled = True

    def buildings(self):
        return sorted(self.game.building_data.items())

    def units(self):
        return sorted(self.game.unit_data.items())

    def step(self):
        self.game.update()
        return self.game.frame("player")

    def send(self, text):
        self.game.update()
        self.game.process_command(text, "player")

    def stop(self):
        pass


class HostController:
    """Host of a LAN game: authoritative game (AI off), serves one friend."""
    def __init__(self, game, server):
        self.game = game
        self.server = server
        game.ai_enabled = False

    def buildings(self):
        return sorted(self.game.building_data.items())

    def units(self):
        return sorted(self.game.unit_data.items())

    def step(self):
        with self.server.lock:
            self.server.apply_pending()
            self.game.update()
            mine = self.game.frame("player")
            theirs = self.game.frame("enemy")
        self.server.send_frame(theirs)
        return mine

    def send(self, text):
        with self.server.lock:
            self.game.process_command(text, "player")

    def stop(self):
        self.server.stop()


class NetClientController:
    """The friend: renders frames from the host and sends it commands."""
    def __init__(self, sock, building_data, unit_data):
        import threading
        from engine import net
        self._net = net
        self.sock = sock
        self._bdata = building_data
        self._udata = unit_data
        self._frame = net.blank_frame()
        self._lock = threading.Lock()
        self.running = True
        threading.Thread(target=self._recv_loop, daemon=True).start()

    def _recv_loop(self):
        while self.running:
            try:
                msg = self._net.recv_msg(self.sock)
            except Exception:
                with self._lock:
                    self._frame = dict(self._frame)
                    self._frame["log"] = ["Lost connection to the host."]
                return
            if msg.get("type") == "frame":
                fr = self._net.deserialize_frame(msg["frame"])
                with self._lock:
                    self._frame = fr

    def buildings(self):
        return sorted(self._bdata.items())

    def units(self):
        return sorted(self._udata.items())

    def step(self):
        with self._lock:
            return self._frame

    def send(self, text):
        try:
            self._net.send_msg(self.sock, {"type": "cmd", "text": text})
        except Exception:
            pass

    def stop(self):
        self.running = False
        try:
            self.sock.close()
        except OSError:
            pass


# ----------------------------------------------------------------- launcher
def _start_app(root, controller):
    for w in root.winfo_children():
        w.destroy()
    App(root, controller)


def _start_menu(root):
    import os
    import socket
    from engine import loader, net, server as server_mod
    from engine.game import Game

    base = os.path.dirname(os.path.abspath(__file__))
    root.title("War Game")
    root.configure(bg="#f4f4f4")
    menu = tk.Frame(root, bg="#f4f4f4", padx=24, pady=24)
    menu.pack()

    tk.Label(menu, text="WAR GAME", bg="#f4f4f4",
             font=("TkDefaultFont", 22, "bold")).pack(pady=(0, 16))
    status = tk.StringVar(value="")

    def single():
        game = Game(base, use_color=False)
        game.new_game()
        _start_app(root, LocalController(game))

    def host():
        game = Game(base, use_color=False)
        game.new_game()
        try:
            srv = server_mod.GameServer(game, net.PORT)
        except OSError as exc:
            status.set(f"Could not host: {exc}")
            return
        ip = net.get_lan_ip()
        game.log_msg(f"Hosting at {ip}:{net.PORT}")
        game.log_msg("Tell your friend to Join with that address.")
        _start_app(root, HostController(game, srv))

    def join():
        ip = ip_var.get().strip() or "127.0.0.1"
        status.set(f"Connecting to {ip}...")
        root.update_idletasks()
        try:
            sock = socket.create_connection((ip, net.PORT), timeout=6)
        except OSError as exc:
            status.set(f"Could not connect: {exc}")
            return
        bdata = loader.load_buildings(base)
        udata = loader.load_units(base)
        _start_app(root, NetClientController(sock, bdata, udata))

    ttk.Button(menu, text="Single Player", width=28, command=single
               ).pack(pady=4)
    ttk.Button(menu, text="Host a LAN Game (play a friend)", width=28,
               command=host).pack(pady=4)

    join_row = tk.Frame(menu, bg="#f4f4f4")
    join_row.pack(pady=(12, 4))
    tk.Label(join_row, text="Host IP:", bg="#f4f4f4").pack(side="left")
    ip_var = tk.StringVar(value="")
    tk.Entry(join_row, textvariable=ip_var, width=16).pack(side="left", padx=6)
    ttk.Button(join_row, text="Join", command=join).pack(side="left")

    tk.Label(menu, textvariable=status, bg="#f4f4f4", fg="#1565ff").pack(pady=8)
    tk.Label(menu, bg="#f4f4f4", fg="#555", justify="left",
             text="Both players run this on the same Wi-Fi. One hosts and reads\n"
                  "out their IP; the other types it in and clicks Join.").pack()


def main():
    root = tk.Tk()
    _start_menu(root)
    root.mainloop()


if __name__ == "__main__":
    main()
