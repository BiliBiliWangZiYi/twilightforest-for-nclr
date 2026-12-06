"""Copies the worldgen pieces this port can actually resolve, and adds one
custom noise settings file.

The upstream mod's features mostly use Java feature/carver/placement types
Horizon does not read (`twilightforest:berry_bush`, `twilightforest:no_structure`,
`twilightforest:biome_driven_terrain`, ...). Shipping those files would fail the
whole worldgen bundle, so gen_biomes.py keeps filtering them out.

The subset below is built only from vanilla feature types and placement
modifiers. Its configured features do reference the mod's own blocks (which the
content registry does provide), and lib.rs adds them to the 22 biomes with
`declare_biome_modifier`.

The noise settings copy the built-in Overworld router and add a little noise to
`final_density`, which gives the forest slightly rougher terrain without any
custom density function type.
"""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
SOURCE = '/tmp/tfdata/data/twilightforest/worldgen'
OUT = os.path.join(ROOT, 'data/twilightforest/worldgen')

# Placed features whose configured feature and every placement modifier are
# vanilla types Horizon implements.
FEATURES = [
    'fiddlehead',
    'small_andesite',
    'small_diorite',
    'small_granite',
    'legacy_coal_ore',
    'legacy_iron_ore',
    'legacy_gold_ore',
    'legacy_redstone_ore',
    'legacy_diamond_ore',
    'legacy_lapis_ore',
    'legacy_copper_ore',
    'sparse_mushglooms',
]


def copy_subset(kind, names):
    target = os.path.join(OUT, kind)
    os.makedirs(target, exist_ok=True)
    for name in names:
        src = os.path.join(SOURCE, kind, name + '.json')
        with open(src) as handle:
            raw = json.load(handle)
        with open(os.path.join(target, name + '.json'), 'w') as handle:
            json.dump(raw, handle, separators=(',', ':'))


def main():
    copy_subset('placed_feature', FEATURES)
    configured = set()
    for name in FEATURES:
        with open(os.path.join(SOURCE, 'placed_feature', name + '.json')) as handle:
            feature = json.load(handle)['feature']
        configured.add(feature.split(':')[-1])
    copy_subset('configured_feature', sorted(configured))

    densities = os.path.join(OUT, 'density_function')
    os.makedirs(densities, exist_ok=True)
    with open(os.path.join(densities, 'forest_density.json'), 'w') as handle:
        json.dump({
            'type': 'minecraft:add',
            'left': 'minecraft:overworld/final_density',
            'right': {
                'type': 'minecraft:mul',
                'left': {
                    'type': 'minecraft:noise',
                    'noise': 'minecraft:surface',
                    'xz_scale': 0.02,
                    'y_scale': 0.0,
                },
                'right': 0.12,
            },
        }, handle, separators=(',', ':'))

    settings = os.path.join(OUT, 'noise_settings')
    os.makedirs(settings, exist_ok=True)
    with open(os.path.join(settings, 'twilight_forest.json'), 'w') as handle:
        json.dump({
            'noise': {'min_y': -64, 'height': 384},
            'default_block': 'minecraft:stone',
            'default_fluid': 'minecraft:water',
            'noise_router': {
                'chunk_surface_level': 'minecraft:overworld/chunk_surface_level',
                'continents': 'minecraft:overworld/continents',
                'depth': 'minecraft:overworld/depth',
                'erosion': 'minecraft:overworld/erosion',
                'final_density': 'twilightforest:forest_density',
                'ridges': 'minecraft:overworld/ridges',
                'temperature': 'minecraft:overworld/temperature',
                'vegetation': 'minecraft:overworld/vegetation',
            },
            'material_rule': 'minecraft:overworld',
            'spawn_target': [],
            'sea_level': 63,
            'disable_mob_generation': False,
            'legacy_random_source': False,
        }, handle, separators=(',', ':'))

    print(f'features: {len(FEATURES)}, configured: {len(configured)}')
    print('noise_settings: twilightforest:twilight_forest')


if __name__ == '__main__':
    main()
