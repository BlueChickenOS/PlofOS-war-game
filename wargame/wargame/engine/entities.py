"""Live objects placed on the map (built from the config dicts)."""

import itertools

_ids = itertools.count(1)


class Unit:
    def __init__(self, data, owner, r, c):
        self.id = next(_ids)
        self.key = data["key"]
        self.name = data["name"]
        self.symbol = data["symbol"]
        self.category = data.get("category", "unit")
        self.owner = owner
        self.max_health = data["health"]
        self.health = data["health"]
        self.speed = float(data.get("speed", 1.0))
        self.attack = data["attack"]
        self.r = r
        self.c = c
        self.order = None         # where the player/AI told it to go, or None
        self.target = None        # the square it is actually stepping toward now
        self.next_step_at = 0.0   # timestamp the unit may next move/fight
        # area-weapon stats (0 means "not a weapon")
        self.blast_radius = int(data.get("blast_radius", 0))
        self.blast_damage = int(data.get("blast_damage", 0))
        self.ammo_cost = int(data.get("ammo_cost", 0))
        self.bomb_squares = int(data.get("bomb_squares", 0))
        self.reload = float(data.get("reload", 0.0))
        self.last_fired = -1e9
        # plane / bomber / movement traits
        self.is_air = (self.category == "air") or bool(data.get("air", False))
        self.is_bomber = bool(data.get("bomber", False))
        self.immobile = bool(data.get("immobile", False))
        self.requires_level = int(data.get("requires_level", 1))
        self.weapon = (bool(data.get("weapon", False))
                       or self.blast_radius > 0 or self.is_bomber)
        self.fort_hp = 0          # bonus HP currently granted by a fort aura

    @property
    def alive(self):
        return self.health > 0


class Building:
    def __init__(self, data, owner, r, c):
        self.id = next(_ids)
        self.key = data["key"]
        self.name = data["name"]
        self.symbol = data["symbol"]
        self.owner = owner
        self.level = 1
        self.max_level = data.get("max_level", 4)
        self.produces = list(data.get("produces", []))
        self.price = data.get("price", 0)
        self.max_health = data.get("health", 500)
        self.health = self.max_health
        self.r = r                # centre square
        self.c = c
        # area-weapon stats (0 means "cannot fire")
        self.blast_radius = int(data.get("blast_radius", 0))
        self.blast_damage = int(data.get("blast_damage", 0))
        self.ammo_cost = int(data.get("ammo_cost", 0))
        self.weapon = bool(data.get("weapon", False)) or self.blast_radius > 0
        self.blocks_land = bool(data.get("blocks_land", False))
        # nuke capability (missile silo)
        self.can_nuke = bool(data.get("nuke", False))
        self.nuke_damage = int(data.get("nuke_damage", 0))
        self.nuke_cost = int(data.get("nuke_cost", 0))
        self.nuke_lockout = float(data.get("nuke_lockout", 0))
        # aura settings (forts): buffs to friendly units / slow to enemies
        self.aura_hp = int(data.get("aura_hp_per_level", 0))
        self.aura_attack = int(data.get("aura_attack_per_level", 0))
        self.slow_pct = int(data.get("slow_enemy_pct", 0))
        self.slow_min_level = int(data.get("slow_min_level", 99))

    def footprint(self):
        """All 9 squares of the 3x3 (centre + the 8 around it)."""
        return [(self.r + dr, self.c + dc)
                for dr in (-1, 0, 1) for dc in (-1, 0, 1)]

    def ring(self):
        """The 8 spawn squares around the centre."""
        return [(self.r + dr, self.c + dc)
                for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                if not (dr == 0 and dc == 0)]
