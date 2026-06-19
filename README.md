# PlofOS-war-game
A simple and easy war game that is not done yet. Note that this is made with AI and is part of a project and is for the point of testing and playing around with Claude. Note2 the wifi play is not yet fully done. You can play around with settings from units and or buildings as the files can be edited.
Open the file named GUI to play

Read me file:
# War Game

A 5x5 grid of land areas, each made of 5x5 squares (25x25 squares total).
Capture enemy land, build an economy, and wipe out the enemy.

## Run it

### Graphical version (recommended)

```
cd wargame
python gui.py
```

A window opens with the command buttons top-left, the event log and a type-in
box on the left, and the map on the right. **Click a square to select it** -
no more typing numbers. For commands that need a target, click the button then
click the map: press **Move** then click the destination, or **Drone** then
click a square to scan that land area. Esc cancels a pending click. You can
still type any command in the box at the bottom and press Enter.

Tkinter is included with standard Python on Windows and macOS. On some Linux
systems install it once with: `sudo apt install python3-tk`.

### Terminal version

```
cd wargame
python main.py
```

A full-screen live terminal layout (uses `curses`; on Windows install it with
`pip install windows-curses`). Falls back to a basic display if curses can't
start.

## How to add or change vehicles and buildings

This is the part built for easy tweaking. Each unit is one file in `units/`
and each building is one file in `buildings/`. To rebalance, just edit the
numbers.

To add a brand-new unit you only need **one file**: copy an existing unit,
rename it, change the values, and set `produced\_by` to a building (e.g.
`"factory"`). That's it - the game loads it on the next run, the matching
building can build it automatically (no need to edit the building file), and a
button for it appears in the GUI on its own. The file name is the keyword you
type (e.g. `units/rocket.py` -> `produce rocket`).

Unit fields: `name, symbol, category, health, speed (squares/sec), price, attack, produced\_by`.
Building fields: `name, symbol, price, health, max\_level, produces`.

## Commands

* `select N` - select square N (1-625) and show what's on it (in the GUI, just
click it; the panel shows the selected unit/building's name and a health bar)
* `build KEY` - build a building at the selected square
* `produce KEY` - make a unit from the selected building
* `move N` - send the selected unit to square N (auto-attacks enemies on the way)
* `fire N` - fire the selected artillery/silo/bomber at square N
* `nuke N` - launch a nuke from the selected silo at square N's land area
* `upgrade` - level the selected building up
* `delete` - remove the selected building
* `drone N` - reveal enemy land area N (1-25) for 8 seconds, costs $10
* `money`, `help`, `quit`

In the GUI everything is also a button, and clicking a square selects it. Click
any unit or building to see its **health bar** in the left panel.

Reading the map: row labels on the left are the first square number of that
row; column numbers run along the top. Square number = (row start) + (column - 1).

## Buildings with auras (the Fort)

A **Fort** is a defensive building (levels up to 3). While it stands, units in
its land piece get bonuses, and enemies are slowed:

* your units in that land piece get **+25 HP and +1 attack per fort level**
* at **level 2+**, enemy units in that piece move **10% slower**

The bonus is positional - it applies while a unit is in the fort's piece and
goes away when it leaves. All the numbers live in `buildings/fort.py`
(`aura\_hp\_per\_level`, `aura\_attack\_per\_level`, `slow\_enemy\_pct`,
`slow\_min\_level`), and you can give those fields to any building.

## The Bomber

A **Bomber** is a heavy plane built only by a **level-2 hangar**. It is unusual:

* it parks in a hangar slot and **never moves**
* it **bombs 3 squares** in a target land piece, with **no ammo cost**, then
reloads for a few seconds (select it, press Fire, click a square in the land)
* it can **only be shot down by another plane (a fighter), and that has just a
50% chance** each attempt. Ground units, artillery and missiles can't touch it.

Its settings are in `units/bomber.py` (`requires\_level`, `immobile`, `bomber`,
`bomb\_squares`, `blast\_damage`, `reload`).

## The enemy

The enemy plays patiently. It earns a small income of its own so it can afford
to build, and it takes **only one action every 5-10 seconds**, so it builds up
gradually instead of rushing. For the first minute it just develops - claiming a
little neutral land and putting up a factory, silo, hangar, fort and even a wall.

After that it also fights with **heavy weapons of its own**: it produces some
artillery and fires missiles and artillery at your forces (about one strike
every 12-20 seconds). It may launch **at most one nuke in the whole game**, and
like you it can never nuke your home base land.

## Winning and losing

You **win** when the enemy's base is destroyed, and you **lose** when yours is.
A base falls if its land is captured or if it's blown up by area weapons. When
the game is decided, a VICTORY or DEFEAT banner appears and the action freezes -
close the window (or press Esc in the terminal) to exit.

## The Wall

A **Wall** ($200, 500 HP) is a cheap defensive building that **seals its entire
land area to the enemy** - enemy units can't enter or pass through that land
while the wall stands. Your own units move through it freely.

Because the enemy can't walk in to attack it, a wall usually has to be brought
down with **area weapons** (artillery, a missile, or a nuke) aimed at it. Once
it's destroyed the land opens up again. Walled land is shaded grey on the map
(and shown as `=` in the terminal). Settings are in `buildings/wall.py`
(`blocks\_land`, plus the usual `price`/`health`).

## Combat

Units **auto-engage**: any unit that shares a 5x5 land piece with an enemy
automatically moves to attack the nearest one, even across the whole piece, and
keeps clearing them one by one until the piece is empty. This works for both
sides, so your units defend their ground on their own and the enemy fights for
territory instead of walking past. A unit you've sent somewhere with `move`
will pause to fight any enemies in its current piece, then continue to its
destination once the piece is clear.

## Special weapons (artillery and missiles)

Two area weapons can hit anywhere on the map and damage a whole **zone** at
once - and the blast hits **everything** in it, including your own troops, so
mind your aim.

* **Artillery** is a slow machine you make at the factory. It bombards a 3x3
zone. It does not charge into melee on its own (keep it protected behind your
troops - an undefended one gets overrun).
* **Missile Silo** is a building you build (and the only thing that can launch
missiles). It has two munitions:

  * a **normal missile**: a 5x5 zone for solid damage, no lasting effect (Fire).
  * a **nuke**: it wipes the **whole 5x5 land area** you aim at and seals it
for **4 minutes** - during that time nobody can enter it, it earns no
income, and its ownership is frozen. It's very strong and very expensive,
and you **cannot** aim it at the enemy's home base land (Nuke).

Each shot costs money (the "ammo"/nuke cost). To fire in the GUI: click your
artillery or silo, press **Fire** (or **Nuke** for the silo), then click the
target. In the terminal: select it, then `fire <square>` or `nuke <square>`.
The blast flashes on the map; a nuked area stays shaded until it clears.

All the weapon settings live in `units/artillery.py` and `buildings/silo.py`
(`blast\_radius`, `blast\_damage`, `ammo\_cost`, and the silo's `nuke\_damage`,
`nuke\_cost`, `nuke\_lockout`). You can give any unit or building weapon powers
just by adding those fields.

## What's implemented

Editable unit/building config files, the 25x25 map with land areas, building
the 3x3 footprint, producing units, real-time speed-based movement, auto-engage
melee combat, land capture, income, fog of war with drones, buildings deleted
when their land is captured, area weapons (artillery, missiles and the nuke with
its 4-minute land lockout) with friendly fire, forts with auras, walls that seal
a land area, a bomber plane, a win/lose screen, and a patient AI (single-player only) that earns its own
income, fights with its own heavy weapons (at most one nuke), and acts once
every 5-10 seconds.
