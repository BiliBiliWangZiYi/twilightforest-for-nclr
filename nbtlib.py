"""Reads and writes Minecraft structure templates (`.nbt`).

A template is a gzip'd NBT compound:

    size     [x, y, z] in blocks
    palette  [{Name, Properties?}, ...]      block states, index-referenced
    blocks   [{pos: [x,y,z], state: i, nbt?}, ...]
    entities [{pos, blockPos, nbt}, ...]     optional

Generation happens on a `Grid` (a sparse dict of position -> block state
string), then `save` turns it into a template. Reading an existing template
back into a Grid lets a generator stamp one into another, which is how the
mod's own pieces combine.
"""
import gzip
import struct

TAG_END, TAG_BYTE, TAG_SHORT, TAG_INT, TAG_LONG = 0, 1, 2, 3, 4
TAG_FLOAT, TAG_DOUBLE, TAG_BYTE_ARRAY, TAG_STRING = 5, 6, 7, 8
TAG_LIST, TAG_COMPOUND, TAG_INT_ARRAY, TAG_LONG_ARRAY = 9, 10, 11, 12


# ---------------------------------------------------------------- reading

class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, count):
        chunk = self.data[self.pos:self.pos + count]
        self.pos += count
        return chunk

    def u1(self):
        return struct.unpack('>B', self.take(1))[0]

    def i1(self):
        return struct.unpack('>b', self.take(1))[0]

    def i2(self):
        return struct.unpack('>h', self.take(2))[0]

    def u2(self):
        return struct.unpack('>H', self.take(2))[0]

    def i4(self):
        return struct.unpack('>i', self.take(4))[0]

    def i8(self):
        return struct.unpack('>q', self.take(8))[0]

    def f4(self):
        return struct.unpack('>f', self.take(4))[0]

    def f8(self):
        return struct.unpack('>d', self.take(8))[0]

    def string(self):
        return self.take(self.u2()).decode('utf-8', 'replace')

    def payload(self, kind):
        if kind == TAG_BYTE:
            return self.i1()
        if kind == TAG_SHORT:
            return self.i2()
        if kind == TAG_INT:
            return self.i4()
        if kind == TAG_LONG:
            return self.i8()
        if kind == TAG_FLOAT:
            return self.f4()
        if kind == TAG_DOUBLE:
            return self.f8()
        if kind == TAG_BYTE_ARRAY:
            return self.take(self.i4())
        if kind == TAG_STRING:
            return self.string()
        if kind == TAG_LIST:
            inner = self.u1()
            count = self.i4()
            return [self.payload(inner) for _ in range(count)]
        if kind == TAG_COMPOUND:
            out = {}
            while True:
                tag = self.u1()
                if tag == TAG_END:
                    return out
                name = self.string()
                out[name] = self.payload(tag)
        if kind == TAG_INT_ARRAY:
            return [self.i4() for _ in range(self.i4())]
        if kind == TAG_LONG_ARRAY:
            return [self.i8() for _ in range(self.i4())]
        raise ValueError(f'unknown tag {kind} at {self.pos}')


def _raw(path):
    """Template bytes, gzip'd or not — the game writes both."""
    import zlib
    data = open(path, 'rb').read()
    if data[:2] == b'\x1f\x8b':
        try:
            return gzip.decompress(data)
        except OSError:
            # A stray trailing byte upsets the gzip module; raw inflate with a
            # gzip window still reads the member.
            return zlib.decompress(data, 16 + zlib.MAX_WBITS)
    return data


def load(path):
    """Returns the template's root compound."""
    reader = Reader(_raw(path))
    if reader.u1() != TAG_COMPOUND:
        raise ValueError('not a compound root')
    reader.string()
    return reader.payload(TAG_COMPOUND)


def state_of(entry):
    """A palette entry as a `minecraft:block[prop=value]` string."""
    name = entry.get('Name', 'minecraft:air')
    props = entry.get('Properties') or {}
    if not props:
        return name
    inner = ','.join(f'{k}={v}' for k, v in sorted(props.items()))
    return f'{name}[{inner}]'


# ---------------------------------------------------------------- writing

def _string(value):
    raw = value.encode('utf-8')
    return struct.pack('>H', len(raw)) + raw


def _payload(value):
    if isinstance(value, bool):
        return TAG_BYTE, struct.pack('>b', 1 if value else 0)
    if isinstance(value, int):
        return TAG_INT, struct.pack('>i', value)
    if isinstance(value, float):
        return TAG_DOUBLE, struct.pack('>d', value)
    if isinstance(value, str):
        return TAG_STRING, _string(value)
    if isinstance(value, (bytes, bytearray)):
        return TAG_BYTE_ARRAY, struct.pack('>i', len(value)) + bytes(value)
    if isinstance(value, list):
        if not value:
            return TAG_LIST, struct.pack('>bI', TAG_BYTE, 0)
        kind, first = _payload(value[0])
        # A list must be homogeneous; an int list written as ints is fine.
        if kind == TAG_INT:
            body = b''.join(struct.pack('>i', int(v)) for v in value)
            return TAG_LIST, struct.pack('>bI', TAG_INT, len(value)) + body
        # Join once: an incremental `+=` over a list of a million blocks is
        # quadratic and will hang a big template.
        parts = [first]
        parts.extend(_payload(item)[1] for item in value[1:])
        return TAG_LIST, struct.pack('>bI', kind, len(value)) + b''.join(parts)
    if isinstance(value, dict):
        body = b''
        for key, item in value.items():
            kind, raw = _payload(item)
            body += struct.pack('>B', kind) + _string(key) + raw
        return TAG_COMPOUND, body + struct.pack('>B', TAG_END)
    raise TypeError(f'cannot write {type(value)}')


def save(path, root, compress=True):
    kind, body = _payload(root)
    raw = struct.pack('>B', kind) + _string('') + body
    with open(path, 'wb') as handle:
        handle.write(gzip.compress(raw) if compress else raw)


# ---------------------------------------------------------------- grid

class Grid:
    """A sparse block grid: `(x, y, z) -> 'namespace:block[props]'`."""

    def __init__(self):
        self.blocks = {}
        self.nbt = {}

    def set(self, x, y, z, state):
        self.blocks[(int(x), int(y), int(z))] = state

    def set_nbt(self, x, y, z, tag):
        """Attach block-entity NBT (a plain dict) to a block."""
        self.nbt[(int(x), int(y), int(z))] = tag

    def add(self, x, y, z, state, tag=None):
        """Set a block and, optionally, its block-entity NBT in one call."""
        self.set(x, y, z, state)
        if tag is not None:
            self.set_nbt(x, y, z, tag)

    def get(self, x, y, z):
        return self.blocks.get((int(x), int(y), int(z)))

    def box(self, x0, y0, z0, x1, y1, z1, state):
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.set(x, y, z, state)

    def hollow_box(self, x0, y0, z0, x1, y1, z1, state):
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    edge = (x in (min(x0, x1), max(x0, x1))
                            or y in (min(y0, y1), max(y0, y1))
                            or z in (min(z0, z1), max(z0, z1)))
                    if edge:
                        self.set(x, y, z, state)

    def cylinder(self, cx, cz, radius, y0, y1, state, hollow=False, thickness=1):
        for y in range(min(y0, y1), max(y0, y1) + 1):
            for dx in range(-radius, radius + 1):
                for dz in range(-radius, radius + 1):
                    distance = (dx * dx + dz * dz) ** 0.5
                    if distance > radius:
                        continue
                    if hollow and distance < radius - thickness:
                        continue
                    self.set(cx + dx, y, cz + dz, state)

    def sphere(self, cx, cy, cz, radius, state, hollow=False, thickness=1):
        span = int(radius) + 1
        for dx in range(-span, span + 1):
            for dy in range(-span, span + 1):
                for dz in range(-span, span + 1):
                    distance = (dx * dx + dy * dy + dz * dz) ** 0.5
                    if distance > radius:
                        continue
                    if hollow and distance < radius - thickness:
                        continue
                    self.set(cx + dx, cy + dy, cz + dz, state)

    def dome(self, cx, cy, cz, radius, height, state, hollow=True, thickness=2):
        """A half sphere squashed to `height`."""
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                for dy in range(0, height + 1):
                    nx = dx / radius
                    ny = dy / height
                    nz = dz / radius
                    distance = (nx * nx + ny * ny + nz * nz) ** 0.5
                    if distance > 1.0:
                        continue
                    if hollow and distance < 1.0 - thickness / radius:
                        continue
                    self.set(cx + dx, cy + dy, cz + dz, state)

    def stamp(self, template, origin=(0, 0, 0), rotate=0, mirror=False):
        """Copies a loaded template in, rotated by 0/90/180/270 degrees.

        Rotation is about the template's own centre on the XZ plane, which is
        what the mod's `PartPose`-free pieces effectively do.
        """
        size = template['size']
        nx, ny, nz = size[0], size[1], size[2]
        palette = template.get('palette', [])
        ox, oy, oz = origin
        # `blocks` may be absent on a palette-only template.
        for block in template.get('blocks', []):
            bx, by, bz = block['pos']
            if rotate == 90:
                rx, rz = nz - 1 - bz, bx
                sx, sz = nz, nx
            elif rotate == 180:
                rx, rz = nx - 1 - bx, nz - 1 - bz
                sx, sz = nx, nz
            elif rotate == 270:
                rx, rz = bz, nx - 1 - bx
                sx, sz = nz, nx
            else:
                rx, rz = bx, bz
                sx, sz = nx, nz
            if mirror:
                rx = sx - 1 - rx
            state = state_of(palette[block.get('state', 0)]) if palette else 'minecraft:air'
            self.set(ox + rx, oy + by, oz + rz, state)


def to_template(grid, size=None):
    """Turns a Grid into a template compound."""
    if size is None:
        if not grid.blocks:
            size = [1, 1, 1]
        else:
            xs = [p[0] for p in grid.blocks]
            ys = [p[1] for p in grid.blocks]
            zs = [p[2] for p in grid.blocks]
            size = [max(xs) + 1, max(ys) + 1, max(zs) + 1]
    palette = []
    index = {}
    blocks = []
    for (x, y, z), state in grid.blocks.items():
        if x < 0 or y < 0 or z < 0:
            continue
        if x >= size[0] or y >= size[1] or z >= size[2]:
            continue
        if state not in index:
            index[state] = len(palette)
            palette.append(state)
        entry = {'pos': [x, y, z], 'state': index[state]}
        if (x, y, z) in grid.nbt:
            entry['nbt'] = grid.nbt[(x, y, z)]
        blocks.append(entry)
    return {'size': list(size), 'palette': _palette(palette), 'blocks': blocks}


def _palette(states):
    out = []
    for state in states:
        if '[' in state:
            name, rest = state.split('[', 1)
            props = {}
            for pair in rest.rstrip(']').split(','):
                key, value = pair.split('=', 1)
                props[key] = value
            out.append({'Name': name, 'Properties': props})
        else:
            out.append({'Name': state})
    return out
