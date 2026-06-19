# Bomber  -  a heavy plane built only by a LEVEL 2 hangar.
#
#   - it stays parked in a hangar slot and never moves
#   - it bombs 3 squares in a target land piece (no ammo cost), then reloads
#   - it can ONLY be shot down by another plane (a fighter), and even then the
#     attacking plane only succeeds 50% of the time. Ground units, artillery
#     and missiles cannot touch it.
#
# To use it: select the bomber, press Fire (or type 'fire <square>'), and click
# a square in the land piece you want to bomb.

UNIT = {
    "name": "Bomber",
    "symbol": "b",
    "category": "air",
    "health": 90,
    "speed": 0.0,            # it does not move
    "price": 300,
    "attack": 0,
    "produced_by": "hangar",
    "requires_level": 2,     # hangar must be level 2 to build it
    "immobile": True,        # stays in its hangar slot
    "bomber": True,          # gives it the bomber rules above

    # ---- weapon settings ----
    "bomb_squares": 3,       # how many squares in the land piece it hits
    "blast_damage": 60,      # damage to each bombed square
    "reload": 6,             # seconds between bombing runs
}
