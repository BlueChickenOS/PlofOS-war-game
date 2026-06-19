"""War game - terminal entry point.

Run it with:   python main.py

The screen updates live: units move, money ticks up, and the enemy acts on
its own. Type a command and press Enter. Backspace edits, Esc or 'quit' exits.

This uses the 'curses' library, which is built in on macOS and Linux.
On Windows, install it once with:   pip install windows-curses
"""

import os

from engine.game import Game


def _fallback_loop(game):
    """Plain loop used only if curses is unavailable."""
    def show():
        print("\033[2J\033[H", end="")
        print(game.render())
        print("\n(install 'windows-curses' for the live screen)")
        print("Type a command (or just Enter to refresh):")

    show()
    while game.running:
        try:
            raw = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        game.update()
        if raw:
            if raw.split()[0].lower() in ("quit", "exit"):
                break
            game.process_command(raw)
        show()


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    game = Game(base, use_color=True)
    game.new_game()

    try:
        from engine import ui_curses
    except ImportError:
        print("curses not found - falling back to the basic display.")
        print("On Windows run:  pip install windows-curses\n")
        _fallback_loop(game)
        return

    try:
        ui_curses.run(game)
    except Exception as exc:  # curses can fail on tiny/odd terminals
        print(f"Live screen could not start ({exc}); using basic display.\n")
        _fallback_loop(game)


if __name__ == "__main__":
    main()
