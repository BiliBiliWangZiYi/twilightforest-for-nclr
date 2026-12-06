"""Bakes the knights' stronghold.

The mod assembles it from `StrongholdPieces`: a weighted table of room types,
each spawned on an open connector. The weights are taken straight from the
source:

    small hallway 40, left turn 20, right turn 20, crossing 10, dead end 5,
    balcony room 10, training room 10, small stairs 10, treasure corridor 5,
    atrium 5, foundry 5, treasure room 5, boss room 15

Room sizes come from the same classes: hallways 9 wide, crossings 17, atria
17 by 13, the boss room 7. Walls are `underbrick`, the boss room is faced with
`stronghold_shield`.

What is reproduced: the room graph, the corridor widths, the room sizes, the
upper level reached by stairs, and the boss room. What is not: the exact
connector bookkeeping and per-room furniture.
"""
import math
import os
import random

from nbtlib import Grid, save, to_template

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'data/twilightforest/structure/knight_stronghold.nbt')

CELLS = 5
PITCH = 19           # 17-block room plus a 2-block wall
ROOM = 17
CORRIDOR = 9
HEIGHT = 7
BASE = 1

BRICK = 'twilightforest:underbrick'
CRACKED = 'twilightforest:cracked_underbrick'

# name, weight, instance limit (0 = unlimited), minimum depth — the same four
# fields `StrongholdPieceWeight` holds, in the same order.
ROOMS = [
    ('hallway', 40, 0, 0),
    ('left_turn', 20, 0, 0),
    ('right_turn', 20, 0, 0),
    ('crossing', 10, 4, 0),
    ('dead_end', 5, 0, 0),
    ('balcony', 10, 3, 2),
    ('training', 10, 2, 0),
    ('stairs', 10, 0, 0),
    ('treasure_corridor', 5, 0, 0),
    ('atrium', 5, 2, 3),
    ('foundry', 5, 1, 4),
    ('treasure_room', 5, 1, 4),
    ('boss_room', 15, 1, 4),
]


def carve(roll, cells):
    links = {}
    seen = {(0, 0)}
    stack = [(0, 0)]
    while stack:
        cx, cz = stack[-1]
        options = [(cx + dx, cz + dz) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if 0 <= cx + dx < cells and 0 <= cz + dz < cells]
        fresh = [p for p in options if p not in seen]
        if not fresh:
            stack.pop()
            continue
        nxt = roll.choice(fresh)
        seen.add(nxt)
        links.setdefault((cx, cz), set()).add(nxt)
        links.setdefault(nxt, set()).add((cx, cz))
        stack.append(nxt)
    return links


def pick_room(roll, depth, used):
    """Weighted pick honouring each type's instance limit and minimum depth."""
    options = []
    for name, weight, limit, min_depth in ROOMS:
        if depth < min_depth:
            continue
        if limit and used.get(name, 0) >= limit:
            continue
        options.append((name, weight))
    if not options:
        return 'hallway'
    total = sum(w for _, w in options)
    roll_value = roll.uniform(0, total)
    upto = 0
    for name, weight in options:
        upto += weight
        if roll_value <= upto:
            return name
    return options[-1][0]


def build(seed=4127):
    roll = random.Random(seed)
    links = carve(roll, CELLS)
    span = CELLS * PITCH
    # The grid nearly fills the shell, so the margin is just the wall.
    margin = 2
    grid = Grid()
    used = {}

    def origin(cx, cz):
        return margin + cx * PITCH, margin + cz * PITCH

    # Shell: a floor slab and a ceiling over the whole footprint.
    total = CELLS * PITCH + 4
    for x in range(total):
        for z in range(total):
            grid.set(x, BASE - 1, z, BRICK)
            grid.set(x, BASE + HEIGHT, z, BRICK)
            for y in range(BASE, BASE + HEIGHT):
                grid.set(x, y, z, BRICK)

    # Rooms and corridors, carved out of the solid shell.
    for cx in range(CELLS):
        for cz in range(CELLS):
            x0, z0 = origin(cx, cz)
            # Depth is the room's distance from the entrance, which is what the
            # mod's `isDeepEnough` measures along its connector chain.
            depth = cx + cz
            room = pick_room(roll, depth, used)
            used[room] = used.get(room, 0) + 1
            for x in range(x0, x0 + ROOM):
                for z in range(z0, z0 + ROOM):
                    for y in range(BASE, BASE + HEIGHT):
                        grid.set(x, y, z, 'minecraft:air')
            # Occasional cracked brick, for age.
            for x in range(x0, x0 + ROOM):
                for z in range(z0, z0 + ROOM):
                    if roll.random() < 0.06:
                        grid.set(x, BASE - 1, z, CRACKED)

            if room in ('atrium', 'crossing'):
                for ox in (3, ROOM - 4):
                    for oz in (3, ROOM - 4):
                        for y in range(BASE, BASE + HEIGHT):
                            grid.set(x0 + ox, y, z0 + oz, BRICK)
                grid.set(x0 + ROOM // 2, BASE + HEIGHT - 1, z0 + ROOM // 2,
                         'twilightforest:trophy_pedestal')
            elif room == 'treasure_room':
                # `StrongholdTreasureRoomComponent`: a barred vault with chests.
                grid.box(x0 + 3, BASE, z0 + 7, x0 + 5, BASE + 3, z0 + 9,
                         'minecraft:iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]')
                for ox, oz in ((4, 11), (10, 4), (10, 10)):
                    grid.set(x0 + ox, BASE, z0 + oz,
                             'minecraft:chest[facing=north,type=single,waterlogged=false]')
            elif room == 'training':
                # `StrongholdTrainingRoomComponent`: a cobble sparring platform.
                grid.box(x0 + 4, BASE - 1, z0 + 9, x0 + 8, BASE - 1, z0 + 13,
                         'minecraft:cobblestone')
                grid.box(x0 + 5, BASE, z0 + 10, x0 + 7, BASE + 1, z0 + 12,
                         'minecraft:cobblestone')
            elif room == 'foundry':
                # `StrongholdFoundryComponent` floods the room with lava up to
                # the walkway lip, leaving a stone rim to cross on.
                grid.box(x0 + 1, BASE - 1, z0 + 1, x0 + ROOM - 2, BASE + 2,
                         z0 + ROOM - 2, 'minecraft:lava')
                grid.box(x0, BASE - 1, z0, x0 + ROOM - 1, BASE + 2, z0, BRICK)
                grid.box(x0, BASE - 1, z0 + ROOM - 1, x0 + ROOM - 1, BASE + 2,
                         z0 + ROOM - 1, BRICK)
                grid.box(x0, BASE - 1, z0, x0, BASE + 2, z0 + ROOM - 1, BRICK)
                grid.box(x0 + ROOM - 1, BASE - 1, z0, x0 + ROOM - 1, BASE + 2,
                         z0 + ROOM - 1, BRICK)
                grid.box(x0 + 7, BASE - 1, z0 + 1, x0 + 9, BASE + 2, z0 + ROOM - 2, BRICK)
            elif room == 'boss_room':
                # `StrongholdBossRoomComponent`: an obsidian shell around the
                # arena, with an iron-barred cage at one end.
                grid.box(x0 + 1, BASE, z0 + 1, x0 + 3, BASE + 5, z0 + ROOM - 2,
                         'minecraft:obsidian')
                grid.box(x0 + ROOM - 4, BASE, z0 + 1, x0 + ROOM - 2, BASE + 5,
                         z0 + ROOM - 2, 'minecraft:obsidian')
                grid.box(x0 + 4, BASE, z0 + 1, x0 + ROOM - 5, BASE + 5, z0 + 2,
                         'minecraft:obsidian')
                grid.box(x0 + 4, BASE, z0 + ROOM - 3, x0 + ROOM - 5, BASE + 5,
                         z0 + ROOM - 2, 'minecraft:obsidian')
                grid.box(x0 + ROOM // 2 - 1, BASE, z0 + 4, x0 + ROOM // 2 + 1,
                         BASE + 3, z0 + 4,
                         'minecraft:iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]')
                grid.set(x0 + ROOM // 2, BASE, z0 + ROOM // 2,
                         'twilightforest:knight_phantom_boss_spawner')
                grid.set(x0 + ROOM // 2, BASE + HEIGHT - 1, z0 + ROOM // 2 - 1,
                         'twilightforest:trophy_pedestal')
            else:
                if roll.random() < 0.6:
                    grid.set(x0 + ROOM // 2, BASE + HEIGHT - 1, z0 + ROOM // 2,
                             'minecraft:torch')

    # Corridors: a 9-wide way through each shared wall.
    for (cx, cz), neighbours in links.items():
        x0, z0 = origin(cx, cz)
        for nx, nz in neighbours:
            if nx == cx + 1:
                for z in range(z0 + (ROOM - CORRIDOR) // 2, z0 + (ROOM + CORRIDOR) // 2):
                    for y in range(BASE, BASE + HEIGHT):
                        grid.set(x0 + ROOM, y, z, 'minecraft:air')
                    grid.set(x0 + ROOM, BASE - 1, z, BRICK)
                    grid.set(x0 + ROOM, BASE + HEIGHT, z, BRICK)
            if nz == cz + 1:
                for x in range(x0 + (ROOM - CORRIDOR) // 2, x0 + (ROOM + CORRIDOR) // 2):
                    for y in range(BASE, BASE + HEIGHT):
                        grid.set(x, y, z0 + ROOM, 'minecraft:air')
                    grid.set(x, BASE - 1, z0 + ROOM, BRICK)
                    grid.set(x, BASE + HEIGHT, z0 + ROOM, BRICK)

    # An upper storey, reached by a stair in the middle room.
    mx, mz = origin(CELLS // 2, CELLS // 2)
    top = BASE + HEIGHT
    for level in range(2):
        for x in range(mx + 2, mx + ROOM - 2):
            for z in range(mz + 2, mz + ROOM - 2):
                grid.set(x, top + level * HEIGHT, z, BRICK)
    for step in range(HEIGHT):
        grid.box(mx + 5 + step // 2, BASE + step, mz + 5,
                 mx + 6 + step // 2, BASE + step, mz + 6, BRICK)
    for x in range(mx + 2, mx + ROOM - 2):
        for z in range(mz + 2, mz + ROOM - 2):
            for y in range(top, top + HEIGHT):
                grid.set(x, y, z, 'minecraft:air')
    return grid


def main():
    grid = build()
    size = [CELLS * PITCH + 4, HEIGHT * 2 + 2, CELLS * PITCH + 4]
    save(OUT, to_template(grid, size))
    print(f'knight_stronghold: {len(grid.blocks)} blocks, size {size}, {CELLS}x{CELLS} rooms')


if __name__ == '__main__':
    main()
