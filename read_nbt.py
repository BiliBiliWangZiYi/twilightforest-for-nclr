"""Reads a structure template's jigsaw blocks.

A `.nbt` structure template is a gzip'd NBT tree: a `palette` of block states,
and a `blocks` list giving each block's position and, for a jigsaw block, its
connector in a nested `nbt` compound:

    name    the connector's own name, which a parent's `target` matches
    target  the connector this one joins to
    pool    the template pool that fills it
    joint   `rollable` or `aligned`

This prints one line per template: its size and each connector, so a pool
hierarchy can be rebuilt from facts rather than guessed names.
"""
import gzip
import struct
import sys
import os

TAG_END, TAG_BYTE, TAG_SHORT, TAG_INT, TAG_LONG = 0, 1, 2, 3, 4
TAG_FLOAT, TAG_DOUBLE, TAG_BYTE_ARRAY, TAG_STRING = 5, 6, 7, 8
TAG_LIST, TAG_COMPOUND, TAG_INT_ARRAY, TAG_LONG_ARRAY = 9, 10, 11, 12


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


def read(path):
    """Returns (size, connectors) for one template."""
    reader = Reader(gzip.open(path, 'rb').read())
    if reader.u1() != TAG_COMPOUND:
        raise ValueError('not a compound root')
    reader.string()
    root = reader.payload(TAG_COMPOUND)

    size = root.get('size', [0, 0, 0])
    palette = root.get('palette', [])
    connectors = []
    for block in root.get('blocks', []):
        state = palette[block.get('state', 0)] if palette else {}
        if state.get('Name') != 'minecraft:jigsaw':
            continue
        nbt = block.get('nbt', {})
        connectors.append({
            'pos': block.get('pos', [0, 0, 0]),
            'name': nbt.get('name', ''),
            'target': nbt.get('target', ''),
            'pool': nbt.get('pool', ''),
            'joint': nbt.get('joint', ''),
        })
    return size, connectors


def main():
    path = sys.argv[1]
    size, connectors = read(path)
    print(f'{os.path.relpath(path)}: size {size}, {len(connectors)} connectors')
    for c in connectors:
        print(f"  at {c['pos']}  name={c['name']!r} target={c['target']!r} pool={c['pool']!r}")


if __name__ == '__main__':
    main()
