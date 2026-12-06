"""Copies the Twilight Forest advancements, dropping only the criteria this
engine cannot evaluate.

A few criteria use the mod's own triggers (`make_tf_portal`, `hurt_boss`,
`uncraft_item`), which this API has no reader for. Dropping the whole
advancement would break the tree — `root` itself carries one, and fourteen
others hang off it — so a broken criterion is removed and the rest kept, along
with the `requirements` rows that named it. An advancement left with no
criterion at all is dropped.
"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
SOURCE = '/tmp/tfdata/data/twilightforest/advancement'
OUT = os.path.join(ROOT, 'data/twilightforest/advancement')

FOREIGN = 'twilightforest:'


def prune(data):
    """Removes criteria this engine cannot test. Returns False if none are left."""
    criteria = data.get('criteria') or {}
    for name, value in list(criteria.items()):
        if str(value.get('trigger', '')).startswith(FOREIGN):
            del criteria[name]
    if not criteria:
        return False

    requirements = data.get('requirements')
    if isinstance(requirements, list):
        rows = []
        for row in requirements:
            kept = [name for name in row if name in criteria]
            if kept:
                rows.append(kept)
        data['requirements'] = rows or [sorted(criteria)]
    return True


def main():
    os.makedirs(OUT, exist_ok=True)
    for stale in glob.glob(os.path.join(OUT, '*.json')):
        os.remove(stale)

    kept, pruned, dropped = 0, [], []
    for path in sorted(glob.glob(os.path.join(SOURCE, '*.json'))):
        data = json.load(open(path))
        before = set((data.get('criteria') or {}))
        if not prune(data):
            dropped.append(os.path.basename(path)[:-5])
            continue
        if set(data['criteria']) != before:
            pruned.append(os.path.basename(path)[:-5])
        with open(os.path.join(OUT, os.path.basename(path)), 'w') as handle:
            json.dump(data, handle, separators=(',', ':'))
        kept += 1

    # A parent that did not survive becomes the root, so no branch dangles.
    kept_names = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(OUT, '*.json'))}
    for path in glob.glob(os.path.join(OUT, '*.json')):
        data = json.load(open(path))
        parent = data.get('parent')
        if parent and parent.split('/')[-1].split(':')[-1] not in kept_names:
            data['parent'] = 'twilightforest:root'
            with open(path, 'w') as handle:
                json.dump(data, handle, separators=(',', ':'))

    print(f'kept: {kept}, dropped: {len(dropped)}')
    print(f'criteria pruned in: {", ".join(pruned) or "none"}')
    if dropped:
        print(f'dropped: {", ".join(dropped)}')


if __name__ == '__main__':
    main()
