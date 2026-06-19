"""Full-screen curses front-end.

Paints a fixed layout that updates in real time:
  - the map on the left (no scrolling, redrawn in place)
  - status and the event log on the right
  - an input line at the bottom that shows what you type as you type it

The game keeps running while you think, so units move and money ticks up
on their own. Type a command and press Enter; Backspace edits; Esc or the
'quit' command exits.
"""

import curses

from .grid import WORLD, LAND_SIZE

# how far each column sits from the left, accounting for the "|" separators
LABEL_W = 4
SEP_COLS = (5, 10, 15, 20)


def _col_x(c):
    return LABEL_W + (c + c // LAND_SIZE) * 2


MAP_W = _col_x(WORLD - 1) + 2          # total width of the map block
MAP_TOP = 2                            # rows used by title + spacing
HEADER_ROWS = 2                        # tens + units ruler
MAP_BOTTOM = MAP_TOP + HEADER_ROWS + WORLD


def run(game):
    curses.wrapper(_loop, game)


def _loop(stdscr, game):
    curses.curs_set(1)
    try:
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_GREEN, -1)   # player
        curses.init_pair(2, curses.COLOR_RED, -1)     # enemy
        curses.init_pair(3, curses.COLOR_WHITE, -1)   # neutral
        has_color = True
    except curses.error:
        has_color = False

    pair = {"player": 1, "enemy": 2, "neutral": 3, "building": 3}
    stdscr.nodelay(True)
    stdscr.timeout(100)   # getch waits up to 100ms, so we loop ~10x/sec
    buf = ""

    while game.running:
        game.update()
        _draw(stdscr, game.frame(), buf, pair, has_color)

        try:
            ch = stdscr.getch()
        except KeyboardInterrupt:
            break
        if ch == -1:
            continue
        if ch in (curses.KEY_ENTER, 10, 13):
            cmd = buf.strip()
            buf = ""
            if cmd:
                first = cmd.split()[0].lower()
                if first in ("quit", "exit"):
                    game.running = False
                else:
                    game.process_command(cmd)
        elif ch in (curses.KEY_BACKSPACE, 127, 8):
            buf = buf[:-1]
        elif ch == 27:        # Esc
            game.running = False
        elif 32 <= ch <= 126:
            buf += chr(ch)


def _draw(stdscr, fr, buf, pair, has_color):
    stdscr.erase()
    maxy, maxx = stdscr.getmaxyx()

    def put(y, x, s, attr=0):
        if 0 <= y < maxy and 0 <= x < maxx and s:
            try:
                stdscr.addnstr(y, x, s, max(0, maxx - x - 1), attr)
            except curses.error:
                pass

    bold = curses.A_BOLD
    put(0, 0, "WAR GAME", bold)
    put(0, 10, "(type a command, Enter to run, Esc to quit)")

    # column ruler: tens line then units line
    tens = [" "] * WORLD
    units = [" "] * WORLD
    for c in range(WORLD):
        col = c + 1
        tens[c] = str(col // 10) if col >= 10 else " "
        units[c] = str(col % 10)
    for c in range(WORLD):
        put(MAP_TOP, _col_x(c), tens[c])
        put(MAP_TOP + 1, _col_x(c), units[c])

    # the map itself
    cells = fr["cells"]
    selected = fr["selected"]
    blasts = fr.get("blasts", set())
    irradiated = fr.get("irradiated", set())
    walled = fr.get("walled", set())
    grid_top = MAP_TOP + HEADER_ROWS
    for r in range(WORLD):
        y = grid_top + r
        put(y, 0, f"{r * WORLD + 1:>3}")
        for c in SEP_COLS:
            put(y, _col_x(c) - 2, "|")
        for c in range(WORLD):
            ch, owner = cells[r][c]
            attr = curses.color_pair(pair.get(owner, 3)) if has_color else 0
            if ch.isupper():
                attr |= bold
            if (r, c) in walled and ch == ".":
                ch = "="
            if (r, c) in irradiated and ch == ".":
                ch = "#"
            if (r, c) in blasts and ch == ".":
                ch = "*"
            if selected == (r, c):
                attr |= curses.A_REVERSE
            put(y, _col_x(c), ch, attr)

    # right-hand panel: status + event log
    px = MAP_W + 2
    py = MAP_TOP
    for line in fr["status"]:
        put(py, px, line)
        py += 1
    py += 1
    if fr["desc"]:
        put(py, px, "Selected:")
        put(py + 1, px, fr["desc"])
        py += 3
    put(py, px, "Log:", bold)
    py += 1
    for line in fr["log"][-8:]:
        put(py, px, line)
        py += 1

    # legend + command hint under the map
    hint_y = MAP_BOTTOM + 1
    put(hint_y, 0, "your land .   enemy/neutral hidden until scouted")
    put(hint_y + 1, 0,
        "commands: select N | build K | produce K | move N | "
        "upgrade | delete | drone N | money")

    # win / lose banner
    over = fr.get("game_over")
    if over:
        msg = "*** VICTORY ***" if over == "win" else "*** DEFEAT ***"
        put(MAP_TOP + WORLD // 2, MAP_W // 2 - len(msg) // 2, msg, bold)
        put(MAP_TOP + WORLD // 2 + 1, MAP_W // 2 - 11, "Press Esc to exit.")

    # input line at the very bottom
    in_y = min(hint_y + 3, maxy - 1)
    put(in_y, 0, "> " + buf)
    try:
        stdscr.move(in_y, min(2 + len(buf), maxx - 1))
    except curses.error:
        pass
    stdscr.refresh()
