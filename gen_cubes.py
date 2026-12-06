"""Writes src/cubes.rs: every entity model's boxes, decoded from bytecode.

Each entry is one box of the model in the mod's own units (texels, 16 a block,
y down from a pivot 24 texels above the feet) plus the sheet offset the box's six
faces are cut from. `render.rs` converts that to the renderer's space and lays
out the vanilla box UV.

A model that yields fewer than six boxes is a partial one — a subclass that only
added a hat or a cloak on top of a vanilla body — so it is left out and drawn
with the standard humanoid cage instead.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from read_model import decompile, parse  # noqa: E402

MAP = os.path.join(ROOT, 'entity_textures.json')
TEXTURES = os.path.join(ROOT, 'assets/twilightforest/textures/entity')


def png_size(path):
    import struct
    data = open(path, 'rb').read(24)
    return struct.unpack('>II', data[16:24])
OUT = os.path.join(ROOT, 'src/cubes.rs')


# The vanilla humanoid boxes, pose folded in, in the mod's units. A model that
# extends HumanoidModel only declares what it changes, so these fill the rest.
HUMANOID = [
    ('head', 0, 0, -4, -8, -4, 8, 8, 8),
    ('body', 16, 16, -4, 0, -2, 8, 12, 4),
    ('right_arm', 40, 16, -8, 0, -2, 4, 12, 4),
    ('left_arm', 32, 48, 4, 0, -2, 4, 12, 4),
    ('right_leg', 0, 16, -4, 12, -2, 4, 12, 4),
    ('left_leg', 16, 48, 2, 12, -2, 4, 12, 4),
]

# Models whose body is drawn by a parent class this package also ships.
INHERIT = {'TFGhastModel', 'HostileWolfModel', 'UnstableIceCoreModel', 'TFGhastRenderState'}


def sprite_of(texture):
    """The sprite id a renderer's texture string names.

    `textures/entity/zombie/zombie` is vanilla's own sheet, so it keeps the
    `minecraft` namespace; anything else is this mod's `entity/` folder.
    """
    if texture.startswith('textures/'):
        return 'minecraft:' + texture[len('textures/'):]
    return 'twilightforest:entity/' + texture.split('/')[-1]


def parent_of(model):
    """The vanilla (or mod) model class `model` extends, if any."""
    import re as _re
    try:
        text = decompile(model)
    except Exception:
        return None
    for line in text.splitlines():
        if ' class ' in line or line.startswith('public class'):
            found = _re.search(r'extends\s+([\w.]+?)(?:<|\s|$)', line)
            return found.group(1).split('.')[-1] if found else None
    return None


HUMANOID_FULL = [
    {'part': name, 'u': u, 'v': v, 'box': [x, y, z], 'size': [w, h, d],
     'pose': [0.0, 0.0, 0.0]}
    for (name, u, v, x, y, z, w, h, d) in HUMANOID
]


def box(part, u, v, x, y, z, w, h, d):
    return {'part': part, 'u': u, 'v': v, 'box': [x, y, z],
            'size': [w, h, d], 'pose': [0.0, 0.0, 0.0]}


# Vanilla models a renderer may name, in this engine's units. Their classes live
# in the game, not the mod, so their boxes are written out here.
VANILLA_MODELS = {
    'ZombieModel': None,          # filled below: the humanoid cage
    'AbstractZombieModel': None,
    'SlimeModel': [
        box('outer', 0, 0, -4, -4, -4, 8, 8, 8),
        box('inner', 0, 16, -3, -3, -3, 6, 6, 6),
    ],
    # The vanilla wolf, which HostileWolfModel borrows by `getChild` alone.
    'WolfModel': [
        box('head', 0, 0, -3, 10, -9, 6, 6, 4),
        box('body', 18, 14, -3, 12, -1, 6, 9, 6),
        box('leg0', 0, 18, -3, 16, 5, 2, 8, 2),
        box('leg1', 0, 18, 1, 16, 5, 2, 8, 2),
        box('leg2', 0, 18, -3, 16, -5, 2, 8, 2),
        box('leg3', 0, 18, 1, 16, -5, 2, 8, 2),
        box('tail', 9, 18, -1, 12, 7, 2, 8, 2),
    ],
    'SilverfishModel': [
        box(f'body{i}', 0, 0, -2, -3 + i, -2, 4, 6, 4) for i in range(7)
    ],
}


# Models that borrow their mesh from another class outright: they only call
# getChild, so the boxes must come from the class that builds them.
MODEL_ALIAS = {'HostileWolfModel': 'WolfModel'}


def with_parent(model, boxes, depth=0):
    if depth > 4:
        return boxes
    model = MODEL_ALIAS.get(model, model)
    if model in VANILLA_MODELS:
        return (VANILLA_MODELS[model] or list(HUMANOID_FULL)) + boxes
    if not boxes:
        parent = parent_of(model)
        if parent:
            got = with_parent(parent, [], depth + 1)
            if got:
                return got
    return _with_parent_body(model, boxes)


def _with_parent_body(model, boxes):
    """Fills in whatever a Subclass left to its parent."""
    parent = parent_of(model)
    if not boxes and parent in ('AbstractZombieModel', 'HumanoidRenderState', None):
        return list(HUMANOID_FULL)
    if parent == 'HumanoidModel':
        have = {c['part'] for c in boxes}
        fill = [{'part': name, 'u': u, 'v': v, 'box': [x, y, z],
                 'size': [w, h, d], 'pose': [0.0, 0.0, 0.0]}
                for (name, u, v, x, y, z, w, h, d) in HUMANOID if name not in have]
        return fill + boxes
    if parent in INHERIT:
        try:
            inherited = [c for c in parse(decompile(parent)) if c["box"] and c["size"]]
            return inherited + boxes
        except Exception:
            return boxes
    return boxes


def main():
    mapping = json.load(open(MAP))
    entries = []
    skipped = []

    for entity, info in sorted(mapping.items()):
        model = info.get('model')
        if not model:
            skipped.append((entity, 'no model class'))
            continue
        if model in VANILLA_MODELS:
            # The renderer names a vanilla class: its boxes live in the game,
            # so there is nothing to decompile here.
            boxes = with_parent(model, [])
        else:
            try:
                cubes = parse(decompile(model))
            except Exception as error:  # a class javap could not read
                skipped.append((entity, str(error)[:40]))
                continue
            boxes = with_parent(model, [c for c in cubes if c['box'] and c['size']])
        if not boxes:
            skipped.append((entity, 'no boxes even with the parent'))
            continue
        if len(boxes) < 2 and len(boxes) < 4:
            skipped.append((entity, f'only {len(boxes)} boxes'))
            continue
        entries.append((entity, boxes))

    lines = [
        '// Generated by gen_cubes.py; do not edit by hand.',
        '',
        '/// A mob: its sheet, the sheet size in texels, and its boxes.',
        'pub struct Mob {',
        '    pub name: &\'static str,',
        '    pub texture: &\'static str,',
        '    pub width: f32,',
        '    pub height: f32,',
        '    pub cubes: &\'static [Cube],',
        '}',
        '',
        '/// One box: sheet offset, origin and size, all in texels.',
        'pub struct Cube {',
        '    pub u: f32,',
        '    pub v: f32,',
        '    pub x: f32,',
        '    pub y: f32,',
        '    pub z: f32,',
        '    pub w: f32,',
        '    pub h: f32,',
        '    pub d: f32,',
        '}',
        '',
    ]

    for index, (entity, boxes) in enumerate(entries):
        lines.append(f'static MODEL_{index}: &[Cube] = &[')
        for cube in boxes:
            pose = cube['pose'] or [0.0, 0.0, 0.0]
            bx, by, bz = cube['box']
            sx, sy, sz = cube['size']
            # The pose moves the whole part; folding it in gives the box its
            # place as if every part hung off the root.
            lines.append(
                f'    Cube {{ u: {float(cube["u"]):.1f}, v: {float(cube["v"]):.1f}, '
                f'x: {pose[0] + bx:.1f}, y: {pose[1] + by:.1f}, z: {pose[2] + bz:.1f}, '
                f'w: {sx:.1f}, h: {sy:.1f}, d: {sz:.1f} }},'
            )
        lines.append('];')
        lines.append('')

    lines.append('/// Every model that could be decoded, with the sheet it wears.')
    lines.append('pub static MOBS: &[Mob] = &[')
    for index, (entity, _) in enumerate(entries):
        raw = mapping[entity]['texture']
        sprite = sprite_of(raw)
        if raw.startswith('textures/'):
            width, height = 64.0, 64.0   # vanilla sheets are 64x64 or smaller
        else:
            sheet_path = os.path.join(TEXTURES, raw.split('/')[-1] + '.png')
            if not os.path.exists(sheet_path):
                continue
            width, height = png_size(sheet_path)
        lines.append(
            f'    Mob {{ name: "{entity}", texture: "{sprite}", '
            f'width: {float(width):.1f}, height: {float(height):.1f}, cubes: MODEL_{index} }},'
        )
    lines.append('];')
    lines.append('')

    with open(OUT, 'w') as handle:
        handle.write('\n'.join(lines))

    print(f'models: {len(entries)}')
    for entity, boxes in entries:
        print(f'  {entity:22} {len(boxes):3} boxes')
    print(f'skipped: {len(skipped)}')


if __name__ == '__main__':
    main()
