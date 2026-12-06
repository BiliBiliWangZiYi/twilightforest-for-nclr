"""Renders a baked template's top-down map, for eyeballing the layout.

Each column is coloured by its highest block, so a hedge reads as green, a wall
as grey, a terrace as stone, and a hole as dark. Not a texture render — just
enough to see whether the pieces line up.
"""
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nbtlib import load, state_of

COLOURS = {
    'hinge': (40, 90, 40),
    'hedge': (52, 120, 52),
    'stone_brick': (128, 128, 128),
    'mazestone': (150, 145, 130),
    'cobble': (110, 110, 110),
    'grass': (90, 150, 70),
    'dirt': (110, 80, 50),
    'water': (60, 90, 180),
    'air': (0, 0, 0),
    'ice': (170, 220, 240),
    'snow': (240, 245, 250),
    'wood': (120, 90, 55),
    'log': (100, 75, 45),
    'leaves': (60, 110, 50),
    'brick': (150, 90, 80),
    'spawner': (200, 40, 200),
}


def colour_of(state):
    name = state.split('[')[0]
    for key, colour in COLOURS.items():
        if key in name:
            return colour
    return (80, 80, 80)


def render(path, out, scale=2, layer=None):
    root = load(path)
    size = root['size']
    palette = root.get('palette', [])
    grid = {}
    for block in root.get('blocks', []):
        x, y, z = block['pos']
        state = state_of(palette[block.get('state', 0)]) if palette else 'minecraft:air'
        key = (x, z)
        if key not in grid or grid[key][0] < y:
            grid[key] = (y, state)

    image = Image.new('RGB', (size[0], size[2]), (0, 0, 0))
    pixels = image.load()
    if layer is not None:
        # A horizontal slice, so interiors are visible under a solid ceiling.
        cut = {}
        for block in root.get('blocks', []):
            x, y, z = block['pos']
            if y == layer:
                cut[(x, z)] = (y, state_of(palette[block.get('state', 0)])
                               if palette else 'minecraft:air')
        grid = cut
    for (x, z), (y, state) in grid.items():
        if 0 <= x < size[0] and 0 <= z < size[2]:
            shade = 0.55 + 0.45 * (y / max(1, size[1]))
            base = colour_of(state)
            pixels[x, z] = tuple(int(c * shade) for c in base)
    if scale != 1:
        image = image.resize((size[0] * scale, size[2] * scale), Image.NEAREST)
    image.save(out)
    print(f'{os.path.basename(path)} -> {out} ({size[0]}x{size[2]}, {len(grid)} columns)')


if __name__ == '__main__':
    render(sys.argv[1], sys.argv[2],
           int(sys.argv[3]) if len(sys.argv) > 3 else 2,
           int(sys.argv[4]) if len(sys.argv) > 4 else None)
