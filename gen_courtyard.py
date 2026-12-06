"""Bakes the naga courtyard from the mod's own templates.

The courtyard is not one template: it is an 8x8 cell maze whose cells are filled
with the mod's 26 `courtyard/*` pieces. This port keeps the parts that decide
the result:

  * the maze's connectome, a bit per wall direction, built exactly as
    `StructureMazeGenerator.generateMaze` builds it (including the centre hold
    and the four corner clippings),
  * the per-cell piece choice, which the cell's four bits select:
    line, corner, tee, intersection or cap,
  * the hedge connectors (`hedge_between` + `hedge_line`) that bridge cells,
  * the terrace pieces where a cell has no hedge at all,
  * the "big" hedge sheets, laid over the small ones with half their blocks
    kept, which is what gives the courtyard its ragged silhouette.

Layout constants are the mod's: `ROW_OF_CELLS = 8`, cells of 12 blocks, the
piece offset of 6, and `RADIUS = 44`.
"""
import json
import math
import os
import random

from nbtlib import Grid, load, save, state_of, to_template

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data/twilightforest')
TEMPLATES = os.path.join(DATA, 'structure/courtyard')
OUT_NBT = os.path.join(DATA, 'structure/naga_courtyard.nbt')

ROW_OF_CELLS = 8
CELL = 12
OFFSET = 6
Y0 = 4
RADIUS = int((((ROW_OF_CELLS - 2) / 2.0) * 12.0) + 8)   # 44
MARGIN = 6

# Direction bits, in the order the mod's switch reads them.
EAST, SOUTH, WEST, NORTH = 0b0001, 0b0010, 0b0100, 0b1000
FLOOR_BIT = 0b10000

CACHE = {}


def template(name):
    if name not in CACHE:
        path = os.path.join(TEMPLATES, name + '.nbt')
        CACHE[name] = load(path) if os.path.exists(path) else None
    return CACHE[name]


def stamp(grid, name, x, y, z, rotation=0, big=False, roll=None):
    """Places a courtyard piece with its box's minimum corner at (x, y, z).

    `big` mirrors the mod's second pass: the `_big` sheet is laid over the small
    one, its air ignored and each remaining block kept with a half chance.
    """
    root = template(name + ('_big' if big else ''))
    if root is None:
        return
    size = root['size']
    palette = root.get('palette', [])
    for block in root.get('blocks', []):
        bx, by, bz = block['pos']
        if rotation == 90:
            rx, rz, sx = size[2] - 1 - bz, bx, size[2]
        elif rotation == 180:
            rx, rz, sx = size[0] - 1 - bx, size[2] - 1 - bz, size[0]
        elif rotation == 270:
            rx, rz, sx = bz, size[0] - 1 - bx, size[2]
        else:
            rx, rz, sx = bx, bz, size[0]
        state = state_of(palette[block.get('state', 0)]) if palette else 'minecraft:air'
        if state in ('minecraft:air', 'minecraft:cave_air'):
            continue
        if big and roll is not None and roll.random() > 0.5:
            continue
        grid.set(x + rx, y + by, z + rz, state)


def stamp_hedge(grid, name, x, y, z, rotation, roll):
    stamp(grid, name, x, y, z, rotation)
    stamp(grid, name, x, y, z, rotation, big=True, roll=roll)


# --------------------------------------------------------------- maze

FACINGS = {
    'EAST': (0b0001, 0b0100, 0b1110, 0b1011, 1, 0),
    'SOUTH': (0b0010, 0b1000, 0b1101, 0b0111, 0, 1),
    'WEST': (0b0100, 0b0001, 0b1011, 0b1110, -1, 0),
    'NORTH': (0b1000, 0b0010, 0b0111, 0b1101, 0, -1),
}

DIAGONALS = [
    # (invert x, invert y, is_top, is_left)
    (True, False, True, False),
    (True, True, False, False),
    (False, True, False, True),
    (False, False, True, True),
]


def generate_maze(roll, width, height, max_clipping=2):
    """The mod's connectome, verbatim in spirit and in bit arithmetic."""
    maze = [[0] * (height - 1) for _ in range(width - 1)]
    picked = [[None] * (height - 1) for _ in range(width - 1)]
    for x in range(width - 1):
        for y in range(height - 1):
            name = roll.choice(list(FACINGS))
            picked[x][y] = name
            maze[x][y] |= FACINGS[name][0]

    original = [row[:] for row in maze]

    for y in range(height - 1):
        for x in range(width - 1):
            name = picked[x][y]
            byte, opposite, inverted, inverted_opposite, dx, dy = FACINGS[name]
            if name == 'WEST' and x > 0:
                if not (maze[x - 1][y] & byte) == byte:
                    maze[x - 1][y] |= opposite
                else:
                    maze[x][y] &= inverted
                    maze[x - 1][y] &= FACINGS[picked[x - 1][y]][3]
            if name == 'NORTH' and y > 0:
                if not (maze[x][y - 1] & byte) == byte:
                    maze[x][y - 1] |= opposite
                else:
                    maze[x][y] &= inverted
                    maze[x][y - 1] &= FACINGS[picked[x][y - 1]][3]
            if name == 'EAST' and x < width - 2:
                if not (maze[x + 1][y] & byte) == byte:
                    maze[x + 1][y] |= opposite
                else:
                    maze[x][y] &= inverted
                    maze[x + 1][y] &= FACINGS[picked[x + 1][y]][3]
            if name == 'SOUTH' and y < height - 2:
                if not (maze[x][y + 1] & byte) == byte:
                    maze[x][y + 1] |= opposite
                else:
                    maze[x][y] &= inverted
                    maze[x][y + 1] &= FACINGS[picked[x][y + 1]][3]

    half_x = width // 2 - 1
    half_y = height // 2 - 1
    for name, spec in FACINGS.items():
        maze[half_x + spec[4]][half_y + spec[5]] &= spec[3]
    maze[half_x][half_y] = FLOOR_BIT

    for x in range(1, width - 1):
        for y in range(1, height - 1):
            if original[x][y] == 0:
                if original[x - 1][y] == 0:
                    maze[x][y] |= WEST
                    maze[x - 1][y] |= EAST
                if original[x][y - 1] == 0:
                    maze[x][y] |= NORTH
                    maze[x][y - 1] |= SOUTH

    clippings = []
    for invert_x, invert_y, is_top, is_left in DIAGONALS:
        cx = roll.randint(1, max_clipping)
        cy = roll.randint(1, max_clipping)
        clippings.append((cx, cy, invert_x, invert_y))
        for y in range(cy):
            for x in range(cx):
                px = (width - 2) - x if invert_x else x
                py = (height - 2) - y if invert_y else y
                maze[px][py] |= FLOOR_BIT
    return maze, clippings


# --------------------------------------------------------------- assembly

HEDGE_FOR_BITS = {
    0b0100: 'hedge_end',          # west only
    0b0010: 'hedge_end',          # south only, rotated
}


def build(seed=12131971):
    roll = random.Random(seed)
    maze, clippings = generate_maze(roll, ROW_OF_CELLS, ROW_OF_CELLS)
    grid = Grid()
    base = MARGIN

    for x in range(ROW_OF_CELLS - 1):
        for y in range(ROW_OF_CELLS - 1):
            bits = maze[x][y]
            x_center = x == ROW_OF_CELLS // 2 - 1
            y_center = y == ROW_OF_CELLS // 2 - 1
            if not (x_center or y_center) and (bits & FLOOR_BIT) == FLOOR_BIT:
                continue

            xb = base + x * CELL + OFFSET
            zb = base + y * CELL + OFFSET
            yb = Y0

            rot = 0
            direction = bits & 0b1111
            if not (x_center and y_center):
                # The mod's switch, including its fall-through rotations.
                # The mod's switch falls through one case at a time, so the
                # rotation counts down as the bits are consumed.
                if direction == 0b0010:      # south
                    rot = 3
                elif direction == 0b0001:    # east
                    rot = 2
                elif direction == 0b1000:    # north
                    rot = 1
                elif direction == 0b0100:    # west
                    rot = 0
                elif direction in (0b1001, 0b1100, 0b0110, 0b0011):
                    rot = {0b0011: 0, 0b0110: 1, 0b1100: 2, 0b1001: 3}[direction]
                elif direction in (0b1101, 0b1110, 0b0111, 0b1011):
                    rot = {0b1011: 0, 0b0111: 1, 0b1110: 2, 0b1101: 3}[direction]
                elif direction in (0b1010, 0b0101):
                    rot = 0 if direction == 0b0101 else 1
                elif direction == 0b1111:
                    rot = 0

                if direction in (0b0001, 0b0010, 0b0100, 0b1000):
                    name = 'hedge_end_pillar' if roll.random() < 0.5 else 'hedge_end'
                    stamp_hedge(grid, name, xb, yb, zb, rot, roll)
                elif direction in (0b0011, 0b0110, 0b1100, 0b1001):
                    stamp_hedge(grid, 'hedge_corner', xb, yb, zb, rot, roll)
                elif direction in (0b0111, 0b1011, 0b1101, 0b1110):
                    stamp_hedge(grid, 'hedge_t', xb, yb, zb, rot, roll)
                elif direction in (0b0101, 0b1010):
                    stamp_hedge(grid, 'hedge_line', xb, yb, zb, rot, roll)
                elif direction == 0b1111:
                    stamp_hedge(grid, 'hedge_intersection', xb, yb, zb, 0, roll)
                else:
                    # A terrace where the maze opens up.
                    name = roll.choice(['terrace_fire', 'terrace_duct', 'terrace_channel',
                                        'terrace_reservoir', 'terrace_statue'])
                    stamp(grid, name, xb - 6, yb - 3, zb - 6)

            # Hedge connectors bridge the gap between cells.
            connect_west = (bits & WEST) == WEST
            connect_north = (bits & NORTH) == NORTH
            connect_east = (bits & EAST) == EAST
            connect_south = (bits & SOUTH) == SOUTH

            if connect_west:
                stamp(grid, 'hedge_between', xb - 1, yb, zb)
                if x > 0 and (maze[x - 1][y] & FLOOR_BIT) != FLOOR_BIT:
                    stamp(grid, 'hedge_between', xb - 7, yb, zb)
                stamp(grid, 'hedge_line', xb - 6, yb, zb, 0)
            if connect_north:
                stamp(grid, 'hedge_between', xb + 4, yb, zb - 1, 90)
                if y > 0 and (maze[x][y - 1] & FLOOR_BIT) != FLOOR_BIT:
                    stamp(grid, 'hedge_between', xb + 4, yb, zb - 7, 90)
                stamp(grid, 'hedge_line', xb, yb, zb - 6, 90)
            if connect_east and (x >= ROW_OF_CELLS - 2 or (maze[x + 1][y] & FLOOR_BIT) == FLOOR_BIT):
                stamp(grid, 'hedge_between', xb + 5, yb, zb)
                stamp(grid, 'hedge_line', xb + 6, yb, zb, 0)
            if connect_south and (y >= ROW_OF_CELLS - 2 or (maze[x][y + 1] & FLOOR_BIT) == FLOOR_BIT):
                stamp(grid, 'hedge_between', xb + 4, yb, zb + 5, 90)
                stamp(grid, 'hedge_line', xb, yb, zb + 6, 90)

    # A floor under everything, since the path pieces are skipped.
    span = RADIUS * 2
    for x in range(base - 2, base + span + 2):
        for z in range(base - 2, base + span + 2):
            # Solid from bedrock up to the walk level, not two thin slabs.
            for y in range(Y0):
                grid.set(x, y, z, 'twilightforest:mazestone')

    # The outer wall: 11-block sections, a 5x5 corner at each end.
    # `courtyard_wall` is 11 long in X and 3 thick in Z, so the pieces that run
    # along Z are the same template turned a quarter.
    inner = MARGIN
    for step in range(inner + 5, inner + span - 5, 11):
        stamp(grid, 'courtyard_wall', step, Y0, inner)
        stamp(grid, 'courtyard_wall', step, Y0, inner + span - 3)
        stamp(grid, 'courtyard_wall', inner, Y0, step, 90)
        stamp(grid, 'courtyard_wall', inner + span - 3, Y0, step, 270)
    for cx, cz, rot in ((inner, inner, 0),
                        (inner + span - 5, inner, 270),
                        (inner + span - 5, inner + span - 5, 180),
                        (inner, inner + span - 5, 90)):
        stamp(grid, 'courtyard_wall_corner', cx, Y0, cz, rot)

    # The centre: a path platform with the naga's spawner on it.
    centre = base + (ROW_OF_CELLS // 2 - 1) * CELL + OFFSET
    stamp(grid, 'pathway', centre - 3, Y0, centre - 3)
    grid.box(centre, Y0, centre, centre, Y0, centre, 'minecraft:air')
    grid.set(centre, Y0, centre, 'minecraft:spawner')
    return grid


def main():
    grid = build()
    size = [RADIUS * 2 + MARGIN * 2 + 12, 14, RADIUS * 2 + MARGIN * 2 + 12]
    template_root = to_template(grid, size)
    save(OUT_NBT, template_root)
    print(f'naga_courtyard: {len(grid.blocks)} blocks, size {size}')


if __name__ == '__main__':
    main()
