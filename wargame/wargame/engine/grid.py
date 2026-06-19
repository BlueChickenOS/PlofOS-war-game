"""Coordinate math for the map.

The world is 5x5 land areas, each land area is 5x5 squares,
so the whole map is a 25x25 grid of squares.

Squares are numbered 1..625, left to right, top to bottom.
  square number = row * 25 + col + 1   (row, col are 0-based)
"""

LAND = 5          # land areas per side
LAND_SIZE = 5     # squares per side within one land area
WORLD = LAND * LAND_SIZE  # = 25 squares per side


def in_bounds(r, c):
    return 0 <= r < WORLD and 0 <= c < WORLD


def num_to_rc(n):
    idx = n - 1
    return idx // WORLD, idx % WORLD


def rc_to_num(r, c):
    return r * WORLD + c + 1


def land_index(r, c):
    """Which of the 25 land areas (0..24) the square belongs to."""
    return (r // LAND_SIZE) * LAND + (c // LAND_SIZE)


def land_num(r, c):
    return land_index(r, c) + 1


def land_center(land_idx):
    """Centre square (row, col) of a land area."""
    lr, lc = land_idx // LAND, land_idx % LAND
    return lr * LAND_SIZE + 2, lc * LAND_SIZE + 2


def land_cells(land_idx):
    """All 25 squares (row, col) of a land area."""
    lr, lc = land_idx // LAND, land_idx % LAND
    return [(r, c)
            for r in range(lr * LAND_SIZE, lr * LAND_SIZE + LAND_SIZE)
            for c in range(lc * LAND_SIZE, lc * LAND_SIZE + LAND_SIZE)]


def sgn(x):
    return (x > 0) - (x < 0)
