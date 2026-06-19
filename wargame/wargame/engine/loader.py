"""Loads unit and building definitions from their folders.

Every .py file in /units that defines a UNIT dict becomes a usable unit,
and every .py file in /buildings that defines a BUILDING dict becomes a
buildable building. The file name (without .py) is the unit/building "key"
you type in commands, e.g. units/tank.py  ->  key "tank".
"""

import importlib.util
import os


def _load_dir(dirpath, varname):
    items = {}
    for fname in sorted(os.listdir(dirpath)):
        if not fname.endswith(".py") or fname.startswith("_"):
            continue
        key = fname[:-3]
        path = os.path.join(dirpath, fname)
        spec = importlib.util.spec_from_file_location(f"{varname}_{key}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        data = getattr(mod, varname, None)
        if not isinstance(data, dict):
            continue
        data = dict(data)
        data.setdefault("key", key)
        items[key] = data
    return items


def load_units(base_dir):
    return _load_dir(os.path.join(base_dir, "units"), "UNIT")


def load_buildings(base_dir):
    return _load_dir(os.path.join(base_dir, "buildings"), "BUILDING")
