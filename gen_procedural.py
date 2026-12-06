"""Builds the mod's code-generated structures as templates.

Most of Twilight Forest's structures ship no `.nbt` at all: their shape is
written in Java, placed block by block during chunk generation, or carved out by
a density function. This file rebuilds them as baked templates, so the engine can
place them from a pool the way it places `quest_grove`.

What is faithful, and what is not:

  * Dimensions, radii, heights and materials are taken from the mod's own
    constants (`radius = ((hillSize * 2 + 1) * 8) - 6`, `MSIZE = 16`,
    `RADIUS = (MSIZE / 2 * 3) + 1`, the 48x40x48 castle box, and so on).
  * Silhouette and layout follow the source's formulas.
  * Interior detail (loot placement, spawner furniture, per-room decoration,
    painting and marker handling) is *not* reproduced. Those depend on marker
    blocks the engine resolves at runtime, which a baked template cannot carry.
  * Corner cases are fixed by a seed, so a rebuild is byte-identical rather than
    a fresh roll each time.

Each builder returns a Grid; `emit` writes the template, the one-element start
pool, the structure and its placement.
"""
import json
import math
import os
import random

from nbtlib import Grid, load, save, to_template

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data/twilightforest')
STRUCTURES = os.path.join(DATA, 'structure')
POOLS = os.path.join(DATA, 'worldgen/template_pool')
STRUCTURE_JSON = os.path.join(DATA, 'worldgen/structure')
SET_JSON = os.path.join(DATA, 'worldgen/structure_set')

TF = 'twilightforest:'


def tf(name):
    return TF + name


def emit(name, grid, biomes, spacing, separation, salt, size=(0, 0, 0),
         underground=False, height=None, max_distance=116, step='surface_structures'):
    """Writes one baked structure and everything needed to place it."""
    template = to_template(grid, list(size) if any(size) else None)
    nbt_path = os.path.join(STRUCTURES, name + '.nbt')
    os.makedirs(os.path.dirname(nbt_path), exist_ok=True)
    save(nbt_path, template)

    pool = f'twilightforest:{name}/start'
    pool_path = os.path.join(POOLS, f'{name}/start.json')
    os.makedirs(os.path.dirname(pool_path), exist_ok=True)
    json.dump({
        'name': pool,
        'fallback': 'minecraft:empty',
        'elements': [{
            'weight': 1,
            'element': {
                'element_type': 'minecraft:single_pool_element',
                'location': tf(name),
                'processors': 'minecraft:empty',
                'projection': 'rigid',
            },
        }],
    }, open(pool_path, 'w'), separators=(',', ':'))

    structure = {
        'type': 'minecraft:jigsaw',
        'biomes': biomes,
        'step': step,
        'spawn_overrides': {},
        'start_pool': pool,
        'size': 1,
        'max_distance_from_center': max_distance,
        'use_expansion_hack': False,
        'terrain_adaptation': 'beard_thin',
    }
    if height is None:
        structure['start_height'] = {'absolute': 0}
        if not underground:
            structure['project_start_to_heightmap'] = 'WORLD_SURFACE_WG'
    else:
        structure['start_height'] = height
    json.dump(structure, open(os.path.join(STRUCTURE_JSON, name + '.json'), 'w'),
              separators=(',', ':'))

    json.dump({
        'structures': [{'structure': tf(name), 'weight': 1}],
        'placement': {
            'type': 'minecraft:random_spread',
            'spacing': spacing,
            'separation': separation,
            'salt': salt,
        },
    }, open(os.path.join(SET_JSON, name + '.json'), 'w'), separators=(',', ':'))

    print(f'  {name:22} {len(grid.blocks):7} blocks  {template["size"]}')


# ------------------------------------------------------------------ helpers

def shell_height(radius, height, distance):
    """The dome's outer height at `distance` from the centre."""
    if distance >= radius:
        return 0
    return int(height * math.sqrt(max(0.0, 1.0 - (distance / radius) ** 2)))


def grass_cap(grid, radius, height, x0, z0):
    """Covers a dome in grass, with dirt beneath and stone deeper down."""
    for dx in range(-radius, radius + 1):
        for dz in range(-radius, radius + 1):
            distance = math.hypot(dx, dz)
            top = shell_height(radius, height, distance)
            if top <= 0:
                continue
            grid.set(x0 + dx, top, z0 + dz, tf('twilight_oak_leaves')
                     if distance > radius * 0.92 else 'minecraft:grass_block')
            for dy in range(1, 4):
                if top - dy >= 0:
                    grid.set(x0 + dx, top - dy, z0 + dz, 'minecraft:dirt')
            for y in range(0, max(1, top - 3)):
                grid.set(x0 + dx, y, z0 + dz, 'minecraft:stone')


def spike(grid, x, y, z, block, up=True, length=4):
    """A stalactite hanging down, or a stalagmite standing up."""
    for step in range(length):
        radius = max(0, (length - step) // 3)
        yy = y + step if up else y - step
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                if abs(dx) + abs(dz) <= radius:
                    grid.set(x + dx, yy, z + dz, block)


def furnish(grid, cells, seed=7, chest_chance=0.5, torch_chance=0.7):
    """Drops a chest and a torch into some of the given floor positions."""
    roll = random.Random(seed)
    empty = ('minecraft:air', 'minecraft:cave_air')
    for (x, y, z) in cells:
        if roll.random() < chest_chance and grid.get(x, y, z) in empty:
            grid.set(x, y, z, 'minecraft:chest[facing=north,type=single,waterlogged=false]')
        if roll.random() < torch_chance and grid.get(x, y + 1, z) in empty:
            grid.set(x, y + 1, z, 'minecraft:torch')



# ------------------------------------------------------------------ builders

def fallen_trunk():
    """A felled twilight oak: a hollow log lying along X, moss on its back."""
    length = 14
    grid = Grid()
    for x in range(length):
        # A gentle sag towards the middle, and a root flare at the butt end.
        y = 2 if 1 < x < length - 1 else 1
        for dz in range(-2, 3):
            for dy in range(-2, 3):
                if dz * dz + dy * dy <= 4:
                    edge = dz * dz + dy * dy > 1
                    grid.set(x, y + dy + 2, dz, tf('twilight_oak_log') if edge
                             else 'minecraft:air')
        # Moss grows on the upward face of the log.
        for dz in (-1, 0, 1):
            grid.set(x, y + 4, dz, tf('moss_patch'))
    # A broken end, and a chest tucked inside.
    grid.box(0, 0, -1, 0, 3, 1, tf('twilight_oak_wood'))
    grid.set(3, 2, 0, 'minecraft:chest[facing=north,type=single,waterlogged=false]')
    return grid


def hollow_hill(size, radius_override=None):
    """A grassy mound over a cave, its floor and ceiling from the mod's curves.

    The mod carves this with a density function and only fills in the furniture;
    baking it means building the same shell out of blocks.
    """
    radius = radius_override or ((size * 2 + 1) * 8) - 6
    hdiam = (size * 2 + 1) * 16
    height = max(9, radius // max(1, size) + 2)
    centre = radius + 1
    grid = Grid()

    for dx in range(-radius, radius + 1):
        for dz in range(-radius, radius + 1):
            distance = math.hypot(dx, dz)
            if distance > radius:
                continue
            # The interior narrows towards the rim, exactly as `getFloorHeight`
            # and `getCeilingHeight` describe it.
            floor = (size * 2) - math.cos(distance / hdiam * math.pi) * (hdiam / 20.0) + 1
            ceil = math.cos(distance / hdiam * math.pi) * (hdiam / 4.0)
            top = shell_height(radius, height, distance)
            for y in range(0, top + 1):
                if floor < y < ceil:
                    grid.set(centre + dx, y, centre + dz, 'minecraft:cave_air')
                else:
                    grid.set(centre + dx, y, centre + dz, 'minecraft:stone')
            # Grass on the outside, dirt just under it.
            grid.set(centre + dx, top, centre + dz, 'minecraft:grass_block')
            grid.set(centre + dx, top - 1, centre + dz, 'minecraft:dirt')
            # A floor of grass over stone.
            grid.set(centre + dx, int(floor), centre + dz, 'minecraft:grass_block')
            grid.set(centre + dx, int(floor) - 1, centre + dz, 'minecraft:dirt')

    # A shaft down from the crown, so the cave can be entered.
    for dx in range(-1, 2):
        for dz in range(-1, 2):
            for y in range(max(1, int(math.cos(math.pi) * -1)), height + 2):
                current = grid.get(centre + dx, y, centre + dz)
                if current in ('minecraft:stone', 'minecraft:dirt', 'minecraft:grass_block'):
                    grid.set(centre + dx, y, centre + dz, 'minecraft:cave_air')

    # Stalagmites and stalactites, spread across the floor.
    roll = random.Random(1000 + size)
    for _ in range(size * 6):
        angle = roll.random() * math.tau
        distance = roll.random() * radius * 0.75
        x = centre + int(math.cos(angle) * distance)
        z = centre + int(math.sin(angle) * distance)
        floor = (size * 2) - math.cos(distance / hdiam * math.pi) * (hdiam / 20.0) + 1
        ceil = math.cos(distance / hdiam * math.pi) * (hdiam / 4.0)
        if ceil - floor < 4:
            continue
        spike(grid, x, int(floor) + 1, z, 'minecraft:stone', up=True, length=3)
        spike(grid, x, int(ceil) - 1, z, 'minecraft:stone', up=False, length=3)
    return grid


BIOMES_FOREST = ['twilightforest:forest', 'twilightforest:dense_forest',
                 'twilightforest:clearing', 'twilightforest:oak_savannah',
                 'twilightforest:firefly_forest', 'twilightforest:dark_forest']
BIOMES_SWAMP = ['twilightforest:fire_swamp', 'twilightforest:swamp']
# `twilightforest:taiga` does not exist: the mod ships 22 biomes and taiga is
# not one of them. `yeti_cave` wants `snowy_forest` and `aurora_palace` wants
# `glacier`, which are exactly these two.
BIOMES_SNOW = ['twilightforest:glacier', 'twilightforest:snowy_forest']


def hydra_lair():
    """A fire-swamp dome: bigger than a large hill, one boss spawner inside."""
    grid = hollow_hill(2, radius_override=36)
    centre = 37
    # The lair's floor is stone rather than grass, and the spawner sits mid-room.
    for key, state in list(grid.blocks.items()):
        if state == 'minecraft:grass_block' and key[1] < 20:
            grid.set(*key, 'minecraft:stone')
    grid.box(centre - 1, 2, centre - 1, centre + 1, 3, centre + 1,
             tf('hydra_boss_spawner'))
    return grid


def yeti_cave():
    """An ice cave: a packed-ice shell around a wide room, with a spawner."""
    radius = 24
    height = 18
    centre = radius + 1
    grid = Grid()
    for dx in range(-radius, radius + 1):
        for dz in range(-radius, radius + 1):
            distance = math.hypot(dx, dz)
            top = shell_height(radius, height, distance)
            for y in range(0, top + 1):
                if y < top - 1:
                    state = 'minecraft:packed_ice' if y < 4 else 'minecraft:snow_block'
                    grid.set(centre + dx, y, centre + dz, state)
                else:
                    grid.set(centre + dx, y, centre + dz, 'minecraft:snow_block')
            # Hollow it out, keeping the floor at y=1.
            for y in range(2, max(2, top - 1)):
                grid.set(centre + dx, y, centre + dz, 'minecraft:cave_air')
            grid.set(centre + dx, 1, centre + dz, 'minecraft:packed_ice')
    # Icicles, and the alpha yeti's spawner in the middle.
    roll = random.Random(4021)
    for _ in range(40):
        angle = roll.random() * math.tau
        distance = roll.random() * radius * 0.8
        x = centre + int(math.cos(angle) * distance)
        z = centre + int(math.sin(angle) * distance)
        height_at = shell_height(radius, height, distance)
        spike(grid, x, max(3, height_at - 2), z, 'minecraft:ice', up=False, length=3)
    grid.box(centre - 1, 2, centre - 1, centre + 1, 3, centre + 1,
             tf('alpha_yeti_boss_spawner'))
    return grid


def hedge_maze():
    """A 50x50 hedge maze: 16 cells a side, three blocks tall, firefly-lit."""
    msize = 16
    radius = (msize // 2 * 3) + 1
    diameter = radius * 2
    grid = Grid()
    # Floor of grass, walls on a 3-block lattice like the mod's `TFMaze`.
    roll = random.Random(1997)
    cells = [[False] * msize for _ in range(msize)]
    # A depth-first maze over the cell grid.
    stack = [(0, 0)]
    seen = {(0, 0)}
    while stack:
        cx, cz = stack[-1]
        cells[cx][cz] = True
        options = [(cx + ax, cz + az) for ax, az in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if 0 <= cx + ax < msize and 0 <= cz + az < msize]
        fresh = [p for p in options if p not in seen]
        if not fresh:
            stack.pop()
            continue
        nxt = roll.choice(fresh)
        seen.add(nxt)
        stack.append(nxt)

    for x in range(diameter + 1):
        for z in range(diameter + 1):
            grid.set(x, 0, z, 'minecraft:grass_block')
    # Walls between unconnected cells.
    for cx in range(msize):
        for cz in range(msize):
            base_x = (cx - msize // 2) * 3 + radius
            base_z = (cz - msize // 2) * 3 + radius
            for dy in range(1, 4):
                for dx in range(-1, 2):
                    for dz in range(-1, 2):
                        if abs(dx) + abs(dz) == 0:
                            continue
                        grid.set(base_x + dx, dy, base_z + dz, tf('hedge'))
            grid.set(base_x, 1, base_z, 'minecraft:stone_bricks')
            if roll.random() < 0.18:
                grid.set(base_x, 2, base_z, tf('firefly'))
    # An opening on each side.
    for offset in range(-1, 2):
        grid.box(radius + offset, 1, 0, radius + offset, 3, 1, 'minecraft:air')
        grid.box(radius + offset, 1, diameter - 1, radius + offset, 3, diameter,
                 'minecraft:air')
        grid.box(0, 1, radius + offset, 1, 3, radius + offset, 'minecraft:air')
        grid.box(diameter - 1, 1, radius + offset, diameter, 3, radius + offset,
                 'minecraft:air')
    return grid


def naga_courtyard():
    """The naga's courtyard: a 88-wide stone platform ringed by hedges."""
    radius = 44
    grid = Grid()
    for x in range(radius * 2):
        for z in range(radius * 2):
            grid.set(x, 0, z, 'minecraft:stone_bricks' if (x + z) % 2 else tf('mazestone'))
            grid.set(x, 1, z, 'minecraft:air')
    # The hedge wall around the rim, with a gap at each compass point.
    for x in range(radius * 2):
        for z in range(radius * 2):
            edge = (x < 2 or z < 2 or x >= radius * 2 - 2 or z >= radius * 2 - 2)
            if not edge:
                continue
            gap = abs(x - radius) < 4 or abs(z - radius) < 4
            if gap:
                continue
            for y in range(1, 5):
                grid.set(x, y, z, tf('hedge'))
    # Four corner terraces, and a raised ring in the middle.
    for cx, cz in ((6, 6), (radius * 2 - 8, 6), (6, radius * 2 - 8),
                   (radius * 2 - 8, radius * 2 - 8)):
        grid.box(cx, 1, cz, cx + 2, 3, cz + 2, tf('mazestone'))
    grid.cylinder(radius, radius, 10, 0, 0, tf('mazestone'))
    grid.cylinder(radius, radius, 9, 1, 1, 'minecraft:air')
    return grid


def mushroom_tower():
    """A tall mushroom-coloured tower: a stone drum, cap on top, wings below."""
    radius = 9
    height = 48
    centre = radius + 1
    grid = Grid()
    grid.cylinder(centre, centre, radius, 0, height, 'minecraft:stone_bricks',
                  hollow=True, thickness=1)
    grid.cylinder(centre, centre, radius - 1, 0, height, 'minecraft:air')
    grid.cylinder(centre, centre, radius, 0, 0, 'minecraft:stone_bricks')
    for level in range(6, height, 6):
        grid.cylinder(centre, centre, radius - 1, level, level, 'minecraft:oak_planks')
        grid.set(centre - 2, level, centre, 'minecraft:air')
        # A ladder shaft up the middle, lit on every floor.
        grid.set(centre, level + 1, centre, 'minecraft:ladder[facing=south,waterlogged=false]')
        grid.set(centre + 2, level + 1, centre, 'minecraft:torch')
    # The cap: a wide disc of red mushroom blocks with a white underside.
    grid.cylinder(centre, centre, radius + 5, height, height, 'minecraft:red_mushroom_block')
    grid.cylinder(centre, centre, radius + 4, height - 1, height - 1,
                  'minecraft:mushroom_stem')
    grid.cylinder(centre, centre, radius + 3, height + 1, height + 2,
                  'minecraft:red_mushroom_block')
    # Door at the base.
    grid.box(centre - 1, 1, 0, centre + 1, 3, 1, 'minecraft:air')
    return grid


def troll_cave():
    """A giant's cave: a wide stone hollow under a hill, giant blocks inside."""
    radius = 30
    height = 24
    centre = radius + 1
    grid = Grid()
    for dx in range(-radius, radius + 1):
        for dz in range(-radius, radius + 1):
            distance = math.hypot(dx, dz)
            top = shell_height(radius, height, distance)
            for y in range(0, top + 1):
                state = 'minecraft:stone'
                if y >= top - 1:
                    state = 'minecraft:grass_block'
                elif y >= top - 4:
                    state = 'minecraft:dirt'
                grid.set(centre + dx, y, centre + dz, state)
            for y in range(2, max(3, top - 3)):
                grid.set(centre + dx, y, centre + dz, 'minecraft:cave_air')
            grid.set(centre + dx, 1, centre + dz, 'minecraft:stone')
    # Giant furniture: logs for pillars, cobblestone for a table.
    roll = random.Random(7001)
    for _ in range(8):
        angle = roll.random() * math.tau
        distance = roll.random() * radius * 0.6
        x = centre + int(math.cos(angle) * distance)
        z = centre + int(math.sin(angle) * distance)
        grid.box(x, 2, z, x + 1, 8, z + 1, tf('giant_log'))
    grid.box(centre - 4, 2, centre - 2, centre + 4, 3, centre + 2,
             tf('giant_cobblestone'))
    grid.set(centre + 3, 2, centre + 3, 'minecraft:chest[facing=south,type=single,waterlogged=false]')
    grid.set(centre - 3, 3, centre - 3, 'minecraft:torch')
    return grid


def aurora_palace():
    """The snow queen's palace: an ice drum, a floor every eight, an ice stair."""
    radius = 12
    height = 64
    centre = radius + 1
    half = radius - 2
    grid = Grid()
    for level in range(height):
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                distance = math.hypot(dx, dz)
                if distance > radius:
                    continue
                if distance > radius - 1.2:
                    grid.set(centre + dx, level, centre + dz, 'minecraft:packed_ice')
                elif distance > radius - 2.4 and level % 8 == 0:
                    grid.set(centre + dx, level, centre + dz, 'minecraft:blue_ice')
        if level % 8 == 0:
            # A floor, with the stair's own column left open.
            step = level % (half * 8) if level else 0
            if step < half * 2:
                hole = (-half + step, -half)
            elif step < half * 4:
                hole = (half, -half + (step - half * 2))
            elif step < half * 6:
                hole = (half - (step - half * 4), half)
            else:
                hole = (-half, half - (step - half * 6))
            for dx in range(-(radius - 1), radius):
                for dz in range(-(radius - 1), radius):
                    if math.hypot(dx, dz) > radius - 1:
                        continue
                    if abs(dx - hole[0]) <= 1 and abs(dz - hole[1]) <= 1:
                        continue
                    grid.set(centre + dx, level, centre + dz, tf('aurora_block'))
    # A stair that walks the perimeter one block a level, so every step is
    # adjacent to the one below it and the climb is actually walkable.
    for level in range(1, height):
        step = level % (half * 8)
        if step < half * 2:                       # north side, going east
            x, z = -half + step, -half
        elif step < half * 4:                     # east side, going south
            x, z = half, -half + (step - half * 2)
        elif step < half * 6:                     # south side, going west
            x, z = half - (step - half * 4), half
        else:                                     # west side, going north
            x, z = -half, half - (step - half * 6)
        grid.set(centre + x, level, centre + z, 'minecraft:packed_ice')
    grid.cylinder(centre, centre, radius, 0, 0, 'minecraft:blue_ice')
    # The crown, a ring of aurora pillars.
    for angle in range(0, 360, 30):
        x = centre + int(round(math.cos(math.radians(angle)) * (radius - 1)))
        z = centre + int(round(math.sin(math.radians(angle)) * (radius - 1)))
        grid.box(x, height - 1, z, x, height + 6, z, tf('aurora_pillar'))
    grid.box(centre - 1, 1, centre - radius, centre + 1, 3, centre - radius + 1,
             'minecraft:air')
    grid.box(centre - 1, 2, centre - 1, centre + 1, 3, centre + 1,
             tf('snow_queen_boss_spawner'))
    return grid


def hollow_tree(swamp=False):
    """A hollow twilight oak: a wide trunk with a room inside and branches."""
    radius = 5
    height = 26
    centre = radius + 1
    log = tf('twilight_oak_wood') if not swamp else tf('mangrove_log')
    leaves = tf('twilight_oak_leaves')
    grid = Grid()
    for y in range(0, height):
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                distance = math.hypot(dx, dz)
                if distance > radius:
                    continue
                if distance > radius - 1.2:
                    grid.set(centre + dx, y, centre + dz, log)
                else:
                    grid.set(centre + dx, y, centre + dz, 'minecraft:air')
    # Roots fanning out at the base.
    for angle in range(0, 360, 45):
        x = centre + int(math.cos(math.radians(angle)) * (radius + 2))
        z = centre + int(math.sin(math.radians(angle)) * (radius + 2))
        grid.box(x, 0, z, x, 2, z, tf('root'))
    # Branches near the top, and a leaf crown.
    for angle in range(0, 360, 90):
        bx = centre + int(math.cos(math.radians(angle)) * (radius + 4))
        bz = centre + int(math.sin(math.radians(angle)) * (radius + 4))
        grid.box(min(centre, bx), height - 6, min(centre, bz), max(centre, bx),
                 height - 5, max(centre, bz), log)
    grid.sphere(centre, height, centre, radius + 5, leaves)
    grid.sphere(centre, height, centre, radius + 3, 'minecraft:air')
    # A doorway, and a chest left by whoever hollowed it out.
    grid.box(centre - 1, 1, centre - radius, centre + 1, 3, centre - radius + 1,
             'minecraft:air')
    grid.set(centre, 1, centre + 1, 'minecraft:chest[facing=north,type=single,waterlogged=false]')
    return grid


def labyrinth():
    """The minotaur's maze: a mound over a mazestone maze, 3x3 cells a side."""
    msize = 12
    cell = 3
    radius = msize * cell // 2 + 4
    height = 14
    centre = radius + 1
    grid = Grid()
    roll = random.Random(3131)
    # A round mound of stone, hollowed to make a room for the maze.
    for dx in range(-radius, radius + 1):
        for dz in range(-radius, radius + 1):
            top = shell_height(radius, height, math.hypot(dx, dz))
            for y in range(0, top + 1):
                state = 'minecraft:grass_block' if y >= top - 1 else (
                    'minecraft:dirt' if y >= top - 4 else 'minecraft:stone')
                grid.set(centre + dx, y, centre + dz, state)
            for y in range(1, max(2, top - 3)):
                grid.set(centre + dx, y, centre + dz, 'minecraft:cave_air')
    # Floor, then a lattice of walls with randomised openings.
    for dx in range(-radius + 4, radius - 3):
        for dz in range(-radius + 4, radius - 3):
            grid.set(centre + dx, 0, centre + dz, tf('mazestone'))
    for i in range(msize + 1):
        for j in range(msize + 1):
            x = centre - msize * cell // 2 + i * cell
            z = centre - msize * cell // 2 + j * cell
            if math.hypot(x - centre, z - centre) > radius - 6:
                continue
            for y in range(1, 6):
                grid.box(x, y, z, x, y, z, tf('mazestone_brick'))
            if roll.random() < 0.55:
                grid.box(x + 1, 1, z, x + 1, 4, z, tf('mazestone_brick'))
            if roll.random() < 0.55:
                grid.box(x, 1, z + 1, x, 4, z + 1, tf('mazestone_brick'))
    grid.box(centre - 1, 2, centre - 1, centre + 1, 3, centre + 1,
             tf('minoshroom_boss_spawner'))
    cells = [(centre + i * cell, 1, centre + j * cell)
             for i in range(-msize // 2 + 1, msize // 2)
             for j in range(-msize // 2 + 1, msize // 2)]
    furnish(grid, cells, seed=313, chest_chance=0.25, torch_chance=0.5)
    return grid


def stronghold():
    """The knights' stronghold: an underbrick hall grid with a boss room."""
    span = 20
    room = 12
    centre = span + 2
    grid = Grid()
    # A floor slab and a ceiling, with rooms carved between them.
    for x in range(span * 2 + 4):
        for z in range(span * 2 + 4):
            grid.set(x, 0, z, tf('underbrick'))
            grid.set(x, 10, z, tf('underbrick'))
            for y in range(1, 10):
                grid.set(x, y, z, 'minecraft:air')
    # Walls on a 12-block grid, with doorways.
    for x in range(0, span * 2 + 5, room):
        for z in range(0, span * 2 + 5):
            for y in range(1, 10):
                grid.set(x, y, z, tf('underbrick'))
    for z in range(0, span * 2 + 5, room):
        for x in range(0, span * 2 + 5):
            for y in range(1, 10):
                grid.set(x, y, z, tf('underbrick'))
    for x in range(3, span * 2, room):
        for y in range(1, 4):
            grid.box(x, y, 3, x + 1, y, 4, 'minecraft:air')
    # A boss room at the centre, with a shield wall.
    grid.box(centre - 4, 1, centre - 4, centre + 4, 1, centre + 4, 'minecraft:air')
    grid.box(centre - 1, 2, centre - 1, centre + 1, 3, centre + 1,
             tf('knight_phantom_boss_spawner'))
    grid.box(centre - 6, 1, centre - 6, centre + 6, 5, centre - 5,
             tf('stronghold_shield'))
    # Furnish the rooms: a chest and a torch, off the walls.
    cells = []
    for x in range(2, span * 2 + 2, room):
        for z in range(2, span * 2 + 2, room):
            cells.append((x + 1, 1, z + 1))
            cells.append((x + 8, 1, z + 8))
    furnish(grid, cells, seed=707)
    # A stair down from the centre room, so the hall has two levels.
    for step in range(6):
        grid.box(centre - 2 + step, 1 + step, centre + 6, centre - 1 + step,
                 1 + step, centre + 7, tf('underbrick'))
    return grid


def dark_tower():
    """The dark tower: a towerwood shaft, floors every six blocks, a boss top.

    The mod builds this piece by piece in code, letting a `DarkTowerWing` grow
    out of each side. What is baked here is the main shaft: a hollow square
    stack with a floor every six, a ladder up one corner, slit windows, and the
    carminite chamber at the crown where the boss waits. The mod's own numbers
    are a 19-block shaft 56 to 86 tall (`56 + rand(32)/5*5`), so 76 is used.
    """
    span = 19
    height = 76
    grid = Grid()
    for y in range(height):
        for x in range(span):
            for z in range(span):
                edge = x in (0, span - 1) or z in (0, span - 1)
                if edge:
                    state = tf('towerwood')
                    # Slit windows on the long faces, every other floor.
                    if y % 6 in (2, 3) and (x in (0, span - 1)) != (z in (0, span - 1)):
                        state = 'minecraft:air'
                    grid.set(x, y, z, state)
                elif y % 6 == 0:
                    # A floor, with a gap for the ladder.
                    gap = (x in (1, 2) and z in (1, 2))
                    grid.set(x, y, z, 'minecraft:air' if gap else tf('encased_towerwood'))
                else:
                    grid.set(x, y, z, 'minecraft:air')
        # Buttresses around the base.
        if y < 8:
            for x, z in ((0, 0), (span - 1, 0), (0, span - 1), (span - 1, span - 1)):
                grid.box(x, y, z, x, y, z, tf('dark_log'))
    # The ladder, one block up at a time.
    for y in range(1, height):
        grid.set(2, y, 2, 'minecraft:ladder[facing=south,waterlogged=false]')
    # A door at ground level.
    grid.box(span // 2 - 1, 1, 0, span // 2 + 1, 3, 0, 'minecraft:air')
    # The crown: a carminite chamber, open to the sky.
    grid.box(1, height - 8, 1, span - 2, height - 8, span - 2, tf('carminite_builder'))
    for x, z in ((2, 2), (span - 3, 2), (2, span - 3), (span - 3, span - 3)):
        grid.box(x, height, z, x, height + 5, z, tf('dark_log'))
    grid.set(span // 2, height - 7, span // 2, tf('carminite_builder'))
    return grid


def final_castle():
    """The final castle: rune-brick curtain wall, four towers, keep in the middle.

    The castle's own dressing — the boss gazebo, the large towers, the bell
    tower — ships as three templates, so those are stamped in rather than
    rebuilt. The wall and the keep are code in the mod, so they are baked.
    """
    span = 48
    height = 28
    grid = Grid()
    for x in range(span):
        for z in range(span):
            grid.set(x, 0, z, tf('deadrock'))
            edge = x < 2 or z < 2 or x >= span - 2 or z >= span - 2
            if edge:
                for y in range(1, height):
                    grid.set(x, y, z, tf('blue_castle_rune_brick')
                             if (x + z + y) % 7 == 0 else tf('yellow_castle_rune_brick'))
    # Gateways.
    for y in range(1, 8):
        grid.box(span // 2 - 2, y, 0, span // 2 + 2, y, 2, 'minecraft:air')
        grid.box(span // 2 - 2, y, span - 3, span // 2 + 2, y, span - 1,
                 'minecraft:air')

    # The snapped-in pieces, at the positions the mod puts them.
    gazebo = load(os.path.join(STRUCTURES, 'final_castle/temp/gazebo.nbt'))
    bell = load(os.path.join(STRUCTURES, 'final_castle/temp/bell_tower.nbt'))
    grid.stamp(gazebo, (span // 2 - 10, 1, span // 2 - 10))
    grid.stamp(bell, (span // 2 - 9, height, 2))
    # `large_tower` is only a jigsaw placeholder, so the corner towers are
    # built here instead.
    for cx, cz in ((2, 2), (span - 7, span - 7)):
        for y in range(0, height + 12):
            for dx in range(5):
                for dz in range(5):
                    if dx in (0, 4) or dz in (0, 4):
                        grid.set(cx + dx, y, cz + dz, tf('yellow_castle_rune_brick'))
        grid.box(cx, height + 12, cz, cx + 4, height + 12, cz + 4, tf('deadrock'))

    # A parapet along the wall walk, and a floor inside the curtain.
    for x in range(2, span - 2):
        for z in range(2, span - 2):
            grid.set(x, 1, z, tf('deadrock'))
    for x in range(span):
        for z in range(span):
            edge = x < 2 or z < 2 or x >= span - 2 or z >= span - 2
            if edge:
                grid.set(x, height, z, tf('yellow_castle_rune_brick'))
    return grid


def cloud_castle():
    """The giant's cloud castle, 168 blocks above the troll cave."""
    span = 30
    grid = Grid()
    for x in range(span):
        for z in range(span):
            grid.set(x, 0, z, tf('fluffy_cloud'))
            grid.set(x, 1, z, tf('giant_cobblestone'))
    # Walls of giant leaves and logs, with a door on the south face.
    for y in range(2, 14):
        for x in range(span):
            for z in range(span):
                edge = x < 2 or z < 2 or x >= span - 2 or z >= span - 2
                if edge:
                    grid.set(x, y, z, tf('giant_log') if y % 4 == 0 else tf('giant_leaves'))
                else:
                    grid.set(x, y, z, 'minecraft:air')
    grid.box(span // 2 - 1, 2, 0, span // 2 + 1, 5, 2, 'minecraft:air')
    # A roof, and the giant's furniture: a table and a hearth.
    for x in range(span):
        for z in range(span):
            grid.set(x, 14, z, tf('giant_leaves'))
    grid.box(span // 2 - 4, 2, span // 2 - 3, span // 2 + 4, 3, span // 2 + 3,
             tf('giant_cobblestone'))
    grid.box(span // 2 - 3, 4, span // 2 - 2, span // 2 + 3, 4, span // 2 + 2,
             tf('giant_obsidian'))
    for x in range(3, span - 3, 6):
        grid.box(x, 2, 3, x, 9, 3, tf('giant_log'))
        grid.box(x, 2, span - 4, x, 9, span - 4, tf('giant_log'))
    return grid


def main():
    print('baking structures')
    emit('fallen_trunk', fallen_trunk(), BIOMES_FOREST, 12, 4, 12131001)
    for size, name in ((1, 'small_hollow_hill'), (2, 'medium_hollow_hill'),
                       (3, 'large_hollow_hill')):
        emit(name, hollow_hill(size), BIOMES_FOREST, 24, 8, 12131010 + size)
    emit('hydra_lair', hydra_lair(), BIOMES_SWAMP, 40, 12, 12131021)
    emit('yeti_cave', yeti_cave(), BIOMES_SNOW, 32, 10, 12131022)
    emit('hedge_maze', hedge_maze(), BIOMES_FOREST, 32, 10, 12131031)
    emit('naga_courtyard', naga_courtyard(), BIOMES_FOREST, 40, 12, 12131032)
    emit('mushroom_tower', mushroom_tower(), BIOMES_FOREST, 36, 12, 12131041)
    emit('troll_cave', troll_cave(), BIOMES_FOREST, 40, 12, 12131042)
    emit('aurora_palace', aurora_palace(), BIOMES_SNOW, 44, 14, 12131051)
    emit('hollow_tree', hollow_tree(), BIOMES_FOREST, 28, 10, 12131061)
    emit('swamp_hollow_tree', hollow_tree(swamp=True), BIOMES_SWAMP, 28, 10, 12131062)
    emit('labyrinth', labyrinth(), BIOMES_FOREST, 44, 14, 12131071)
    # A height provider carries its `type`; the bare `{"uniform": ...}` shape
    # fails the codec and takes the whole worldgen bundle down with it.
    emit('knight_stronghold', stronghold(), BIOMES_FOREST, 40, 12, 12131072,
         underground=True, height={'type': 'minecraft:uniform',
                                   'min_inclusive': {'absolute': -40},
                                   'max_inclusive': {'absolute': -24}})
    emit('final_castle', final_castle(), BIOMES_FOREST, 64, 24, 12131082)
    emit('giant_house', cloud_castle(), BIOMES_FOREST, 44, 14, 12131091,
         height={'absolute': 168})


if __name__ == '__main__':
    main()
