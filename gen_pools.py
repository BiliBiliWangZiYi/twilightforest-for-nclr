"""Rebuilds the mod's structure pools as vanilla template pools.

The mod keeps its pool definitions in a private directory,
`data/twilightforest/twilight/template_definition/`, one file per template:

    lich_tower/tower_base.json  ->  { "twilightforest:lich_tower/tower_base": 100 }

That is exactly the inverse of a template pool: pool id -> template -> weight.
Inverting every file gives the pool -> element mapping the game assembles from,
so the pools do not have to be guessed from directory names.

Output goes to `data/twilightforest/worldgen/template_pool/`, in the vanilla
shape the engine already loads.
"""
import json
import os
import sys
import glob
import collections

import read_nbt

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFINITIONS = '/tmp/tfsrc/td'
STRUCTURES = '/tmp/tfdata/data/twilightforest/structure'
OUT_POOLS = os.path.join(ROOT, 'data/twilightforest/worldgen/template_pool')
OUT_STRUCTURES = os.path.join(ROOT, 'data/twilightforest/worldgen/structure')


def weight_of(entry):
    if isinstance(entry, (int, float)):
        return int(entry)
    if isinstance(entry, dict):
        return int(entry.get('weight', 1))
    return 1


def collect():
    """pool id -> [(template id, weight)] and report missing templates."""
    pools = collections.defaultdict(list)
    missing = []
    for path in glob.glob(os.path.join(DEFINITIONS, '**/*.json'), recursive=True):
        rel = os.path.relpath(path, DEFINITIONS)[:-5].replace(os.sep, '/')
        template = f'twilightforest:{rel}'
        try:
            data = json.load(open(path))
        except Exception as error:
            print(f'  bad json {rel}: {error}')
            continue
        nbt = os.path.join(STRUCTURES, rel + '.nbt')
        if not os.path.exists(nbt):
            missing.append(rel)
            continue
        for pool, entry in data.items():
            pools[pool].append((template, weight_of(entry)))
    # Pools the mod fills from code rather than a definition file. The template
    # is named after the pool, so pointing at it is the closest data equivalent.
    for pool, rel in (('twilightforest:lich_tower/tower_base', 'lich_tower/tower_base'),):
        if os.path.exists(os.path.join(STRUCTURES, rel + '.nbt')):
            pools[pool].append((f'twilightforest:{rel}', 1))

    # Whatever a template's jigsaw still names and no definition covers: point
    # at a template of the same name when one exists, otherwise leave the pool
    # empty so the branch simply stops.
    known = set(pools)
    for path in glob.glob(os.path.join(STRUCTURES, '**/*.nbt'), recursive=True):
        try:
            _, connectors = read_nbt.read(path)
        except Exception:
            continue
        for connector in connectors:
            pool = connector['pool']
            if not pool or pool in known or pool == 'minecraft:empty':
                continue
            known.add(pool)
            rel = pool.split(':', 1)[1]
            if os.path.exists(os.path.join(STRUCTURES, rel + '.nbt')):
                pools[pool].append((f'twilightforest:{rel}', 1))
            else:
                pools[pool] = []
    return pools, missing


def write_pools(pools):
    written = 0
    for pool, elements in sorted(pools.items()):
        namespace, path = pool.split(':', 1)
        if namespace != 'twilightforest':
            continue
        # Deterministic order keeps a rebuild byte-identical.
        elements = sorted(elements)
        body = {
            'name': pool,
            'fallback': 'minecraft:empty',
            'elements': [
                {
                    'weight': weight,
                    'element': {
                        'element_type': 'minecraft:single_pool_element',
                        'location': template,
                        'processors': 'minecraft:empty',
                        'projection': 'rigid',
                    },
                }
                for template, weight in elements
            ],
        }
        target = os.path.join(OUT_POOLS, path + '.json')
        os.makedirs(os.path.dirname(target), exist_ok=True)
        json.dump(body, open(target, 'w'), separators=(',', ':'))
        written += 1
    return written


# Structures the mod assembles straight from a pool: the start template and the
# connector it begins from, read out of each `getFirstPiece`.
START_POOLS = {
    'camp': {
        'pool': 'twilightforest:camp/structure_start',
        # Only one of the three campfire templates carries this connector, so
        # naming it dropped two thirds of the camps; the piece origin works for
        # all three.
        'jigsaw': None,
        'biomes': ['twilightforest:clearing', 'twilightforest:forest',
                   'twilightforest:dense_forest', 'twilightforest:oak_savannah',
                   'twilightforest:firefly_forest'],
        'size': 8,
        'spacing': 24,
        'separation': 8,
        'salt': 12131989,
    },
    'lich_tower': {
        # The tower names its start template directly, so it gets a pool of one.
        'template': 'twilightforest:lich_tower/tower_foyer',
        'jigsaw': 'twilightforest:lich_tower/vestibule',
        'biomes': ['twilightforest:clearing', 'twilightforest:forest',
                   'twilightforest:dense_forest', 'twilightforest:oak_savannah'],
        'size': 10,
        'spacing': 40,
        'separation': 12,
        'salt': 12131991,
    },
}


def write_start_structure(name, spec):
    pool = spec.get('pool')
    if pool is None:
        pool = f'twilightforest:{name}/start'
        body = {
            'name': pool,
            'fallback': 'minecraft:empty',
            'elements': [{
                'weight': 1,
                'element': {
                    'element_type': 'minecraft:single_pool_element',
                    'location': spec['template'],
                    'processors': 'minecraft:empty',
                    'projection': 'rigid',
                },
            }],
        }
        target = os.path.join(OUT_POOLS, f'{name}/start.json')
        os.makedirs(os.path.dirname(target), exist_ok=True)
        json.dump(body, open(target, 'w'), separators=(',', ':'))

    structure = {
        'type': 'minecraft:jigsaw',
        'biomes': spec['biomes'],
        'step': 'surface_structures',
        'spawn_overrides': {},
        'start_pool': pool,
        'size': spec['size'],
        'start_height': {'absolute': 0},
        'project_start_to_heightmap': 'WORLD_SURFACE_WG',
        'max_distance_from_center': 116,
        'use_expansion_hack': False,
        'terrain_adaptation': 'beard_thin',
    }
    if spec.get('jigsaw'):
        structure['start_jigsaw_name'] = spec['jigsaw']
    json.dump(structure, open(os.path.join(OUT_STRUCTURES, name + '.json'), 'w'),
              separators=(',', ':'))

    placement = {
        'structures': [{'structure': f'twilightforest:{name}', 'weight': 1}],
        'placement': {
            'type': 'minecraft:random_spread',
            'spacing': spec['spacing'],
            'separation': spec['separation'],
            'salt': spec['salt'],
        },
    }
    target = os.path.join(ROOT, 'data/twilightforest/worldgen/structure_set', name + '.json')
    os.makedirs(os.path.dirname(target), exist_ok=True)
    json.dump(placement, open(target, 'w'), separators=(',', ':'))


def main():
    pools, missing = collect()
    print(f'pools: {len(pools)}, templates without nbt: {len(missing)}')
    if missing:
        print('  ' + ', '.join(sorted(missing)[:10]))
    written = write_pools(pools)
    print(f'wrote {written} pools')
    for name, spec in START_POOLS.items():
        write_start_structure(name, spec)
        print(f'structure {name}: pool-driven')


if __name__ == '__main__':
    main()
