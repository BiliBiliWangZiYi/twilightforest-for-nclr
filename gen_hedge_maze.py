"""Bakes the hedge maze with the mod's own maze algorithm.

`TFMaze` is a cell-and-wall grid: cells on odd raw coordinates, walls on even
ones, walked by a recursive backtracker. `HedgeMazeComponent` carves five 3x3
rooms first, then runs the backtracker from the origin, retrying until every
cell is visited, adds four exits, and copies the grid into the world.

The numbers are the mod's: 16 cells a side, corridor 2, wall 1, walls 3 tall,
roots 3 deep, 5 rooms, and a 50x50 footprint. Copying the algorithm rather than
improvising a maze keeps the topology, which is what the entrances and the room
placement depend on.
"""
import os
import random

from nbtlib import Grid, save, to_template

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'data/twilightforest/structure/hedge_maze.nbt')

CELLS = 16
RAW = CELLS * 2 + 1
EVEN_BIAS = 1          # wall thickness
ODD_BIAS = 2           # corridor thickness
PITCH = EVEN_BIAS + ODD_BIAS
TALL = 3
ROOTS = 3
ROOM = 5
DOOR = 6
FLOOR = 1              # walk level; the grass is layer 0, on the ground
OOB = -999999


class Maze:
    def __init__(self, width, depth):
        self.width = width
        self.depth = depth
        self.raw_width = width * 2 + 1
        self.raw_depth = depth * 2 + 1
        self.storage = [0] * (self.raw_width * self.raw_depth)

    # -- raw access
    def get_raw(self, x, z):
        if x < 0 or x >= self.raw_width or z < 0 or z >= self.raw_depth:
            return OOB
        return self.storage[z * self.raw_width + x]

    def put_raw(self, x, z, value):
        if 0 <= x < self.raw_width and 0 <= z < self.raw_depth:
            self.storage[z * self.raw_width + x] = value

    # -- cell access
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

    def all_cells_non_zero(self):
        return all(self.get_cell(x, z) != 0
                   for x in range(self.width) for z in range(self.depth))

    def reset(self):
        for i in range(len(self.storage)):
            self.storage[i] = 0

    def carve_room(self, cx, cz):
        rx, rz = cx * 2 + 1, cz * 2 + 1
        for i in range(-2, 3):
            for j in range(-2, 3):
                self.put_raw(rx + i, rz + j, ROOM)
        # The mod zeroes the cell just south of the room so the maze can reach it.
        self.put_cell(rx, rz + 1, 0)

    def backtrack(self, sx, sz, roll):
        self.put_cell(sx, sz, 1)
        options = []
        if self.get_cell(sx + 1, sz) == 0:
            options.append((sx + 1, sz))
        if self.get_cell(sx - 1, sz) == 0:
            options.append((sx - 1, sz))
        if self.get_cell(sx, sz + 1) == 0:
            options.append((sx, sz + 1))
        if self.get_cell(sx, sz - 1) == 0:
            options.append((sx, sz - 1))
        if not options:
            return
        dx, dz = options[roll.randrange(len(options))]
        self.put_wall(sx, sz, dx, dz, 2)
        self.backtrack(dx, dz, roll)
        self.backtrack(sx, sz, roll)
        self.backtrack(sx, sz, roll)

    def add_exits(self):
        hx = self.raw_width // 2 + 1
        hz = self.raw_depth // 2 + 1
        self.put_raw(hx, 0, ROOM)
        self.put_raw(hx, self.raw_depth - 1, ROOM)
        self.put_raw(0, hz, ROOM)
        self.put_raw(self.raw_width - 1, hz, ROOM)


def build(seed=1997):
    roll = random.Random(seed)
    maze = Maze(CELLS, CELLS)
    rooms = []
    # The mod retries until the maze covers every cell, because a room can
    # swallow the origin and strand it.
    for _ in range(200):
        maze.reset()
        rooms = []
        for _ in range(CELLS // 3):
            for _attempt in range(50):
                cx = roll.randrange(1, CELLS - 1)
                cz = roll.randrange(1, CELLS - 1)
                if (cx, cz) == (1, 1):
                    continue
                if any(abs(cx - rx) < 3 and abs(cz - rz) < 3 for rx, rz, *_ in rooms):
                    continue
                rooms.append((cx, cz))
                maze.carve_room(cx, cz)
                break
        maze.backtrack(0, 0, roll)
        if maze.all_cells_non_zero():
            break

    maze.add_exits()
    grid = Grid()

    # Ground under the whole footprint: cells * pitch, plus the corner cell.
    # Layer 0 is the grass, so the maze rests on whatever it is placed on.
    span = CELLS * PITCH + 1
    for x in range(span + 2):
        for z in range(span + 2):
            grid.set(x, FLOOR - 1, z, 'minecraft:grass_block')

    def wall(x, y, z):
        if grid.get(x, y, z) is None or y >= FLOOR:
            grid.set(x, y, z, 'twilightforest:hedge')

    for x in range(maze.raw_width):
        for z in range(maze.raw_depth):
            value = maze.get_raw(x, z)
            if value == 0:
                mx = 1 + (x // 2) * PITCH
                mz = 1 + (z // 2) * PITCH
                even_x, even_z = x % 2 == 0, z % 2 == 0
                if even_x and even_z:
                    for y in range(FLOOR, FLOOR + TALL):
                        wall(mx, y, mz)

                elif even_x and not even_z:
                    for odd in range(1, ODD_BIAS + 1):
                        for y in range(FLOOR, FLOOR + TALL):
                            wall(mx, y, mz + odd)

                elif not even_x and even_z:
                    for odd in range(1, ODD_BIAS + 1):
                        for y in range(FLOOR, FLOOR + TALL):
                            wall(mx + odd, y, mz)

            elif value == DOOR:
                # A door is a gap punched through the hedge.
                mx = 1 + (x // 2) * PITCH
                mz = 1 + (z // 2) * PITCH
                if x % 2 == 0:
                    for odd in range(1, ODD_BIAS + 1):
                        for y in range(FLOOR, FLOOR + TALL):
                            grid.set(mx, y, mz + odd, 'minecraft:air')
                else:
                    for odd in range(1, ODD_BIAS + 1):
                        for y in range(FLOOR, FLOOR + TALL):
                            grid.set(mx + odd, y, mz, 'minecraft:air')

    # Four lit pumpkins marking the ways in.
    for x, z, facing in ((0, 24, 'east'), (0, 29, 'east'), (50, 24, 'west'),
                         (50, 29, 'west'), (24, 0, 'south'), (29, 0, 'south'),
                         (24, 50, 'north'), (29, 50, 'north')):
        grid.set(x, FLOOR, z, f'minecraft:jack_o_lantern[facing={facing}]')

    # A firefly, a spawner and a loot chest in each room. The blocks were
    # already here; the NBT makes the chest hold loot and sets the spawner's
    # mob instead of leaving the default (a pig) and an empty container.
    for index, (cx, cz) in enumerate(rooms):
        bx, bz = cx * 3 + 3, cz * 3 + 3
        grid.set(bx, FLOOR, bz, 'twilightforest:firefly')
        # The maze has themed rooms; alternate the hostile mob so the rooms
        # are not all identical, as the Java generator does with its spawners.
        mob = ['twilightforest:redcap', 'twilightforest:swarm_spider',
               'twilightforest:zombie_beetle'][index % 3]
        grid.add(bx + 1, FLOOR, bz + 1, 'minecraft:spawner', {
            'id': 'minecraft:mob_spawner',
            'SpawnData': {'entity': {'id': mob}},
            'SpawnPotentials': [],
            'Delay': 0,
            'MinSpawnDelay': 200,
            'MaxSpawnDelay': 800,
            'SpawnCount': 4,
            'MaxNearbyEntities': 6,
            'RequiredPlayerRange': 16,
            'SpawnRange': 4,
        })
        grid.add(bx - 1, FLOOR, bz - 1,
                 'minecraft:chest[facing=north,type=single,waterlogged=false]', {
            'id': 'minecraft:chest',
            'LootTable': 'twilightforest:chests/hedge_maze',
            'LootTableSeed': 0,
        })
    return grid


def main():
    grid = build()
    # The floor reaches two blocks past the last cell, so the box must too.
    size = [CELLS * PITCH + 3, FLOOR + TALL + 2, CELLS * PITCH + 3]
    save(OUT, to_template(grid, size))
    print(f'hedge_maze: {len(grid.blocks)} blocks, size {size}, cells {CELLS}x{CELLS}')


if __name__ == '__main__':
    main()
