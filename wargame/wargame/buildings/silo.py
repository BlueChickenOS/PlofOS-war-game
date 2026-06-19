# Missile Silo  -  the only building that can launch missiles. It has two kinds
# of munition, both costing money per shot (no stockpile to manage):
#
#   * Normal missile  -> a 5x5 zone centred on the target square. Strong, but
#                        no lasting effect.  (Fire command)
#   * Nuke            -> wipes the WHOLE 5x5 land area you aim at and makes it
#                        unusable for 4 minutes (no entry, no income, frozen).
#                        Very strong, very expensive, and it CANNOT be aimed at
#                        the enemy's home base land.  (Nuke command)
#
# The silo can't move and the blasts hit everything in range, including you.

BUILDING = {
    "name": "Missile Silo",
    "symbol": "M",
    "price": 500,
    "health": 450,
    "max_level": 4,
    "produces": [],

    # ---- normal missile ----
    "blast_radius": 2,        # 2 -> a 5x5 zone
    "blast_damage": 80,
    "ammo_cost": 150,

    # ---- nuke ----
    "nuke": True,
    "nuke_damage": 1000,      # enough to flatten anything in the area
    "nuke_cost": 2000,        # pretty expensive
    "nuke_lockout": 240,      # seconds the land area stays unusable (4 minutes)
}
