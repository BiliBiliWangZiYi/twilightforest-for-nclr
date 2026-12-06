"""Generates every Twilight Forest block and item declaration for the Horizon
content registry: one JSON per block under data/twilightforest/horizon/block and
one per pure item under data/twilightforest/horizon/item.

A declaration names a vanilla template and the block copies its behaviour. The
mod's own logic is not ported, so the mapping is by name: a plank is an oak
plank, a stair is an oak stair, and anything unrecognized is stone.
"""
import json
import glob
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
BLOCK_STATES = os.path.join(ROOT, 'assets/twilightforest/blockstates/*.json')
ITEM_MODELS = os.path.join(ROOT, 'assets/twilightforest/items/*.json')

# Longest suffix wins: a wall sign must be read before a sign.
RULES = [
    ('_wall_hanging_sign', 'minecraft:oak_wall_hanging_sign'),
    ('_hanging_sign', 'minecraft:oak_hanging_sign'),
    ('_wall_sign', 'minecraft:oak_wall_sign'),
    ('_sign', 'minecraft:oak_sign'),
    ('_fence_gate', 'minecraft:oak_fence_gate'),
    ('_pressure_plate', 'minecraft:oak_pressure_plate'),
    ('_trapdoor', 'minecraft:oak_trapdoor'),
    ('_stairs', 'minecraft:oak_stairs'),
    ('_leaves', 'minecraft:oak_leaves'),
    ('_sapling', 'minecraft:oak_sapling'),
    ('_button', 'minecraft:oak_button'),
    ('_fence', 'minecraft:oak_fence'),
    ('_slab', 'minecraft:oak_slab'),
    ('_door', 'minecraft:oak_door'),
    ('_planks', 'minecraft:oak_planks'),
    ('_log', 'minecraft:oak_log'),
    ('_wood', 'minecraft:oak_wood'),
    ('_ore', 'minecraft:iron_ore'),
    ('_pillar', 'minecraft:quartz_pillar'),
    ('_bricks', 'minecraft:stone_bricks'),
    ('_brick', 'minecraft:stone_bricks'),
]
RULES.sort(key=lambda rule: -len(rule[0]))


def block_template(name):
    for suffix, template in RULES:
        if name.endswith(suffix):
            return template
    return 'minecraft:stone'


def item_template(name):
    if 'helmet' in name:
        return 'minecraft:iron_helmet'
    if 'chestplate' in name:
        return 'minecraft:iron_chestplate'
    if 'leggings' in name:
        return 'minecraft:iron_leggings'
    if 'boots' in name:
        return 'minecraft:iron_boots'
    if 'sword' in name or 'scepter' in name or 'block_and_chain' in name:
        return 'minecraft:iron_sword'
    if 'pickaxe' in name:
        return 'minecraft:iron_pickaxe'
    if 'shovel' in name:
        return 'minecraft:iron_shovel'
    if 'bow' in name:
        return 'minecraft:bow'
    # A spawn egg with no entity behind it is still an item; a nugget stands in.
    if name.endswith('_spawn_egg'):
        return 'minecraft:iron_nugget'
    if name.endswith('_boat'):
        return 'minecraft:oak_boat'
    if any(word in name for word in ('jerky', 'berry', 'medley', 'venison', 'meat')):
        return 'minecraft:bread'
    return 'minecraft:stick'


def main():
    block_dir = os.path.join(ROOT, 'data/twilightforest/horizon/block')
    item_dir = os.path.join(ROOT, 'data/twilightforest/horizon/item')
    for path in (block_dir, item_dir):
        os.makedirs(path, exist_ok=True)
        for stale in glob.glob(os.path.join(path, '*.json')):
            os.remove(stale)

    blocks = sorted(os.path.basename(p)[:-5]
                    for p in glob.glob(BLOCK_STATES))
    models = {os.path.basename(p)[:-5] for p in glob.glob(ITEM_MODELS)}

    with_item = 0
    for name in blocks:
        decl = {'template': block_template(name)}
        # An item form needs a model of its own; without one the inventory slot
        # would draw the missing-texture checker.
        if name in models:
            decl['item'] = True
            with_item += 1
        with open(os.path.join(block_dir, name + '.json'), 'w') as handle:
            json.dump(decl, handle, separators=(',', ':'))

    pure = sorted(name for name in models if name not in set(blocks))
    for name in pure:
        with open(os.path.join(item_dir, name + '.json'), 'w') as handle:
            json.dump({'template': item_template(name)}, handle, separators=(',', ':'))

    print(f'blocks: {len(blocks)} (item form: {with_item})')
    print(f'pure items: {len(pure)}')
    print(f'total: {len(blocks) + len(pure)}')


if __name__ == '__main__':
    main()
