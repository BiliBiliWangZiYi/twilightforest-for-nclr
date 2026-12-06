"""Renders a vertical slice of a baked template, to check heights and seams.

Top-down hides floating pieces and gaps under walls; a slice along one axis
shows whether walls stand on the ground, how tall they are, and whether the
pieces meet each other.
"""
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nbtlib import load, state_of

COLOURS = {
    'air': (0, 0, 0),
    'hedge': (52, 120, 52),
    'grass': (90, 150, 70),
    'dirt': (110, 80, 50),
    'stone_brick': (128, 128, 128),
    'mazestone': (150, 145, 130),
    'cobble': (110, 110, 110),
    'water': (60, 90, 180),
    'ice': (170, 220, 240),
    'snow': (240, 245, 250),
    'wood': (120, 90, 55),
    'log': (100, 75, 45),
    'leaves': (60, 110, 50),
    'chest': (170, 120, 60),
    'spawner': (200, 40, 200),
    'firefly': (240, 230, 120),
    'pumpkin': (230, 140, 40),
}


def colour(state):
    name = state.split('[')[0]
    for key, value in COLOURS.items():
        if key in name:
            return value
    return (85, 85, 85)


def render(path, out, axis='x', index=None, scale=4):
    root = load(path)
    size = root['size']
    palette = root.get('palette', [])
    blocks = {}
    for block in root.get('blocks', []):
        x, y, z = block['pos']
        state = state_of(palette[block.get('state', 0)]) if palette else 'minecraft:air'
        blocks[(x, y, z)] = state

    if axis == 'x':
        index = size[0] // 2 if index is None else index
        width, height = size[2], size[1]
        pick = lambda u, v: blocks.get((index, v, u))
    else:
        index = size[2] // 2 if index is None else index
        width, height = size[0], size[1]
        pick = lambda u, v: blocks.get((u, v, index))

    image = Image.new('RGB', (width, height), (0, 0, 0))
    pixels = image.load()
    for u in range(width):
        for v in range(height):
            state = pick(u, v)
            if state:
                pixels[u, height - 1 - v] = colour(state)
    if scale != 1:
        image = image.resize((width * scale, height * scale), Image.NEAREST)
    image.save(out)
    print(f'{os.path.basename(path)} slice {axis}={index} -> {out} ({width}x{height})')


if __name__ == '__main__':
    render(sys.argv[1], sys.argv[2],
           sys.argv[3] if len(sys.argv) > 3 else 'x',
           int(sys.argv[4]) if len(sys.argv) > 4 else None,
           int(sys.argv[5]) if len(sys.argv) > 5 else 4)
