# Fort  -  a defensive building. It buffs YOUR units standing in its land
# piece and (from level 2) slows enemies who enter that piece.
#
#   - each level gives your units in this land piece +25 HP and +1 attack
#   - at level 2+, enemy units in this land piece move 10% slower
#
# Levels go up to 3. (Like every building, its 3x3 must fit on land you own.)

BUILDING = {
    "name": "Fort",
    "symbol": "T",
    "price": 250,
    "health": 800,
    "max_level": 3,
    "produces": [],

    # ---- aura settings (read by the engine; edit freely) ----
    "aura_hp_per_level": 25,     # +25 HP per fort level to friendly units here
    "aura_attack_per_level": 1,  # +1 attack per fort level to friendly units here
    "slow_enemy_pct": 10,        # enemies here move this % slower...
    "slow_min_level": 2,         # ...once the fort reaches this level
}
