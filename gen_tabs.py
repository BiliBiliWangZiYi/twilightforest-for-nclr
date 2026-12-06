"""Writes the creative tabs for the Twilight Forest port.

Only blocks that got an item form can appear in a tab, so the lists are built
from the item-bearing declarations plus the pure items. Families keep a single
tab from growing past a few hundred entries.
"""
import json
import glob
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
BLOCK_DIR = os.path.join(ROOT, 'data/twilightforest/horizon/block')
ITEM_DIR = os.path.join(ROOT, 'data/twilightforest/horizon/item')
TAB_DIR = os.path.join(ROOT, 'data/twilightforest/horizon/creative_tab')

FAMILIES = [
    ('twilight_oak', 'TF twilight oak'),
    ('canopy', 'TF canopy'),
    ('mangrove', 'TF mangrove'),
    ('dark', 'TF dark'),
    ('time', 'TF time'),
    ('transformation', 'TF transformation'),
    ('mining', 'TF mining'),
    ('sorting', 'TF sorting'),
    ('twilightmoss', 'TF moss'),
]


def item_blocks():
    """Blocks that declared an item form."""
    found = []
    for path in sorted(glob.glob(os.path.join(BLOCK_DIR, '*.json'))):
        with open(path) as handle:
            if json.load(handle).get('item'):
                found.append(os.path.basename(path)[:-5])
    return found


def main():
    os.makedirs(TAB_DIR, exist_ok=True)
    for stale in glob.glob(os.path.join(TAB_DIR, '*.json')):
        os.remove(stale)

    blocks = item_blocks()
    families = {}
    for name in blocks:
        key = None
        for prefix, label in FAMILIES:
            if name.startswith(prefix):
                key = (prefix, label)
                break
        families.setdefault(key or ('blocks', 'TF blocks'), []).append(name)

    tabs = []
    for (key, label), names in sorted(families.items()):
        ids = [f'twilightforest:{name}' for name in names]
        tab = {'title': label, 'icon': ids[0], 'items': ids}
        with open(os.path.join(TAB_DIR, f'{key}.json'), 'w') as handle:
            json.dump(tab, handle, separators=(',', ':'))
        tabs.append((label, len(ids)))

    pure = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(ITEM_DIR, '*.json')))
    if pure:
        ids = [f'twilightforest:{name}' for name in pure]
        tab = {'title': 'TF items', 'icon': ids[0], 'items': ids}
        with open(os.path.join(TAB_DIR, 'items.json'), 'w') as handle:
            json.dump(tab, handle, separators=(',', ':'))
        tabs.append(('TF items', len(ids)))

    for label, count in tabs:
        print(f'  {label:22} {count:4}')
    print(f'tabs: {len(tabs)}, items placed: {sum(n for _, n in tabs)}')


if __name__ == '__main__':
    main()
