# Artillery  -  a slow machine that bombards a 3x3 zone anywhere on the map.
# It does NOT charge into melee on its own; you aim it with the Fire command.
# WARNING: the blast hits EVERY unit and building in the zone, including yours.

UNIT = {
    "name": "Artillery",
    "symbol": "a",
    "category": "artillery",
    "health": 120,
    "speed": 0.4,            # very slow on its tracks
    "price": 220,
    "attack": 15,            # weak if something reaches it - keep it protected
    "produced_by": "factory",

    # ---- weapon settings (these make it an area weapon) ----
    "blast_radius": 1,       # 1 -> a 3x3 zone (radius 2 would be 5x5, etc.)
    "blast_damage": 55,      # damage dealt to everything in the zone
    "ammo_cost": 40,         # dollars paid per shot
}
