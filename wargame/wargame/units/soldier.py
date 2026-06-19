# Soldier  -  a basic land troop.
# Edit any number below to rebalance the unit. No other file needs to change.

UNIT = {
    "name": "Soldier",
    "symbol": "s",          # one character shown on the map (use lowercase)
    "category": "troop",
    "health": 100,          # how much damage it can take before dying
    "speed": 1.0,           # squares PER SECOND (lower = slower)
    "price": 50,            # cost in dollars to produce
    "attack": 25,           # damage dealt per combat exchange
    "produced_by": "base",  # which building can make it (file name in /buildings)
}
