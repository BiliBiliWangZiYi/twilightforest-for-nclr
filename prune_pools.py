"""Drops pools nothing points at.

A pool is live when a structure starts there, or a template's jigsaw names it,
or a live pool's element contains such a template.
"""
import json
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from read_nbt import read

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)


def pools_of(template_path):
    try:
        _, connectors = read(template_path)
    except Exception:
        return set()
    return {c['pool'] for c in connectors if c['pool'] and c['pool'] != 'minecraft:empty'}


used = set()
for path in glob.glob('data/twilightforest/worldgen/structure/*.json'):
    used.add(json.load(open(path))['start_pool'])

changed = True
while changed:
    changed = False
    for path in glob.glob('data/twilightforest/worldgen/template_pool/**/*.json', recursive=True):
        data = json.load(open(path))
        if data['name'] not in used:
            continue
        for element in data['elements']:
            template = element['element']['location']
            nbt = 'data/twilightforest/structure/' + template.split(':')[1] + '.nbt'
            if not os.path.exists(nbt):
                continue
            for pool in pools_of(nbt):
                if pool not in used:
                    used.add(pool)
                    changed = True

dead = []
for path in glob.glob('data/twilightforest/worldgen/template_pool/**/*.json', recursive=True):
    if json.load(open(path))['name'] not in used:
        dead.append(path)

print(f'pools: {len(glob.glob("data/twilightforest/worldgen/template_pool/**/*.json", recursive=True))}'
      f'  unreferenced: {len(dead)}')
for path in dead:
    print('  removing', path)
    os.remove(path)
