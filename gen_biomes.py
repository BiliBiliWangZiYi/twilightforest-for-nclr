"""Writes the 22 Twilight Forest biomes for the Horizon content registry.

The source is the mod's own biome JSON. Two of its references have nothing
behind them in this port and are replaced:

* `carvers` — the mod's own cave carvers were never ported, so `minecraft:cave`
  stands in. This key must exist: the engine reads `value["carvers"]` with no
  default, and a biome without it fails the whole worldgen bundle, which takes
  the game down while a world is created.
* `attributes` — kept, except the ambient particle type, which is not a
  registered particle here. The colours it also holds are what the sky needs.

Spawners are kept where the entity type exists (the port's own mobs are declared
by gen_mobs.py), so the biomes fill with the creatures that were meant to live
there.
"""
import json
import glob
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
SOURCE = '/tmp/tfdata/data/twilightforest/worldgen/biome'
OUT = os.path.join(ROOT, 'data/twilightforest/worldgen/biome')
MOBS = os.path.join(ROOT, 'data/twilightforest/horizon/entity_type')

KEEP = ['temperature', 'downfall', 'has_precipitation', 'effects', 'attributes',
        'creature_spawn_probability', 'features', 'spawners', 'spawn_costs']

# The mod's cave carvers are not shipped; the vanilla one carves the same rock.
CARVER = 'minecraft:cave'
# A particle type this port never registers.
DROP_ATTRIBUTE = 'minecraft:visual/ambient_particles'


def registered_mobs():
    return {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(MOBS, '*.json'))}


def main():
    mobs = registered_mobs()
    os.makedirs(OUT, exist_ok=True)

    written = 0
    dropped_spawns = 0
    kept_spawns = 0
    for path in sorted(glob.glob(os.path.join(SOURCE, '*.json'))):
        raw = json.load(open(path))
        out = {key: raw[key] for key in KEEP if key in raw}

        # The engine indexes this without a default; leaving it out fails the
        # whole worldgen bundle rather than just this biome.
        out['carvers'] = CARVER

        attributes = out.get('attributes')
        if isinstance(attributes, dict):
            attributes.pop(DROP_ATTRIBUTE, None)

        # Only vanilla features resolve; the mod's placed features are not shipped.
        feats = out.get('features')
        if isinstance(feats, list):
            out['features'] = [[f for f in slot if str(f).startswith('minecraft:')]
                               for slot in feats]

        # Spawns survive when their entity type was declared.
        spawners = out.get('spawners')
        if isinstance(spawners, dict):
            kept = {}
            for category, entries in spawners.items():
                survivors = []
                for entry in entries:
                    kind = entry.get('type', '')
                    namespace, _, name = kind.partition(':')
                    if namespace == 'twilightforest' and name not in mobs:
                        dropped_spawns += 1
                        continue
                    survivors.append(entry)
                    kept_spawns += 1
                if survivors:
                    kept[category] = survivors
            out['spawners'] = kept

        if isinstance(out.get('spawn_costs'), dict):
            out['spawn_costs'] = {}

        with open(os.path.join(OUT, os.path.basename(path)), 'w') as handle:
            json.dump(out, handle, separators=(',', ':'))
        written += 1

    print(f'biomes: {written}')
    print(f'spawn entries kept: {kept_spawns}, dropped (no such entity): {dropped_spawns}')


if __name__ == '__main__':
    main()
