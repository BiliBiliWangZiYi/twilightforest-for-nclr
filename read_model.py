"""Extracts a Twilight Forest entity model from a compiled model class.

The mod ships no model data: each `client/model/entity/XxxModel.class` builds its
cubes in bytecode with `CubeListBuilder.texOffs(u, v).addBox(x, y, z, w, h, d)`
and hangs them under a `PartPose`. `javap -c` prints those calls, so the geometry
can be recovered exactly.

Coordinates are the mod's own: texels, 16 to a block, y pointing down from a
pivot 24 texels above the feet. `render.rs` converts to the renderer's space.

Usage:
    python3 read_model.py LichModel
    python3 read_model.py --json LichModel
"""
import json
import os
import re
import subprocess
import sys

JAR = '/Users/tiaolou/1/twilightforest-fabric-26.2.0-4.10.845.jar'
WORK = '/tmp/tfclass'

# One instruction line: `   59: bipush        32`.
INSTR = re.compile(r'^\s*\d+:\s+(\S+)(?:\s+(.*))?$')
# Integer pushes.
INT_PUSH = re.compile(r'^(?:iconst_(-?\d+)|bipush|sipush)$')
FLOAT_CONST = {'fconst_0': 0.0, 'fconst_1': 1.0, 'fconst_2': 2.0}


def decompile(model):
    entry = f'twilightforest/client/model/entity/{model}.class'
    path = os.path.join(WORK, entry)
    if not os.path.exists(path):
        subprocess.run(['unzip', '-q', '-o', JAR, entry, '-d', WORK], check=True)
    return subprocess.run(['javap', '-p', '-c', entry], cwd=WORK,
                          capture_output=True, text=True).stdout


def values(text):
    """Every pushed constant in order, with int/float distinction kept."""
    out = []
    for raw in text.splitlines():
        match = INSTR.match(raw)
        if not match:
            continue
        op, rest = match.group(1), (match.group(2) or '')

        m = re.match(r'^-?(\d+)$', op)
        if op.startswith('iconst_'):
            val = op.split('_')[1]
            out.append(('i', -1 if val == 'm1' else int(val)))
        elif op in ('bipush', 'sipush'):
            out.append(('i', int(rest.split()[0])))
        elif op in FLOAT_CONST:
            out.append(('f', FLOAT_CONST[op]))
        elif op == 'ldc':
            fm = re.search(r'// float (-?[\d.]+)f', rest)
            if fm:
                out.append(('f', float(fm.group(1))))
    return out


def parse(text):
    """Cubes in declaration order, plus the pose each part was given."""
    cubes = []
    part = None
    pending_int = []
    pending_float = []

    for raw in text.splitlines():
        match = INSTR.match(raw)
        if not match:
            continue
        op, rest = match.group(1), (match.group(2) or '')

        named = re.search(r'// String (\w+)', rest)
        if named:
            part = named.group(1)
            continue

        if op.startswith('iconst_'):
            val = op.split('_')[1]
            pending_int.append(-1 if val == 'm1' else int(val))
        elif op in ('bipush', 'sipush'):
            pending_int.append(int(rest.split()[0]))
        elif op in FLOAT_CONST:
            pending_float.append(FLOAT_CONST[op])
        elif op == 'ldc':
            fm = re.search(r'// float (-?[\d.]+)f', rest)
            if fm:
                pending_float.append(float(fm.group(1)))

        if 'texOffs' in rest:
            u, v = (pending_int[-2], pending_int[-1]) if len(pending_int) >= 2 else (0, 0)
            pending_int = []
            pending_float = []
            cubes.append({'part': part, 'u': u, 'v': v,
                          'box': None, 'size': None, 'pose': None})
        elif 'addBox' in rest and cubes and cubes[-1]['box'] is None:
            # Six box numbers, then possibly a CubeDeformation growth.
            pool = pending_float[-7:] if len(pending_float) >= 7 else pending_float[-6:]
            if len(pool) >= 6:
                box = pool[:6] if len(pool) == 6 else pool[:6]
                cubes[-1]['box'] = box[:3]
                cubes[-1]['size'] = box[3:6]
            pending_float = []
        elif 'PartPose.offset' in rest and cubes and cubes[-1]['pose'] is None:
            if len(pending_float) >= 3:
                cubes[-1]['pose'] = pending_float[-3:]
                pending_float = []
        elif 'addOrReplaceChild' in rest:
            pending_int = []
            pending_float = []

    return cubes


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    model = args[0] if args else 'LichModel'
    cubes = parse(decompile(model))

    if '--json' in sys.argv:
        print(json.dumps(cubes, indent=1))
        return

    print(f'{model}: {len(cubes)} cubes')
    for cube in cubes:
        if not cube['box']:
            continue
        ox, oy, oz = cube['box']
        sx, sy, sz = cube['size']
        pose = cube['pose'] or [0.0, 0.0, 0.0]
        print(f"  {cube['part'] or '?':12} tex({cube['u']:3},{cube['v']:3})  "
              f"box({ox:6.1f},{oy:6.1f},{oz:6.1f})+({sx:.0f},{sy:.0f},{sz:.0f})  "
              f"pose({pose[0]:.1f},{pose[1]:.1f},{pose[2]:.1f})")


if __name__ == '__main__':
    main()
