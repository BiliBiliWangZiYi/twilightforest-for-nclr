"""Normalise predicates to the shape this build's codec reads.

The mod's advancement and loot files come from a jar that predates the
`condition` -> `type` rename. The engine's predicate codec looks for `type`
and refuses the file otherwise; a refused advancement stops the whole data
pack from loading (and therefore crashes world creation).

Two fixes:
  1. rename `condition` to `type` everywhere (advancement + loot table);
  2. wrap array-valued `criteria.*.conditions.{entity,player,location}` in a
     single `minecraft:all_of` predicate. The codec accepts one typed object
     per field, not a bare array; `all_of.terms` is the supported array form
     and keeps the original AND semantics.
Both are idempotent, so this can be re-run after regenerating the data.
"""
import glob
import json
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data/twilightforest')

# Fields the engine validates as a single predicate holder.
ADVANCEMENT_FIELDS = ('entity', 'player', 'location')


def wrap_arrays(data, stats):
    """Wrap bare predicate arrays in an all_of holder (idempotent)."""
    for criteria in data.get('criteria', {}).values():
        conditions = criteria.get('conditions')
        if not isinstance(conditions, dict):
            continue
        for field in ADVANCEMENT_FIELDS:
            value = conditions.get(field)
            if not isinstance(value, list):
                continue
            conditions[field] = {
                'type': 'minecraft:all_of',
                'terms': value,
            }
            stats['wrapped'] += 1


def rename(node, stats):
    if isinstance(node, dict):
        if 'condition' in node and 'type' not in node:
            value = node.pop('condition')
            node['type'] = value
            stats['renamed'] += 1
        for value in node.values():
            rename(value, stats)
    elif isinstance(node, list):
        for value in node:
            rename(value, stats)


def main():
    stats = {'renamed': 0, 'wrapped': 0, 'files': 0, 'files_changed': 0}
    for folder in ('advancement', 'loot_table'):
        for path in sorted(glob.glob(f'{ROOT}/{folder}/**/*.json', recursive=True)):
            stats['files'] += 1
            with open(path, encoding='utf-8') as handle:
                try:
                    data = json.load(handle)
                except json.JSONDecodeError as error:
                    print(f'  bad json {path}: {error}')
                    continue
            before = (stats['renamed'], stats['wrapped'])
            rename(data, stats)
            if folder == 'advancement':
                wrap_arrays(data, stats)
            if (stats['renamed'], stats['wrapped']) != before:
                stats['files_changed'] += 1
                with open(path, 'w', encoding='utf-8') as handle:
                    json.dump(data, handle, separators=(',', ':'), ensure_ascii=False)
    print(f"files {stats['files']}, changed {stats['files_changed']}, "
          f"keys renamed {stats['renamed']}, arrays wrapped {stats['wrapped']}")

    # Nothing may be left with a condition key or a bare array condition.
    left = []
    bare = []
    for folder in ('advancement', 'loot_table'):
        for path in glob.glob(f'{ROOT}/{folder}/**/*.json', recursive=True):
            text = open(path, encoding='utf-8').read()
            if '"condition"' in text:
                left.append(os.path.relpath(path, ROOT))
            if folder == 'advancement':
                data = json.loads(text)
                for name, criteria in data.get('criteria', {}).items():
                    for field in ADVANCEMENT_FIELDS:
                        if isinstance(criteria.get('conditions', {}).get(field), list):
                            bare.append(f'{os.path.basename(path)}:{name}.{field}')
    print('still containing "condition":', left[:5] or 'none')
    print('bare array conditions:', bare[:5] or 'none')


if __name__ == '__main__':
    main()
