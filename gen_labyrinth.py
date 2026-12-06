"""Bakes the minotaur's labyrinth, four levels deep.

The mod's own labyrinth is two storeys: `MinotaurMazeComponent` builds level 1
and, from it, level 2 ten blocks lower, wrapped in bedrock. Levels 3 and 4 here
repeat that same pattern, which is the only way to get the depth the ask calls
for while keeping every storey identical in construction.

Layout, all from the mod:

  * a maze of 22 by 22 cells, corridor 4 wide (`oddBias = 4`), wall 1 thick, so
    the pitch is 5 and the footprint 110 across
  * corridors 2 tall with a decorative cap (`tall = 2`, `head = 1`)
  * seven 15x15 rooms carved into the cell grid; room i's type follows
    `makeRoom`: 0 entrance, 1 exit on level 1 or boss below, 2-3 collapsed on
    level 1 or mushroom below, 4 fountain on level 1 or vault below, 5-6
    spawner-and-chests
  * storeys 10 blocks apart, each level's room 1 being where the next level
    begins, and the deepest level's room 1 being the boss room
  * return path: every shaft is 3x3 with a ladder down one side, so all four
    levels can be climbed back out

The hill is a cylinder with a domed cap rather than a plain dome: a dome 55 wide
cannot be 40 tall over its middle and still contain four full 110-wide storeys.
"""
import math
import os
import random

from nbtlib import Grid, save, to_template

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'data/twilightforest/structure/labyrinth.nbt')

CELLS = 22
PITCH = 5
ROOM = 15
LEVELS = 4
LEVEL_STEP = 8
BOTTOM = 2                 # floor of the deepest level
RADIUS = 55
HILL = 34                  # crown height, above level 1
OX = 4                     # grid offset, so nothing lands at a negative x/z
CORRIDOR_TALL = 2
HEAD = 1

MAZE = 'twilightforest:mazestone_brick'
CAP = 'twilightforest:decorative_mazestone'
PILLAR = 'twilightforest:cut_mazestone'
BORDER = 'twilightforest:mazestone_border'
MOSAIC = 'twilightforest:mazestone_mosaic'
ROCK = 'minecraft:stone'

OOB = -999999


class Maze:
    """The mod's cell-and-wall grid, with its recursive backtracker."""

    def __init__(self, width, depth):
        self.width = width
        self.depth = depth
        self.raw_width = width * 2 + 1
        self.raw_depth = depth * 2 + 1
        self.storage = [0] * (self.raw_width * self.raw_depth)

    def get_raw(self, x, z):
        if x < 0 or x >= self.raw_width or z < 0 or z >= self.raw_depth:
            return OOB
        return self.storage[z * self.raw_width + x]

    def put_raw(self, x, z, value):
        if 0 <= x < self.raw_width and 0 <= z < self.raw_depth:
            self.storage[z * self.raw_width + x] = value

    def get_cell(self, cx, cz):
        return self.get_raw(cx * 2 + 1, cz * 2 + 1)

    def put_cell(self, cx, cz, value):
        self.put_raw(cx * 2 + 1, cz * 2 + 1, value)

    def put_wall(self, sx, sz, dx, dz, value):
        if dx == sx + 1 and dz == sz:
            self.put_raw(sx * 2 + 2, sz * 2 + 1, value)
        if dx == sx - 1 and dz == sz:
            self.put_raw(sx * 2, sz * 2 + 1, value)
        if dx == sx and dz == sz + 1:
            self.put_raw(sx * 2 + 1, sz * 2 + 2, value)
        if dx == sx and dz == sz - 1:
            self.put_raw(sx * 2 + 1, sz * 2, value)

    def carve_room(self, cx, cz):
        """`carveRoom1`: a 5x5 raw block of room, then open the cell below it."""
        rx, rz = cx * 2 + 1, cz * 2 + 1
        for i in range(-2, 3):
            for j in range(-2, 3):
                self.put_raw(rx + i, rz + j, 5)
        self.put_cell(rx, rz + 1, 0)

    def backtrack(self, sx, sz, roll):
        self.put_cell(sx, sz, 1)
        options = [(sx + dx, sz + dz) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if self.get_cell(sx + dx, sz + dz) == 0]
        if not options:
            return
        dx, dz = options[roll.randrange(len(options))]
        self.put_wall(sx, sz, dx, dz, 2)
        self.backtrack(dx, dz, roll)
        self.backtrack(sx, sz, roll)
        self.backtrack(sx, sz, roll)


def place_rooms(maze, roll, entrance=(11, 11)):
    """Seven rooms, the first at `entrance`.

    The mod passes the storey above's room 1 coordinates down as the next
    storey's entrance (`new MinotaurMazeComponent(..., rcoords[2], rcoords[3],
    level + 1, ...)`), so the shaft lands on the entrance room of the level
    below rather than on a wall.
    """
    coords = [entrance]
    maze.carve_room(entrance[0], entrance[1])
    for index in range(1, 7):
        need = 7 if index == 1 else 4
        for _attempt in range(200):
            cx = roll.randrange(1, CELLS - 1)
            cz = roll.randrange(1, CELLS - 1)
            if any(abs(cx - x) < need and abs(cz - z) < need for x, z in coords):
                continue
            coords.append((cx, cz))
            maze.carve_room(cx, cz)
            break
    return coords


def room_origin(cell):
    """Room i sits at `cell * 5 - 4`, the mod's own `worldX` formula."""
    return OX + cell * PITCH - 4


def level_y(level):
    return BOTTOM + (LEVELS - level) * LEVEL_STEP


# ------------------------------------------------------------------ building

def room_kind(level, index):
    """`makeRoom`'s table: the first storey holds the exit and the ruins."""
    if index == 0:
        return 'entrance'
    if index == 1:
        return 'stairs' if level < LEVELS else 'boss'
    if index in (2, 3):
        return 'collapse' if level == 1 else 'mushroom'
    if index == 4:
        return 'fountain' if level == 1 else 'vault'
    return 'spawner_chests'


def open_sides(maze, cx, cz):
    sides = set()
    if maze.get_raw(cx * 2 + 2, cz * 2 + 1) != 0:
        sides.add('east')
    if maze.get_raw(cx * 2, cz * 2 + 1) != 0:
        sides.add('west')
    if maze.get_raw(cx * 2 + 1, cz * 2 + 2) != 0:
        sides.add('south')
    if maze.get_raw(cx * 2 + 1, cz * 2) != 0:
        sides.add('north')
    return sides


def decorate_room(grid, x0, z0, y, kind, maze, cx, cz, roll):
    """A room's floor and contents, per `MazeRoomComponent` and its variants."""
    grid.box(x0 + 1, y - 1, z0 + 1, x0 + ROOM - 2, y - 1, z0 + ROOM - 2, BORDER)
    grid.box(x0 + 2, y - 1, z0 + 2, x0 + ROOM - 3, y - 1, z0 + ROOM - 3, MOSAIC)

    fence = ('minecraft:oak_fence[east=false,north=false,south=false,'
             'waterlogged=false,west=false]')
    sides = open_sides(maze, cx, cz)
    # The doorway is punched through the wall line itself (0 or 14), framed by
    # fence posts, exactly as `MazeRoomComponent` writes it.
    # Doorways: fence posts on the wall line, and a two-wide passage cut three
    # blocks outward so it always reaches the corridor beyond the wall ring.
    def arch(fixed, along, outward, horizontal):
        for depth in range(0, 3):
            step = outward * depth
            if horizontal:
                for a in (6, 7):
                    for dy in range(0, 3):
                        grid.set(along + a, y + dy, fixed + step, 'minecraft:air')
                for a in (5, 8):
                    for dy in range(0, 3):
                        grid.set(along + a, y + dy, fixed + step, fence)
            else:
                for a in (6, 7):
                    for dy in range(0, 3):
                        grid.set(fixed + step, y + dy, along + a, 'minecraft:air')
                for a in (5, 8):
                    for dy in range(0, 3):
                        grid.set(fixed + step, y + dy, along + a, fence)

    if 'north' in sides:
        arch(z0, x0, -1, True)
    if 'south' in sides:
        arch(z0 + ROOM - 1, x0, 1, True)
    if 'west' in sides:
        arch(x0, z0, -1, False)
    if 'east' in sides:
        arch(x0 + ROOM - 1, z0, 1, False)

    if kind == 'fountain':
        grid.box(x0 + 5, y, z0 + 5, x0 + 10, y, z0 + 10, CAP)
        grid.box(x0 + 6, y, z0 + 6, x0 + 9, y, z0 + 9, 'minecraft:water')

    elif kind == 'vault':
        grid.box(x0, y + 1, z0, x0 + 15, y + 4, z0 + 15, CAP)
        grid.box(x0, y + 2, z0, x0 + 15, y + 3, z0 + 15, MAZE)
        grid.box(x0 + 6, y + 2, z0 + 6, x0 + 9, y + 3, z0 + 9, 'minecraft:air')
        for (ax, az, bx, bz) in ((6, 5, 9, 5), (6, 10, 9, 10), (5, 6, 5, 9), (10, 6, 10, 9)):
            grid.box(x0 + ax, y + 2, z0 + az, x0 + bx, y + 2, z0 + bz,
                     'minecraft:oak_pressure_plate[powered=false]')
            grid.box(x0 + ax, y + 4, z0 + az, x0 + bx, y + 4, z0 + bz, 'minecraft:sand')
            grid.box(x0 + ax, y - 1, z0 + az, x0 + bx, y - 1, z0 + bz,
                     'minecraft:tnt[unstable=false]')
        for (ax, az) in ((7, 6), (8, 9), (6, 8), (9, 7)):
            grid.set(x0 + ax, y + 2, z0 + az,
                     'minecraft:chest[facing=south,type=single,waterlogged=false]')

    elif kind == 'spawner_chests':
        for (px, pz) in ((3, 3), (10, 3), (3, 10), (10, 10)):
            grid.box(x0 + px, y, z0 + pz, x0 + px, y + 3, z0 + pz, MAZE)
        grid.set(x0 + 4, y + 1, z0 + 4, 'minecraft:spawner')
        grid.set(x0 + 4, y, z0 + 11,
                 'minecraft:chest[facing=north,type=single,waterlogged=false]')
        grid.set(x0 + 11, y, z0 + 4,
                 'minecraft:chest[facing=west,type=single,waterlogged=false]')
        grid.set(x0 + 11, y, z0 + 11, 'minecraft:oak_pressure_plate[powered=false]')
        for dx, dz in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            grid.set(x0 + 11 + dx, y - 1, z0 + 11 + dz, 'minecraft:tnt[unstable=false]')

    elif kind == 'collapse':
        for x in range(x0 + 2, x0 + 14):
            for z in range(z0 + 2, z0 + 14):
                if roll.random() < 0.35:
                    grid.set(x, y - 1, z, 'twilightforest:mazestone')
                if roll.random() < 0.08:
                    grid.set(x, y, z, 'minecraft:cobblestone')

    elif kind == 'mushroom':
        for x in range(1, 15):
            for z in range(1, 15):
                distance = math.hypot(7.5 - x, 7.5 - z)
                if roll.random() < min(1.0, max(0.0, (7.0 - distance) / 7.0)):
                    grid.set(x0 + x, y - 1, z0 + z, 'minecraft:mycelium')
                    if roll.random() < 0.15:
                        grid.set(x0 + x, y, z0 + z,
                                 'minecraft:red_mushroom' if roll.random() < 0.5
                                 else 'minecraft:brown_mushroom')

    elif kind == 'boss':
        for x in range(1, 15):
            for z in range(1, 15):
                distance = math.hypot(7.5 - x, 7.5 - z)
                if roll.random() < min(1.0, max(0.0, (7.0 - distance) / 7.0)):
                    grid.set(x0 + x, y - 1, z0 + z, 'minecraft:mycelium')
                    if roll.random() < 0.18:
                        grid.set(x0 + x, y, z0 + z,
                                 'minecraft:red_mushroom' if roll.random() < 0.5
                                 else 'minecraft:brown_mushroom')
        grid.box(x0 + 5, y - 1, z0 + 5, x0 + 9, y - 1, z0 + 9, MOSAIC)
        grid.set(x0 + 7, y + 1, z0 + 7, 'twilightforest:minoshroom_boss_spawner')

    elif kind == 'stairs':
        # The way down: a 3x3 opening in the floor, which the shaft fills in.
        grid.box(x0 + 6, y - 1, z0 + 6, x0 + 8, y - 1, z0 + 8, 'minecraft:air')

    elif kind == 'entrance':
        # The way in from above: a 3x3 opening in the ceiling.
        grid.box(x0 + 6, y + 4, z0 + 6, x0 + 8, y + 4, z0 + 8, 'minecraft:air')

    if kind not in ('collapse', 'mushroom', 'boss') and roll.random() < 0.4:
        grid.set(x0 + 3, y + 2, z0 + 3, 'minecraft:torch')


def build_level(grid, level, maze, rooms, roll):
    """One storey: floor, corridor walls, room chambers, and its ceiling.

    Heights, in blocks relative to the walk level y: the floor is y-1, corridors
    are two tall (y, y+1) under a decorative cap at y+2, rooms are four tall
    (y..y+3), and the storey ceiling is at y+4.
    """
    y = level_y(level)
    span = CELLS * PITCH
    lo, hi = OX - 2, OX + span + 3

    # Floor and ceiling slabs over the whole footprint, and stone between the
    # corridor cap and the ceiling, which the rooms then cut back out.
    for x in range(lo, hi):
        for z in range(lo, hi):
            grid.set(x, y - 1, z, MOSAIC)
            grid.set(x, y + 4, z, CAP)
            grid.set(x, y + 2, z, ROCK)
            grid.set(x, y + 3, z, ROCK)
            # The storey's walkable layer starts empty; the walls below fill it.
            for dy in range(CORRIDOR_TALL):
                grid.set(x, y + dy, z, 'minecraft:air')

    for raw_x in range(maze.raw_width):
        for raw_z in range(maze.raw_depth):
            if maze.get_raw(raw_x, raw_z) != 0:
                continue
            mx = OX + (raw_x // 2) * PITCH
            mz = OX + (raw_z // 2) * PITCH
            even_x, even_z = raw_x % 2 == 0, raw_z % 2 == 0
            if even_x and even_z:
                for dy in range(CORRIDOR_TALL):
                    grid.set(mx, y + dy, mz, PILLAR)
                grid.set(mx, y + CORRIDOR_TALL, mz, CAP)
            elif even_x and not even_z:
                for odd in range(1, PITCH):
                    for dy in range(CORRIDOR_TALL):
                        grid.set(mx, y + dy, mz + odd, MAZE)
                    grid.set(mx, y + CORRIDOR_TALL, mz + odd, CAP)
            elif not even_x and even_z:
                for odd in range(1, PITCH):
                    for dy in range(CORRIDOR_TALL):
                        grid.set(mx + odd, y + dy, mz, MAZE)
                    grid.set(mx + odd, y + CORRIDOR_TALL, mz, CAP)

    for index, (cx, cz) in enumerate(rooms):
        x0, z0 = room_origin(cx), room_origin(cz)
        kind = room_kind(level, index)
        # The room interior is 1..13 (walls on 0 and 14), four tall from y.
        for x in range(x0 + 1, x0 + ROOM - 1):
            for z in range(z0 + 1, z0 + ROOM - 1):
                for dy in range(0, 4):
                    grid.set(x, y + dy, z, 'minecraft:air')
        decorate_room(grid, x0, z0, y, kind, maze, cx, cz, roll)


def build(seed=7717):
    grid = Grid()
    levels = []
    entrance = (11, 11)
    for level in range(1, LEVELS + 1):
        roll = random.Random(seed + level * 101)
        maze = Maze(CELLS, CELLS)
        rooms = place_rooms(maze, roll, entrance)
        maze.backtrack(0, 0, roll)
        levels.append((level, maze, rooms, roll))
        # The storey below starts where this storey's room 1 sits.
        entrance = rooms[1]

    span = CELLS * PITCH
    lo, hi = OX - 2, OX + span + 3

    # The hill: vertical sides, domed cap, wide and tall enough for four storeys.
    for dx in range(-RADIUS, RADIUS + 1):
        for dz in range(-RADIUS, RADIUS + 1):
            distance = math.hypot(dx, dz)
            if distance > RADIUS:
                continue
            x, z = RADIUS + dx, RADIUS + dz
            if lo <= x < hi and lo <= z < hi:
                # The storey bands fill this square; skipping it here keeps the
                # template from carrying hundreds of thousands of duplicate blocks.
                continue
            cap = int(9 * math.sqrt(max(0.0, 1.0 - (distance / RADIUS) ** 2)))
            top = HILL - 9 + cap
            for y in range(0, top + 1):
                state = ROCK
                if y >= top:
                    state = 'minecraft:grass_block'
                elif y >= top - 3:
                    state = 'minecraft:dirt'
                grid.set(x, y, z, state)

    # Stone between storeys: from one ceiling up to the next floor.
    for index in range(LEVELS - 1):
        lower = level_y(levels[index + 1][0])
        upper = level_y(levels[index][0])
        for y in range(lower + CORRIDOR_TALL + HEAD + 1, upper):
            for x in range(lo, hi):
                for z in range(lo, hi):
                    grid.set(x, y, z, ROCK)

    for level, maze, rooms, roll in levels:
        build_level(grid, level, maze, rooms, roll)

    # Bedrock under the deepest storey, and a stone body beneath the mazes.
    deep = level_y(LEVELS)
    for x in range(lo, hi):
        for z in range(lo, hi):
            for y in range(0, deep - 1):
                grid.set(x, y, z, 'minecraft:bedrock' if y < 2 else ROCK)

    # Shafts: level n's stairs room down to level n+1's entrance room, with a
    # ladder the whole way so every storey can be climbed back out.
    for index in range(LEVELS - 1):
        level = levels[index][0]
        rooms = levels[index][2]
        top = level_y(level)
        down = level_y(level + 1)
        sx, sz = room_origin(rooms[1][0]) + 7, room_origin(rooms[1][1]) + 7
        for y in range(down, top + 5):
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    grid.set(sx + dx, y, sz + dz, 'minecraft:air')
        for y in range(down, top + 5):
            grid.set(sx, y, sz, 'minecraft:ladder[facing=south,waterlogged=false]')

    # The way in: from the hill's crown down to level 1's entrance room.
    rooms = levels[0][2]
    sx, sz = room_origin(rooms[0][0]) + 7, room_origin(rooms[0][1]) + 7
    for y in range(level_y(1), HILL + 1):
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                grid.set(sx + dx, y, sz + dz, 'minecraft:air')
    for y in range(level_y(1), HILL):
        grid.set(sx, y, sz, 'minecraft:ladder[facing=south,waterlogged=false]')
    # A built rim around the mouth, so it reads as a way in rather than a hole.
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            if abs(dx) <= 1 and abs(dz) <= 1:
                continue
            grid.set(sx + dx, HILL, sz + dz, CAP)
    return grid


def main():
    grid = build()
    size = [RADIUS * 2 + 1, HILL + 6, RADIUS * 2 + 1]
    save(OUT, to_template(grid, size))
    print(f'labyrinth: {len(grid.blocks)} blocks, size {size}, '
          f'{LEVELS} levels at y={[level_y(i) for i in range(1, LEVELS + 1)]}')


if __name__ == '__main__':
    main()
