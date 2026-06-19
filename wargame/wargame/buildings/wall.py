# Wall  -  a cheap defensive building. While it stands, its ENTIRE land area is
# sealed off to the enemy: enemy units cannot enter (or pass through) that land
# area at all. Your own units move freely inside it.
#
# Because enemies can't walk in to attack it, a wall can usually only be brought
# down with area weapons - artillery, a missile, or a nuke - aimed at it. Once
# the wall is destroyed, the land area opens up again.

BUILDING = {
    "name": "Wall",
    "symbol": "W",
    "price": 200,
    "health": 500,
    "max_level": 1,          # walls don't upgrade
    "produces": [],

    "blocks_land": True,     # this is what seals the land area
}
