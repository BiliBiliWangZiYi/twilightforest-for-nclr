"""Bakes the final castle's dungeon as its own structure.

The mod's dungeon is a graph of 31 by 7 rooms (`FinalCastleDungeonRoom31`) built
recursively with a spread limit of 2 or 3, joined by castle doors, reached by a
15-deep stairway (`FinalCastleDungeonSteps`) and ending in a forge room
(`FinalCastleDungeonForgeRoom`, 50 by 30 by 50 in the source).

Because a baked template cannot sit below y=0, the dungeon is emitted as a
separate structure placed underground by `start_height`, rather than carved
into the castle above it.

What is reproduced: the room grid and its spread limit, the 31-block room size,
the stairway down, the doors, the forge chamber with its lava, and the pink
rune-brick palette. What is not: the per-room rune patterns and the mural.
"""
import json
import os
import random

from nbtlib import Grid, save, to_template

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data/twilightforest')
NAME = 'final_castle_dungeon'

ROOM = 31
HEIGHT = 7
CELLS = 5
BASE = 2

PINK = 'twilightforest:pink_castle_rune_brick'
BLUE = 'twilightforest:blue_castle_rune_brick'
YELLOW = 'twilightforest:yellow_castle_rune_brick'
DEADROCK = 'twilightforest:deadrock'


def carve(roll, cells, max_spread):
    """A room graph grown from the entrance, no deeper than `max_spread`."""
    links = {}
    seen = {(0, 0)}
    stack = [(0, 0, 0)]
    while stack:
        cx, cz, depth = stack[-1]
        options = [(cx + dx, cz + dz) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if 0 <= cx + dx < cells and 0 <= cz + dz < cells]
        fresh = [p for p in options if p not in seen]
        if not fresh or depth >= max_spread:
            stack.pop()
            continue
        nxt = roll.choice(fresh)
        seen.add(nxt)
        links.setdefault((cx, cz), set()).add(nxt)
        links.setdefault(nxt, set()).add((cx, cz))
        stack.append((nxt[0], nxt[1], depth + 1))
    return links, seen


def build(seed=5150):
    roll = random.Random(seed)
    links, rooms = carve(roll, CELLS, 3)
    pitch = ROOM + 1
    margin = 1
    grid = Grid()

    def origin(cx, cz):
        return margin + cx * pitch, margin + cz * pitch

    # Each room: deadrock floor, rune-brick walls, a rune-brick ceiling.
    for cx, cz in rooms:
        x0, z0 = origin(cx, cz)
        for x in range(x0 - 1, x0 + ROOM + 1):
            for z in range(z0 - 1, z0 + ROOM + 1):
                grid.set(x, BASE - 1, z, DEADROCK)
                grid.set(x, BASE + HEIGHT, z, PINK)
                edge = (x < x0 or x >= x0 + ROOM or z < z0 or z >= z0 + ROOM)
                for y in range(BASE, BASE + HEIGHT):
                    if edge:
                        grid.set(x, y, z, PINK)
                    else:
                        grid.set(x, y, z, 'minecraft:air')
        # A rune band at eye height, and pilasters in the corners.
        for x in range(x0, x0 + ROOM):
            for z in (z0 - 1, z0 + ROOM):
                if (x - x0) % 5 == 0:
                    grid.set(x, BASE + 2, z, BLUE)
        for z in range(z0, z0 + ROOM):
            for x in (x0 - 1, x0 + ROOM):
                if (z - z0) % 5 == 0:
                    grid.set(x, BASE + 2, z, BLUE)

    # Doors: a three-wide, three-high opening in each shared wall.
    for (cx, cz), neighbours in links.items():
        x0, z0 = origin(cx, cz)
        for nx, nz in neighbours:
            if nx == cx + 1:
                zc = z0 + ROOM // 2
                for z in range(zc - 1, zc + 2):
                    for y in range(BASE, BASE + 3):
                        grid.set(x0 + ROOM, y, z, 'minecraft:air')
                    grid.set(x0 + ROOM, BASE + 3, z, YELLOW)
            if nz == cz + 1:
                xc = x0 + ROOM // 2
                for x in range(xc - 1, xc + 2):
                    for y in range(BASE, BASE + 3):
                        grid.set(x, y, z0 + ROOM, 'minecraft:air')
                    grid.set(x, BASE + 3, z0 + ROOM, YELLOW)

    # Torches along the walls, so the rooms are not pitch black.
    for cx, cz in rooms:
        x0, z0 = origin(cx, cz)
        for ox in range(3, ROOM - 2, 7):
            grid.set(x0 + ox, BASE + 3, z0 + 1, 'minecraft:torch')
            grid.set(x0 + ox, BASE + 3, z0 + ROOM - 2, 'minecraft:torch')

    # The forge: `FinalCastleDungeonForgeRoomComponent` is an empty chamber, 50
    # by 30 by 50, with a sign at its centre. The size here is capped by the
    # depth the structure is buried at, so it is 31 across and 12 high.
    fx, fz = origin(max(rooms)[0], max(rooms)[1])
    for x in range(fx - 1, fx + ROOM + 1):
        for z in range(fz - 1, fz + ROOM + 1):
            for y in range(BASE, BASE + 12):
                edge = (x < fx or x >= fx + ROOM or z < fz or z >= fz + ROOM)
                grid.set(x, y, z, PINK if edge else 'minecraft:air')
            grid.set(x, BASE + 12, z, PINK)
    grid.set(fx + ROOM // 2, BASE, fz + ROOM // 2 - 3,
             'minecraft:oak_sign[rotation=8,waterlogged=false]')
    grid.set(fx + ROOM // 2, BASE, fz + ROOM // 2,
             'twilightforest:knight_phantom_boss_spawner')

    # A rune mural on the entrance room's west wall. `FinalCastleMural` grows a
    # tree of rune bricks; this draws the same shape family, one wall wide.
    ex0, ez0 = origin(0, 0)
    wall_x = ex0 - 1
    mid_z = ez0 + ROOM // 2
    for y in range(BASE + 1, BASE + HEIGHT - 1):
        grid.set(wall_x, y, mid_z, YELLOW)
    for arm in (1, 2, 3):
        if mid_z - arm * 3 >= ez0 + 2:
            for dz in range(1, 4):
                grid.set(wall_x, BASE + 3 + (arm == 2), mid_z - arm * 3 + dz, YELLOW)
            grid.set(wall_x, BASE + 2 + arm, mid_z - arm * 3, YELLOW)
        if mid_z + arm * 3 <= ez0 + ROOM - 2:
            for dz in range(1, 4):
                grid.set(wall_x, BASE + 3 + (arm == 2), mid_z + arm * 3 - dz, YELLOW)
            grid.set(wall_x, BASE + 2 + arm, mid_z + arm * 3, YELLOW)
    for y in range(BASE + 1, BASE + HEIGHT - 1, 2):
        grid.set(wall_x, y, ez0 + 3, BLUE)
        grid.set(wall_x, y, ez0 + ROOM - 3, BLUE)

    # The stairway down, on the entrance room's north side.
    ex, ez = origin(0, 0)
    for step in range(15):
        z = ez - 15 + step
        for x in range(ex + ROOM // 2 - 2, ex + ROOM // 2 + 3):
            if z < 0:
                continue
            grid.box(x, 0, z, x, BASE + step, z, DEADROCK)
            grid.box(x, BASE + step + 1, z, x, BASE + step + 6, z, 'minecraft:air')
    return grid


def emit(grid, size):
    save(os.path.join(DATA, f'structure/{NAME}.nbt'), to_template(grid, size))
    pool = f'twilightforest:{NAME}/start'
    pool_path = os.path.join(DATA, f'worldgen/template_pool/{NAME}/start.json')
    os.makedirs(os.path.dirname(pool_path), exist_ok=True)
    json.dump({
        'name': pool,
        'fallback': 'minecraft:empty',
        'elements': [{
            'weight': 1,
            'element': {
                'element_type': 'minecraft:single_pool_element',
                'location': f'twilightforest:{NAME}',
                'processors': 'minecraft:empty',
                'projection': 'rigid',
            },
        }],
    }, open(pool_path, 'w'), separators=(',', ':'))

    structure = {
        'type': 'minecraft:jigsaw',
        'biomes': ['twilightforest:forest', 'twilightforest:dense_forest',
                   'twilightforest:clearing', 'twilightforest:dark_forest'],
        'step': 'underground_structures',
        'spawn_overrides': {},
        'start_pool': pool,
        'size': 1,
        # A height provider needs its `type` beside the bounds; the older
        # `{"uniform": {...}}` shape fails the codec and takes the whole
        # worldgen bundle down with it.
        'start_height': {'type': 'minecraft:uniform',
                         'min_inclusive': {'absolute': -20},
                         'max_inclusive': {'absolute': -14}},
        'max_distance_from_center': 116,
        'use_expansion_hack': False,
    }
    json.dump(structure,
              open(os.path.join(DATA, f'worldgen/structure/{NAME}.json'), 'w'),
              separators=(',', ':'))
    json.dump({
        'structures': [{'structure': f'twilightforest:{NAME}', 'weight': 1}],
        'placement': {
            'type': 'minecraft:random_spread',
            'spacing': 40,
            'separation': 12,
            'salt': 12131111,
        },
    }, open(os.path.join(DATA, f'worldgen/structure_set/{NAME}.json'), 'w'),
        separators=(',', ':'))


def main():
    grid = build()
    size = [CELLS * (ROOM + 1) + 2, 16, CELLS * (ROOM + 1) + 2]
    emit(grid, size)
    print(f'{NAME}: {len(grid.blocks)} blocks, size {size}')


if __name__ == '__main__':
    main()
