"""The game engine: state, real-time updates, commands and rendering."""

import random
import time

from . import loader
from .grid import (WORLD, LAND, LAND_SIZE, in_bounds, num_to_rc, rc_to_num,
                   land_index, land_num, land_center, land_cells, sgn)
from .entities import Unit, Building

ENEMY_STIPEND = 3.0   # extra dollars per second the AI receives to build with

# ----- terminal colours (ANSI) -------------------------------------------------
RESET = "\033[0m"
COLORS = {
    "player": "32",   # green
    "enemy": "31",    # red
    "neutral": "90",  # grey
    "building": "33", # yellow
}


def _paint(text, code, on):
    return f"\033[{code}m{text}{RESET}" if on else text


def enemy_of(owner):
    return "enemy" if owner == "player" else "player"


class Game:
    def __init__(self, base_dir, use_color=True):
        self.unit_data = loader.load_units(base_dir)
        self.building_data = loader.load_buildings(base_dir)
        self.use_color = use_color

        self.units = {}        # id -> Unit
        self.buildings = {}    # id -> Building
        self.owners = ["neutral"] * (LAND * LAND)
        self.money = {"player": 0.0, "enemy": 0.0}
        self.selected = {"player": None, "enemy": None}
        self.log = []
        self.revealed_until = {"player": {}, "enemy": {}}  # per side drone reveals
        self.blasts = []           # transient blast markers for the UI
        self.irradiated = {}       # land index -> timestamp it stays unusable
        self._irr = set()          # land indices currently irradiated (this tick)
        self._walled = {}          # land index -> owner of the wall sealing it
        self.home = {}             # side -> its home land index
        self.winner = None         # None, "player" or "enemy" (the side that won)
        self.ai_enabled = True     # turned off for human-vs-human games

        self.running = True
        self.start_time = None
        self.last_update = None
        self.enemy_last_action = 0.0

    def _now(self):
        """Current game clock (consistent with whatever time update() runs on)."""
        return self.last_update if self.last_update is not None else time.time()

    # ---------------------------------------------------------------- setup
    def new_game(self):
        now = time.time()
        self.start_time = now
        self.last_update = now
        self.money = {"player": 500.0, "enemy": 250.0}

        # AI pacing: it develops quietly first and only attacks after a grace
        # period. It takes just ONE action every 5-10 seconds, so it builds up
        # slowly instead of rushing.
        self.ai_attack_after = now + 60   # no offensive moves for the first minute
        self.ai_next_action = now + 8
        self.ai_next_strike = now + 65    # first heavy-weapon strike after grace
        self.ai_nukes_fired = 0           # the AI may fire at most ONE nuke ever
        self.ai_tick = 0
        self.winner = None

        # player home: bottom-left land area; enemy home: top-right
        player_home = land_index(22, 2)   # rows 20-24, cols 0-4
        enemy_home = land_index(2, 22)    # rows 0-4,  cols 20-24
        self.owners[player_home] = "player"
        self.owners[enemy_home] = "enemy"
        self.home = {"player": player_home, "enemy": enemy_home}
        self.irradiated = {}

        # starting buildings
        self._place_building("base", "player", 22, 2)
        self._place_building("base", "enemy", 2, 22)

        # a couple of starting troops each
        self._spawn("soldier", "player", 23, 4)
        self._spawn("soldier", "player", 24, 3)
        self._spawn("soldier", "enemy", 1, 20)
        self._spawn("soldier", "enemy", 0, 21)

        self.selected = {"player": (22, 2), "enemy": (2, 22)}
        self.log_msg("New game started. Type 'help' for commands.")

    def _place_building(self, key, owner, r, c):
        b = Building(self.building_data[key], owner, r, c)
        self.buildings[b.id] = b
        return b

    def _spawn(self, key, owner, r, c=None):
        """Create a unit. Accepts (r, c) as two args or as one (r, c) tuple."""
        if c is None and isinstance(r, tuple):
            r, c = r
        u = Unit(self.unit_data[key], owner, r, c)
        self.units[u.id] = u
        return u

    # ------------------------------------------------------------- lookups
    def unit_at(self, r, c):
        for u in self.units.values():
            if u.alive and u.r == r and u.c == c:
                return u
        return None

    def building_center_at(self, r, c):
        for b in self.buildings.values():
            if b.r == r and b.c == c:
                return b
        return None

    def building_covering(self, r, c):
        for b in self.buildings.values():
            if (r, c) in b.footprint():
                return b
        return None

    def log_msg(self, msg):
        self.log.append(msg)
        self.log = self.log[-8:]

    # ------------------------------------------------------------- update
    def update(self, now=None):
        if now is None:
            now = time.time()
        if self.winner is not None:
            return                 # game is decided; freeze the simulation
        if self.last_update is None:
            self.last_update = now
        dt = max(0.0, now - self.last_update)

        # which land areas are currently nuked (unusable)
        self._irr = {li for li, until in self.irradiated.items() if until > now}
        # which land areas are sealed by a wall, and who owns the wall
        self._walled = {}
        for b in self.buildings.values():
            if b.blocks_land:
                self._walled[land_index(b.r, b.c)] = b.owner

        # income: each owned, non-irradiated land area = 100 dollars per minute
        for side in ("player", "enemy"):
            owned = sum(1 for li, o in enumerate(self.owners)
                        if o == side and li not in self._irr)
            self.money[side] += owned * (100.0 / 60.0) * dt
        # the AI gets a small extra allowance so it can afford to build
        self.money["enemy"] += ENEMY_STIPEND * dt

        # decide what each unit should be moving toward this tick
        self._auto_targets(now)

        # move and fight
        for u in list(self.units.values()):
            if u.alive and u.target is not None and now >= u.next_step_at:
                self._step_unit(u, now)

        self.units = {i: u for i, u in self.units.items() if u.alive}
        self._apply_auras()

        self._recompute_owners()
        self._check_building_capture()
        self._check_victory()
        if self.ai_enabled:
            self._enemy_ai(now)
        self.blasts = [bl for bl in self.blasts if bl["until"] > now]
        self.irradiated = {li: u for li, u in self.irradiated.items() if u > now}

        self.last_update = now

    def _auto_targets(self, now):
        """Auto-engage: any unit sharing a land piece with an enemy attacks the
        nearest one. Otherwise it follows its standing order, or stays put."""
        for u in self.units.values():
            if not u.alive:
                continue
            # weapon units (artillery) hold position and fire on command rather
            # than charging into melee on their own
            if u.weapon:
                if u.order is not None and (u.r, u.c) == u.order:
                    u.order = None
                u.target = u.order
                continue
            foe = self._nearest_enemy_in_piece(u)
            if foe is not None:
                u.target = (foe.r, foe.c)        # chase the live position
            elif u.order is not None:
                if (u.r, u.c) == u.order:
                    u.order = None
                    u.target = None
                else:
                    u.target = u.order
            else:
                u.target = None

    def _nearest_enemy_in_piece(self, u):
        li = land_index(u.r, u.c)
        best, bestd = None, 10 ** 9
        for v in self.units.values():
            if not v.alive or v.owner == u.owner:
                continue
            if land_index(v.r, v.c) != li:
                continue
            d = abs(v.r - u.r) + abs(v.c - u.c)
            if d < bestd:
                best, bestd = v, d
        return best

    def _step_unit(self, u, now):
        if u.immobile:
            u.target = None
            return
        tr, tc = u.target
        if (u.r, u.c) == (tr, tc):
            u.target = None
            return
        dr, dc = sgn(tr - u.r), sgn(tc - u.c)
        interval = 1.0 / max(self.effective_speed(u), 0.0001)
        # try the diagonal first, then straighten out if blocked
        for sdr, sdc in ((dr, dc), (dr, 0), (0, dc)):
            if sdr == 0 and sdc == 0:
                continue
            nr, nc = u.r + sdr, u.c + sdc
            if not in_bounds(nr, nc):
                continue
            if land_index(nr, nc) in self._irr:
                continue  # can't enter a nuked land area
            wall_owner = self._walled.get(land_index(nr, nc))
            if wall_owner is not None and wall_owner != u.owner:
                continue  # an enemy wall seals this whole land area

            b = self.building_center_at(nr, nc)
            if b is not None:
                if b.owner != u.owner:
                    b.health -= self.effective_attack(u)
                    if b.health <= 0:
                        self.remove_building(b)
                        self.log_msg(f"{b.name} destroyed by {u.name}")
                    else:
                        self.log_msg(f"{u.name} hits {b.name} ({int(b.health)} hp)")
                    u.next_step_at = now + interval
                    return
                continue  # cannot pass through own building

            other = self.unit_at(nr, nc)
            if other is not None:
                if other.owner != u.owner:
                    if other.is_bomber:
                        # bombers can only be shot down by a plane, 50% chance
                        if u.is_air and not u.is_bomber:
                            if random.random() < 0.5:
                                other.health = 0
                                self.log_msg(f"{u.name} shot down the Bomber!")
                            else:
                                self.log_msg(f"{u.name} missed the Bomber.")
                            u.next_step_at = now + interval
                            return
                        continue  # ground units can't reach a flying bomber
                    other.health -= self.effective_attack(u)
                    u.health -= self.effective_attack(other)
                    if other.health <= 0:
                        self.log_msg(f"{u.name} destroyed {other.name}")
                    if u.health <= 0:
                        self.log_msg(f"{u.name} was destroyed in combat")
                    u.next_step_at = now + interval
                    return
                continue  # friendly in the way, try another direction

            u.r, u.c = nr, nc
            u.next_step_at = now + interval
            if (u.r, u.c) == (tr, tc):
                u.target = None
            return

        u.next_step_at = now + interval  # fully blocked, wait

    # ---- fort auras -------------------------------------------------------
    def _fort_bonus(self, u):
        """(bonus_hp, bonus_attack) from friendly forts in u's land piece."""
        hp = atk = 0
        li = land_index(u.r, u.c)
        for b in self.buildings.values():
            if b.owner == u.owner and land_index(b.r, b.c) == li:
                hp += b.aura_hp * b.level
                atk += b.aura_attack * b.level
        return hp, atk

    def effective_attack(self, u):
        return u.attack + self._fort_bonus(u)[1]

    def effective_speed(self, u):
        sp = u.speed
        li = land_index(u.r, u.c)
        for b in self.buildings.values():
            if (b.owner != u.owner and b.slow_pct > 0
                    and b.level >= b.slow_min_level
                    and land_index(b.r, b.c) == li):
                sp *= (1.0 - b.slow_pct / 100.0)
        return sp

    def _apply_auras(self):
        """Keep each unit's bonus HP in sync with the forts in its land piece."""
        for u in self.units.values():
            bonus = self._fort_bonus(u)[0]
            delta = bonus - u.fort_hp
            if delta > 0:
                u.max_health += delta
                u.health += delta
            elif delta < 0:
                u.max_health += delta
                if u.health > u.max_health:
                    u.health = u.max_health
                if u.health < 1:
                    u.health = 1
            u.fort_hp = bonus

    def _recompute_owners(self):
        pres = [[0, 0] for _ in range(LAND * LAND)]  # [player, enemy] counts
        for u in self.units.values():
            li = land_index(u.r, u.c)
            pres[li][0 if u.owner == "player" else 1] += 1
        for li in range(LAND * LAND):
            if li in self._irr:
                continue  # a nuked land's ownership is frozen until it clears
            p, e = pres[li]
            if p > 0 and e == 0:
                if self.owners[li] != "player":
                    self.log_msg(f"Captured land {li + 1}")
                self.owners[li] = "player"
            elif e > 0 and p == 0:
                self.owners[li] = "enemy"

    def _check_building_capture(self):
        for b in list(self.buildings.values()):
            opp = enemy_of(b.owner)
            for (r, c) in b.footprint():
                if in_bounds(r, c) and self.owners[land_index(r, c)] == opp:
                    self.remove_building(b)
                    self.log_msg(f"{b.name} lost - its land was captured")
                    break

    def remove_building(self, b):
        self.buildings.pop(b.id, None)

    def _check_victory(self):
        if self.winner is not None:
            return
        player_base = any(b.owner == "player" and b.key == "base"
                          for b in self.buildings.values())
        enemy_base = any(b.owner == "enemy" and b.key == "base"
                         for b in self.buildings.values())
        if not enemy_base:
            self.winner = "player"
            self.log_msg("The enemy's base has been destroyed!")
        elif not player_base:
            self.winner = "enemy"
            self.log_msg("The player's base has been destroyed!")

    # ------------------------------------------------------------ enemy AI
    def _enemy_ai(self, now):
        # the AI takes exactly ONE action every 5-10 seconds
        if now < self.ai_next_action:
            return
        self.ai_next_action = now + random.uniform(5.0, 10.0)
        self.ai_tick += 1
        elapsed = now - (self.start_time or now)
        past_grace = now >= self.ai_attack_after

        # rotate the priority order a little so it does a mix of things
        if not past_grace:
            order = ["build", "expand", "produce"]
        elif self.ai_tick % 2 == 0:
            order = ["strike", "attack", "produce", "build", "expand"]
        else:
            order = ["produce", "strike", "attack", "build", "expand"]

        for action in order:
            if action == "strike":
                if now >= self.ai_next_strike and self._ai_strike():
                    self.ai_next_strike = now + random.uniform(12.0, 20.0)
                    break
            elif action == "build" and self._ai_build():
                break
            elif action == "produce" and self._ai_produce(elapsed):
                break
            elif action == "expand" and self._ai_expand():
                break
            elif action == "attack" and self._ai_attack_one():
                break

    def _ai_produce(self, elapsed):
        army = sum(1 for u in self.units.values() if u.owner == "enemy")
        cap = min(2 + int(elapsed // 45), 10)   # grows by 1 every 45 seconds
        if army >= cap:
            return False
        blds = [b for b in self.buildings.values() if b.owner == "enemy"]
        blds.sort(key=lambda b: 0 if b.key == "factory" else 1)
        weapons_owned = sum(1 for u in self.units.values()
                            if u.owner == "enemy" and u.weapon)
        for b in blds:
            opts = [k for k in self.producible_by(b)
                    if self.unit_data[k].get("requires_level", 1) <= b.level
                    and self.money["enemy"] >= self.unit_data[k]["price"]]
            spot = self._free_ring(b)
            if not opts or not spot:
                continue
            weap = [k for k in opts if self.unit_data[k].get("blast_radius", 0) > 0
                    or self.unit_data[k].get("bomber")]
            army_units = [k for k in opts if k not in weap]
            # mostly build the army; occasionally add a weapon (max 2 kept)
            want_weapon = (self.ai_tick % 3 == 0) and weap and weapons_owned < 2
            pool = weap if want_weapon else (army_units or opts)
            key = max(pool, key=lambda k: self.unit_data[k]["price"])
            self.money["enemy"] -= self.unit_data[key]["price"]
            self._spawn(key, "enemy", spot[0], spot[1])
            return True
        return False

    def _ai_build(self):
        have = {b.key for b in self.buildings.values() if b.owner == "enemy"}
        if "factory" not in have:
            want = "factory"
        elif "silo" not in have and "silo" in self.building_data:
            want = "silo"
        elif "hangar" not in have:
            want = "hangar"
        elif "fort" not in have and "fort" in self.building_data:
            want = "fort"
        elif "wall" not in have and "wall" in self.building_data:
            want = "wall"
        else:
            for b in self.buildings.values():
                cost = b.price * b.level
                if (b.owner == "enemy" and b.level < b.max_level
                        and self.money["enemy"] >= cost):
                    self.money["enemy"] -= cost
                    b.level += 1
                    b.max_health += 100
                    b.health = b.max_health
                    return True
            return False

        data = self.building_data.get(want)
        if not data or self.money["enemy"] < data["price"]:
            return False
        for li, o in enumerate(self.owners):
            if o != "enemy":
                continue
            cr, cc = land_center(li)
            if all(in_bounds(cr + dr, cc + dc)
                   and not self.building_center_at(cr + dr, cc + dc)
                   and not self.unit_at(cr + dr, cc + dc)
                   for dr in (-1, 0, 1) for dc in (-1, 0, 1)):
                self.money["enemy"] -= data["price"]
                self._place_building(want, "enemy", cr, cc)
                self.log_msg(f"Enemy built a {data['name']}")
                return True
        return False

    def _ai_expand(self):
        if sum(1 for o in self.owners if o == "enemy") >= 6:
            return False
        targets = []
        for li, o in enumerate(self.owners):
            if o != "neutral":
                continue
            lr, lc = li // LAND, li % LAND
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nr, nc = lr + dr, lc + dc
                if 0 <= nr < LAND and 0 <= nc < LAND \
                        and self.owners[nr * LAND + nc] == "enemy":
                    targets.append(li)
                    break
        if not targets:
            return False
        for u in self.units.values():
            if (u.owner == "enemy" and u.order is None
                    and not u.immobile and not u.weapon):
                best = min(targets, key=lambda li: abs(land_center(li)[0] - u.r)
                           + abs(land_center(li)[1] - u.c))
                u.order = land_center(best)
                return True
        return False

    def _ai_attack_one(self):
        """Send a SINGLE available (non-weapon) unit at the player."""
        player_lands = [i for i, o in enumerate(self.owners) if o == "player"]
        if not player_lands:
            return False
        avail = [u for u in self.units.values()
                 if u.owner == "enemy" and not u.immobile and not u.weapon
                 and (u.order is None
                      or self.owners[land_index(*u.order)] != "player")]
        reserve = 2                       # keep a couple of units home to defend
        for u in avail[reserve:]:
            tgt = self._nearest_player_target(u, player_lands)
            if tgt:
                u.order = tgt
                return True
        return False

    def _best_player_target(self):
        """Square to aim a heavy weapon at: the densest cluster of player units,
        otherwise the player's base."""
        pts = [(u.r, u.c) for u in self.units.values() if u.owner == "player"]
        if pts:
            best, best_n = pts[0], -1
            for (r, c) in pts:
                n = sum(1 for (rr, cc) in pts
                        if abs(rr - r) <= 2 and abs(cc - c) <= 2)
                if n > best_n:
                    best, best_n = (r, c), n
            return best
        for b in self.buildings.values():
            if b.owner == "player" and b.key == "base":
                return (b.r, b.c)
        return None

    def _ai_strike(self):
        """Fire one heavy weapon the AI owns at the player."""
        target = self._best_player_target()
        if target is None:
            return False
        tr, tc = target
        now = time.time()

        # 1) a reloaded bomber (free)
        for u in self.units.values():
            if (u.owner == "enemy" and u.is_bomber
                    and now - u.last_fired >= u.reload):
                u.last_fired = now
                self._bomb_land(tr, tc, u.bomb_squares, u.blast_damage)
                return True
        # 2) artillery (if it can pay the ammo)
        for u in self.units.values():
            if (u.owner == "enemy" and u.weapon and not u.is_bomber
                    and u.blast_radius > 0 and self.money["enemy"] >= u.ammo_cost):
                self.money["enemy"] -= u.ammo_cost
                self._detonate(tr, tc, u.blast_radius, u.blast_damage, "Artillery")
                return True
        # 3) a silo: nuke (at most once, never the player's home) or a missile
        for b in self.buildings.values():
            if b.owner != "enemy" or not b.weapon:
                continue
            li = land_index(tr, tc)
            if (b.can_nuke and self.ai_nukes_fired < 1
                    and li != self.home.get("player")
                    and self.money["enemy"] >= b.nuke_cost):
                self.ai_nukes_fired += 1
                self.money["enemy"] -= b.nuke_cost
                self._nuke_land(li, b.nuke_damage, b.nuke_lockout)
                return True
            if self.money["enemy"] >= b.ammo_cost:
                self.money["enemy"] -= b.ammo_cost
                self._detonate(tr, tc, b.blast_radius, b.blast_damage, "Missile")
                return True
        return False

    def producible_by(self, building):
        """What a building can make: its own list PLUS any unit whose
        'produced_by' points at it. So adding a unit file with
        produced_by set is enough - no need to edit the building."""
        allowed = list(building.produces)
        for key, data in self.unit_data.items():
            if data.get("produced_by") == building.key and key not in allowed:
                allowed.append(key)
        return allowed

    def _nearest_player_target(self, u, player_lands):
        best, bestd = None, 1e9
        for v in self.units.values():
            if v.owner == "player":
                d = abs(v.r - u.r) + abs(v.c - u.c)
                if d < bestd:
                    best, bestd = (v.r, v.c), d
        if best:
            return best
        for li in player_lands:
            cr, cc = land_center(li)
            d = abs(cr - u.r) + abs(cc - u.c)
            if d < bestd:
                best, bestd = (cr, cc), d
        return best

    def _free_ring(self, b):
        for (r, c) in b.ring():
            if in_bounds(r, c) and self.unit_at(r, c) is None \
                    and self.building_center_at(r, c) is None:
                return (r, c)
        return None

    # ------------------------------------------------------------ commands
    def process_command(self, text, side="player"):
        parts = text.split()
        if not parts:
            return
        cmd, args = parts[0].lower(), parts[1:]
        handler = {
            "select": self._cmd_select, "sel": self._cmd_select,
            "build": self._cmd_build,
            "produce": self._cmd_produce, "make": self._cmd_produce,
            "move": self._cmd_move,
            "fire": self._cmd_fire, "shoot": self._cmd_fire,
            "nuke": self._cmd_nuke,
            "upgrade": self._cmd_upgrade, "level": self._cmd_upgrade,
            "delete": self._cmd_delete,
            "drone": self._cmd_drone,
            "money": self._cmd_money, "cash": self._cmd_money,
            "help": self._cmd_help,
            "quit": self._cmd_quit, "exit": self._cmd_quit,
        }.get(cmd)
        if handler is None:
            self.log_msg(f"Unknown command: {cmd}  (try 'help')")
            return
        handler(args, side)

    def _need_selected(self, side):
        if self.selected[side] is None:
            self.log_msg("Select a square first: select <number>")
            return None
        return self.selected[side]

    def _cmd_select(self, args, side):
        if not args or not args[0].isdigit():
            self.log_msg("Usage: select <square number 1-625>")
            return
        n = int(args[0])
        if not (1 <= n <= WORLD * WORLD):
            self.log_msg(f"Square must be 1-{WORLD * WORLD}")
            return
        self.selected[side] = num_to_rc(n)
        self.log_msg(self._describe(self.selected[side]))

    def _describe(self, cell):
        r, c = cell
        n = rc_to_num(r, c)
        ln = land_num(r, c)
        owner = self.owners[land_index(r, c)]
        bits = [f"Sq {n} (land {ln}, {owner})"]
        b = self.building_center_at(r, c)
        if b:
            line = (f"{b.owner} {b.name} L{b.level} "
                    f"hp{int(b.health)}/{b.max_health} "
                    f"makes:{','.join(self.producible_by(b)) or '-'}")
            if b.weapon:
                line += (f" [FIRES {2 * b.blast_radius + 1}x{2 * b.blast_radius + 1} "
                         f"dmg{b.blast_damage} ammo${b.ammo_cost}]")
            bits.append(line)
        u = self.unit_at(r, c)
        if u:
            line = (f"{u.owner} {u.name} hp{int(u.health)}/{u.max_health} "
                    f"spd{u.speed} atk{u.attack}")
            if u.weapon:
                line += (f" [FIRES {2 * u.blast_radius + 1}x{2 * u.blast_radius + 1} "
                         f"dmg{u.blast_damage} ammo${u.ammo_cost}]")
            bits.append(line)
        if not b and not u:
            bits.append("empty")
        return " | ".join(bits)

    def _cmd_build(self, args, side):
        cell = self._need_selected(side)
        if cell is None:
            return
        if not args:
            self.log_msg(f"Usage: build <{'/'.join(self.building_data)}>")
            return
        key = args[0].lower()
        if key not in self.building_data:
            self.log_msg(f"No such building '{key}'")
            return
        r, c = cell
        if self.owners[land_index(r, c)] != side:
            self.log_msg("You can only build on land you own.")
            return
        if land_index(r, c) in self._active_irradiated():
            self.log_msg("That land is irradiated - you can't build there yet.")
            return
        data = self.building_data[key]
        # footprint must be in bounds and clear
        for (fr, fc) in [(r + dr, c + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)]:
            if not in_bounds(fr, fc):
                self.log_msg("Building would go off the map.")
                return
            if self.building_center_at(fr, fc) or self.unit_at(fr, fc):
                self.log_msg("Not enough clear space for the 3x3 building.")
                return
        if self.money[side] < data["price"]:
            self.log_msg(f"Need ${data['price']}, have ${int(self.money[side])}.")
            return
        self.money[side] -= data["price"]
        self._place_building(key, side, r, c)
        self.log_msg(f"Built {data['name']} at square {rc_to_num(r, c)}.")

    def _cmd_produce(self, args, side):
        cell = self._need_selected(side)
        if cell is None:
            return
        b = self.building_center_at(*cell)
        if b is None or b.owner != side:
            self.log_msg("Select one of your buildings first.")
            return
        options = self.producible_by(b)
        if not args:
            self.log_msg(f"This {b.name} makes: {', '.join(options) or 'nothing'}")
            return
        key = args[0].lower()
        if key not in options:
            self.log_msg(f"{b.name} cannot make '{key}'.")
            return
        data = self.unit_data[key]
        need = data.get("requires_level", 1)
        if b.level < need:
            self.log_msg(f"{b.name} must be level {need} to make {data['name']}.")
            return
        if self.money[side] < data["price"]:
            self.log_msg(f"Need ${data['price']}, have ${int(self.money[side])}.")
            return
        spot = self._free_ring(b)
        if spot is None:
            self.log_msg("No free spawn square around the building.")
            return
        self.money[side] -= data["price"]
        self._spawn(key, side, spot[0], spot[1])
        self.log_msg(f"Produced {data['name']} at square {rc_to_num(*spot)}.")

    def _cmd_move(self, args, side):
        cell = self._need_selected(side)
        if cell is None:
            return
        u = self.unit_at(*cell)
        if u is None or u.owner != side:
            self.log_msg("Select one of your units first.")
            return
        if u.immobile:
            self.log_msg(f"{u.name} can't move - it stays at its hangar.")
            return
        if not args or not args[0].isdigit():
            self.log_msg("Usage: move <target square number>")
            return
        n = int(args[0])
        if not (1 <= n <= WORLD * WORLD):
            self.log_msg("Target out of range.")
            return
        u.order = num_to_rc(n)
        self.log_msg(f"{u.name} ordered to square {n}.")

    def _cmd_upgrade(self, args, side):
        cell = self._need_selected(side)
        if cell is None:
            return
        b = self.building_center_at(*cell)
        if b is None or b.owner != side:
            self.log_msg("Select one of your buildings first.")
            return
        if b.level >= b.max_level:
            self.log_msg(f"{b.name} is already max level ({b.max_level}).")
            return
        cost = b.price * b.level
        if self.money[side] < cost:
            self.log_msg(f"Upgrade costs ${cost}, have ${int(self.money[side])}.")
            return
        self.money[side] -= cost
        b.level += 1
        b.max_health += 100
        b.health = b.max_health
        self.log_msg(f"{b.name} upgraded to level {b.level}.")

    def _cmd_delete(self, args, side):
        cell = self._need_selected(side)
        if cell is None:
            return
        b = self.building_center_at(*cell)
        if b is None or b.owner != side:
            self.log_msg("Select one of your buildings first.")
            return
        self.remove_building(b)
        self.log_msg(f"Deleted {b.name}.")

    def _cmd_drone(self, args, side):
        if not args or not args[0].isdigit():
            self.log_msg("Usage: drone <land area 1-25>   (reveals it for 8s, $10)")
            return
        ln = int(args[0])
        if not (1 <= ln <= LAND * LAND):
            self.log_msg("Land area must be 1-25.")
            return
        if self.money[side] < 10:
            self.log_msg("A drone costs $10.")
            return
        self.money[side] -= 10
        self.revealed_until[side][ln - 1] = time.time() + 8
        self.log_msg(f"Drone scanning land {ln} for 8 seconds.")

    def _cmd_fire(self, args, side):
        cell = self._need_selected(side)
        if cell is None:
            return
        weapon = None
        u = self.unit_at(*cell)
        if u is not None and u.owner == side and u.weapon:
            weapon = u
        else:
            b = self.building_center_at(*cell)
            if b is not None and b.owner == side and b.weapon:
                weapon = b
        if weapon is None:
            self.log_msg("Select your artillery, missile silo or bomber first.")
            return
        if not args or not args[0].isdigit():
            self.log_msg("Usage: fire <target square>   (hits a whole zone)")
            return
        n = int(args[0])
        if not (1 <= n <= WORLD * WORLD):
            self.log_msg("Target out of range.")
            return
        tr, tc = num_to_rc(n)

        # bomber: no ammo, but it has a reload timer; bombs a land piece
        if isinstance(weapon, Unit) and weapon.is_bomber:
            now = time.time()
            if now - weapon.last_fired < weapon.reload:
                wait = weapon.reload - (now - weapon.last_fired)
                self.log_msg(f"Bomber is reloading ({wait:.0f}s).")
                return
            weapon.last_fired = now
            self._bomb_land(tr, tc, weapon.bomb_squares, weapon.blast_damage)
            return

        if self.money[side] < weapon.ammo_cost:
            self.log_msg(f"Ammo costs ${weapon.ammo_cost}, "
                         f"have ${int(self.money[side])}.")
            return
        self.money[side] -= weapon.ammo_cost
        label = "Missile" if isinstance(weapon, Building) else "Artillery"
        self._detonate(tr, tc, weapon.blast_radius, weapon.blast_damage, label)

    def _detonate(self, tr, tc, radius, damage, label):
        cells = []
        hit_u = hit_b = 0
        for r in range(tr - radius, tr + radius + 1):
            for c in range(tc - radius, tc + radius + 1):
                if not in_bounds(r, c):
                    continue
                cells.append((r, c))
                u = self.unit_at(r, c)
                if u is not None and not u.is_bomber:   # bombers fly above blasts
                    u.health -= damage                  # friendly fire included
                    hit_u += 1
                b = self.building_center_at(r, c)
                if b is not None:
                    b.health -= damage
                    hit_b += 1
                    if b.health <= 0:
                        self.remove_building(b)
        self.units = {i: x for i, x in self.units.items() if x.alive}
        self.blasts.append({"cells": cells, "until": time.time() + 1.5})
        size = 2 * radius + 1
        self.log_msg(f"{label} hit square {rc_to_num(tr, tc)} "
                     f"({size}x{size} zone): {hit_u} units, {hit_b} buildings hit.")

    def _bomb_land(self, tr, tc, count, damage):
        """Bomb up to `count` squares in the target square's land piece,
        favouring squares that have something on them."""
        li = land_index(tr, tc)
        cells = land_cells(li)

        def occupied(cell):
            return (self.unit_at(*cell) is not None
                    or self.building_center_at(*cell) is not None)

        chosen = [(tr, tc)] if (tr, tc) in cells else []
        for cell in cells:                       # then other occupied squares
            if len(chosen) >= count:
                break
            if cell not in chosen and occupied(cell):
                chosen.append(cell)
        if len(chosen) < count:                  # pad with nearest squares
            rest = sorted((c for c in cells if c not in chosen),
                          key=lambda cc: abs(cc[0] - tr) + abs(cc[1] - tc))
            chosen += rest[:count - len(chosen)]

        hit_u = hit_b = 0
        for (r, c) in chosen:
            u = self.unit_at(r, c)
            if u is not None and not u.is_bomber:
                u.health -= damage
                hit_u += 1
            b = self.building_center_at(r, c)
            if b is not None:
                b.health -= damage
                hit_b += 1
                if b.health <= 0:
                    self.remove_building(b)
        self.units = {i: x for i, x in self.units.items() if x.alive}
        self.blasts.append({"cells": chosen, "until": time.time() + 1.5})
        self.log_msg(f"Bomber hit land {li + 1} ({len(chosen)} squares): "
                     f"{hit_u} units, {hit_b} buildings hit.")

    def _active_irradiated(self, now=None):
        if now is None:
            now = time.time()
        return {li for li, until in self.irradiated.items() if until > now}

    def _cmd_nuke(self, args, side):
        cell = self._need_selected(side)
        if cell is None:
            return
        b = self.building_center_at(*cell)
        if b is None or b.owner != side or not b.can_nuke:
            self.log_msg("Select your missile silo first (only it can nuke).")
            return
        if not args or not args[0].isdigit():
            self.log_msg("Usage: nuke <target square>   (wipes its whole land)")
            return
        n = int(args[0])
        if not (1 <= n <= WORLD * WORLD):
            self.log_msg("Target out of range.")
            return
        tr, tc = num_to_rc(n)
        li = land_index(tr, tc)
        if li == self.home.get(enemy_of(b.owner)):
            self.log_msg("You can't nuke the enemy's home base land.")
            return
        if self.money[side] < b.nuke_cost:
            self.log_msg(f"A nuke costs ${b.nuke_cost}, "
                         f"have ${int(self.money[side])}.")
            return
        self.money[side] -= b.nuke_cost
        self._nuke_land(li, b.nuke_damage, b.nuke_lockout)

    def _nuke_land(self, li, damage, lockout):
        cells = land_cells(li)
        killed = destroyed = 0
        for (r, c) in cells:
            u = self.unit_at(r, c)
            if u is not None and not u.is_bomber:
                u.health -= damage
                if u.health <= 0:
                    killed += 1
            bld = self.building_center_at(r, c)
            if bld is not None:
                bld.health -= damage
                if bld.health <= 0:
                    self.remove_building(bld)
                    destroyed += 1
        self.units = {i: x for i, x in self.units.items() if x.alive}
        self.irradiated[li] = time.time() + lockout
        self.blasts.append({"cells": cells, "until": time.time() + 1.5})
        self.log_msg(f"NUKE on land {li + 1}: {killed} units, {destroyed} "
                     f"buildings destroyed. Area sealed for {int(lockout)}s.")

    def _cmd_money(self, args, side):
        self.log_msg(f"You have ${int(self.money[side])}.")

    def _cmd_help(self, args, side):
        self.log_msg("Commands: select N | build K | produce K | move N | "
                     "fire N | nuke N | upgrade | delete | drone N | money | quit")

    def _cmd_quit(self, args, side):
        self.running = False

    # ------------------------------------------------------------- render
    def _visible_lands(self, side, now):
        vis = set()
        for li, o in enumerate(self.owners):
            if o == side:
                vis.add(li)
            if self.revealed_until[side].get(li, 0) > now:
                vis.add(li)
        for u in self.units.values():
            if u.owner == side:
                vis.add(land_index(u.r, u.c))
        return vis

    def frame(self, side="player", now=None):
        """Structured snapshot from one side's point of view. Owners are
        relabelled so the viewer is always 'player' (green) and the opponent
        'enemy' (red), which keeps the renderer side-agnostic."""
        if now is None:
            now = time.time()
        foe = enemy_of(side)
        vis = self._visible_lands(side, now)

        def rel(owner):
            if owner == side:
                return "player"
            if owner == foe:
                return "enemy"
            return "neutral"

        land_owners = [[rel(self.owners[land_index(r, c)]) for c in range(WORLD)]
                       for r in range(WORLD)]
        cells = [[(".", land_owners[r][c]) for c in range(WORLD)]
                 for r in range(WORLD)]
        for b in self.buildings.values():
            if b.owner == foe and land_index(b.r, b.c) not in vis:
                continue
            cells[b.r][b.c] = (b.symbol, rel(b.owner))
        for u in self.units.values():
            if u.owner == foe and land_index(u.r, u.c) not in vis:
                continue
            cells[u.r][u.c] = (u.symbol, rel(u.owner))

        elapsed = int(now - (self.start_time or now))
        mine = sum(1 for o in self.owners if o == side)
        theirs = sum(1 for o in self.owners if o == foe)
        selected = self.selected[side]
        sel = "-" if selected is None else str(rc_to_num(*selected))
        status = [
            f"Time   {elapsed // 60:02d}:{elapsed % 60:02d}",
            f"Money  ${int(self.money[side])}",
            f"Lands  {mine}   (enemy {theirs})",
            f"Square {sel}",
        ]
        desc = self._describe(selected) if selected is not None else ""

        # health readout for whatever the viewer has selected
        selected_info = None
        if selected is not None:
            ent = self.unit_at(*selected) or self.building_center_at(*selected)
            if ent is not None and not (ent.owner == foe
                                        and land_index(*selected) not in vis):
                selected_info = {
                    "name": ent.name, "owner": rel(ent.owner),
                    "level": getattr(ent, "level", None),
                    "health": int(ent.health), "max_health": int(ent.max_health),
                }

        blast_cells = set()
        for bl in self.blasts:
            if bl["until"] > now:
                blast_cells.update(bl["cells"])
        irr_cells = set()
        for li in self._active_irradiated(now):
            irr_cells.update(land_cells(li))
        walled_cells = set()
        for b in self.buildings.values():
            if not b.blocks_land:
                continue
            li = land_index(b.r, b.c)
            if b.owner == side or li in vis:
                walled_cells.update(land_cells(li))

        game_over = ("win" if self.winner == side
                     else "lose" if self.winner else None)
        return {
            "cells": cells,
            "land_owners": land_owners,
            "selected": selected,
            "selected_info": selected_info,
            "status": status,
            "desc": desc,
            "log": list(self.log),
            "blasts": blast_cells,
            "irradiated": irr_cells,
            "walled": walled_cells,
            "game_over": game_over,
        }

    def render(self, now=None):
        if now is None:
            now = time.time()
        vis = self._visible_lands("player", now)

        # base terrain symbol per cell, coloured by land owner
        cells = [[("." , self.owners[land_index(r, c)]) for c in range(WORLD)]
                 for r in range(WORLD)]

        # buildings
        for b in self.buildings.values():
            li = land_index(b.r, b.c)
            if b.owner == "enemy" and li not in vis:
                continue
            cells[b.r][b.c] = (b.symbol, b.owner)

        # units
        for u in self.units.values():
            li = land_index(u.r, u.c)
            if u.owner == "enemy" and li not in vis:
                continue
            cells[u.r][u.c] = (u.symbol, u.owner)

        out = [self._header()]
        for r in range(WORLD):
            if r % LAND_SIZE == 0 and r != 0:
                out.append(self._blank_separator())
            out.append(self._row(r, cells[r]))
        out.append("")
        out.append(self._hud(now))
        return "\n".join(out)

    def _header(self):
        tens = "    "
        units = "    "
        for c in range(WORLD):
            if c % LAND_SIZE == 0 and c != 0:
                tens += "  "
                units += "  "
            col = c + 1
            tens += (str(col // 10) if col >= 10 else " ") + " "
            units += str(col % 10) + " "
        return tens + "\n" + units

    def _blank_separator(self):
        return "    " + "- " * (WORLD + (LAND - 1))

    def _row(self, r, row_cells):
        label = f"{r * WORLD + 1:>3} "
        s = label
        for c in range(WORLD):
            if c % LAND_SIZE == 0 and c != 0:
                s += "| "
            ch, owner = row_cells[c]
            painted = _paint(ch, COLORS.get(owner, "0"), self.use_color)
            if self.selected["player"] == (r, c):
                painted = _paint(ch, "7", self.use_color)  # inverse video
            s += painted + " "
        return s

    def _hud(self, now):
        elapsed = int(now - (self.start_time or now))
        owned = sum(1 for o in self.owners if o == "player")
        enemy_lands = sum(1 for o in self.owners if o == "enemy")
        sel_cell = self.selected["player"]
        sel = "-" if sel_cell is None else str(rc_to_num(*sel_cell))
        lines = [
            f"Time {elapsed // 60:02d}:{elapsed % 60:02d}   "
            f"Money ${int(self.money['player'])}   "
            f"Your lands {owned}   Enemy lands {enemy_lands}   "
            f"Selected sq {sel}",
        ]
        if sel_cell is not None:
            lines.append("  " + self._describe(sel_cell))
        lines.append("")
        for m in self.log:
            lines.append("  " + m)
        return "\n".join(lines)
