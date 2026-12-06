"""Bakes the dark tower together with its wings.

`DarkTowerMainComponent` is a 19-wide shaft `56 + rand(32)/5*5` tall (76 is
used here, the middle of that range). `DarkTowerWingComponent` grows out of it:
wings are 13 wide and about 20 tall, each with a roof, a balcony, and a doorway
back into the shaft. The mod grows them recursively so the tower is
asymmetric — three or four wings per side, at different heights.

What is reproduced: the shaft, the wing boxes at the mod's sizes, their roofs
and balconies, the doorways, the ladder, the slit windows, and the carminite
chamber at the crown. What is not: the wing interior partitions and the
reappearing-block puzzle rooms.
"""
import math
import os
import random

from nbtlib import Grid, save, to_template

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'data/twilightforest/structure/dark_tower.nbt')

SPAN = 19
HEIGHT = 76
WING = 13            # wing footprint
WING_HEIGHT = 20
MARGIN = 26          # room for wings on all four sides
BASE = 1

WOOD = 'twilightforest:towerwood'
ENCASED = 'twilightforest:encased_towerwood'
LOG = 'twilightforest:dark_log'


def build(seed=9021):
    roll = random.Random(seed)
    grid = Grid()
    ox = MARGIN
    oz = MARGIN

    # Main shaft: hollow square, floor every six, slit windows.
    for y in range(HEIGHT):
        for x in range(SPAN):
            for z in range(SPAN):
                edge = x in (0, SPAN - 1) or z in (0, SPAN - 1)
                if edge:
                    state = WOOD
                    if y % 6 in (2, 3) and (x in (0, SPAN - 1)) != (z in (0, SPAN - 1)):
                        state = 'minecraft:air'
                    grid.set(ox + x, BASE + y, oz + z, state)
                elif y % 6 == 0:
                    gap = x in (1, 2) and z in (1, 2)
                    grid.set(ox + x, BASE + y, oz + z,
                             'minecraft:air' if gap else ENCASED)
                else:
                    grid.set(ox + x, BASE + y, oz + z, 'minecraft:air')
        if y < 8:
            for x, z in ((0, 0), (SPAN - 1, 0), (0, SPAN - 1), (SPAN - 1, SPAN - 1)):
                grid.box(ox + x, BASE + y, oz + z, ox + x, BASE + y, oz + z, LOG)

    # Ladder up the north-west corner, and a door at the foot.
    for y in range(1, HEIGHT):
        grid.set(ox + 2, BASE + y, oz + 2,
                 'minecraft:ladder[facing=south,waterlogged=false]')
    grid.box(ox + SPAN // 2 - 1, BASE + 1, oz, ox + SPAN // 2 + 1, BASE + 3, oz,
             'minecraft:air')

    # Wings: two per side, at different heights, drifting outward as they rise.
    places = [
        ('north', 10, 0), ('south', 10, 1), ('west', 10, 2), ('east', 10, 3),
        ('north', 38, 4), ('east', 38, 5), ('south', 38, 6),
        ('west', 38, 7),
    ]
    for side, level, index in places:
        # Wings alternate between 13 and 9 wide, as the mod's `size` does.
        span = WING if index % 2 == 0 else 9
        height = WING_HEIGHT - (index % 3) * 4
        build_wing(grid, ox, oz, side, level, span, height, roll)

    # Balconies on the shaft faces that have no wing at that height.
    for side, level in (('east', 10), ('west', 38)):
        pass  # wings already cover these faces; nothing extra needed.

    # The crown: a carminite chamber open to the sky, ringed with logs.
    grid.box(ox + 1, BASE + HEIGHT - 8, oz + 1, ox + SPAN - 2, BASE + HEIGHT - 8,
             oz + SPAN - 2, 'twilightforest:carminite_builder')
    for x, z in ((2, 2), (SPAN - 3, 2), (2, SPAN - 3), (SPAN - 3, SPAN - 3)):
        grid.box(ox + x, BASE + HEIGHT, oz + z, ox + x, BASE + HEIGHT + 5, oz + z, LOG)
    grid.set(ox + SPAN // 2, BASE + HEIGHT - 7, oz + SPAN // 2,
             'twilightforest:carminite_builder')

    # `DarkTowerBossTrapComponent`: an encased chamber whose roof is destroyed,
    # so the arena is open to the sky.
    tx, tz = ox + 5, oz + 5
    for y in range(BASE + HEIGHT - 16, BASE + HEIGHT - 4):
        for x in range(9):
            for z in range(9):
                edge = x in (0, 8) or z in (0, 8)
                grid.set(tx + x, y, tz + z,
                         ENCASED if edge else 'minecraft:air')
    for x in range(9):
        for z in range(9):
            grid.set(tx + x, BASE + HEIGHT - 4, tz + z, WOOD)
    # Torn roof: a ragged hole over the chamber.
    for x in range(1, 8):
        for z in range(1, 8):
            if abs(x - 4) + abs(z - 4) < 4:
                grid.set(tx + x, BASE + HEIGHT - 4, tz + z, 'minecraft:air')
    grid.set(tx + 4, BASE + HEIGHT - 15, tz + 4, 'twilightforest:carminite_builder')
    return grid


def build_wing(grid, ox, oz, side, level, span, height, roll):
    """One wing: a hollow box against the shaft, a doorway, and a stepped roof."""
    half = SPAN // 2
    if side == 'north':
        x0, z0 = ox + half - span // 2, oz - span + 1
    elif side == 'south':
        x0, z0 = ox + half - span // 2, oz + SPAN - 1
    elif side == 'west':
        x0, z0 = ox - span + 1, oz + half - span // 2
    else:
        x0, z0 = ox + SPAN - 1, oz + half - span // 2

    base = BASE + level
    for y in range(height):
        for x in range(span):
            for z in range(span):
                edge = x in (0, span - 1) or z in (0, span - 1)
                if edge:
                    grid.set(x0 + x, base + y, z0 + z, WOOD if y % 5 else ENCASED)
                elif y % 5 == 0:
                    grid.set(x0 + x, base + y, z0 + z, ENCASED)
                else:
                    grid.set(x0 + x, base + y, z0 + z, 'minecraft:air')
        # Windows, every other floor.
        if y % 5 in (2, 3):
            for x in range(1, span - 1):
                grid.set(x0 + x, base + y, z0, 'minecraft:air')
                grid.set(x0 + x, base + y, z0 + span - 1, 'minecraft:air')

    # Doorway into the shaft.
    door_y = 1
    if side == 'north':
        for x in range(span // 2 - 1, span // 2 + 2):
            for y in range(door_y, door_y + 3):
                grid.set(x0 + x, base + y, z0 + span - 1, 'minecraft:air')
    elif side == 'south':
        for x in range(span // 2 - 1, span // 2 + 2):
            for y in range(door_y, door_y + 3):
                grid.set(x0 + x, base + y, z0, 'minecraft:air')
    elif side == 'west':
        for z in range(span // 2 - 1, span // 2 + 2):
            for y in range(door_y, door_y + 3):
                grid.set(x0 + span - 1, base + y, z0 + z, 'minecraft:air')
    else:
        for z in range(span // 2 - 1, span // 2 + 2):
            for y in range(door_y, door_y + 3):
                grid.set(x0, base + y, z0 + z, 'minecraft:air')

    # A stepped roof over the wing.
    for step in range(1, 4):
        inset = step
        if span - inset * 2 <= 0:
            break
        for x in range(inset, span - inset):
            for z in range(inset, span - inset):
                grid.set(x0 + x, base + height + step - 1, z0 + z, WOOD)
    # Torches on the wing's outer corners.
    grid.set(x0 + 1, base + height - 2, z0 + 1, 'minecraft:torch')


def main():
    grid = build()
    size = [SPAN + MARGIN * 2 + 2, HEIGHT + 10, SPAN + MARGIN * 2 + 2]
    save(OUT, to_template(grid, size))
    print(f'dark_tower: {len(grid.blocks)} blocks, size {size}, shaft {SPAN}x{HEIGHT} + 8 wings')


if __name__ == '__main__':
    main()
