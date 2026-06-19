# Military Base  -  produces land troops (soldiers).
# A building occupies a 3x3 area: the centre is the building, the 8 cells
# around it are where new units spawn.

BUILDING = {
    "name": "Military Base",
    "symbol": "B",            # uppercase letter shown at the centre of the 3x3
    "price": 200,             # cost to build
    "health": 600,
    "max_level": 4,           # buildings can be levelled 1 -> 4
    "produces": ["soldier"],  # unit file names it is allowed to make
}
