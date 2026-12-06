"""Declares the Twilight Forest mobs as Horizon entity types.

Each type copies a vanilla mob, so its AI, spawning, tracking and attributes are
the template's. The mod's own models and animators are not ported, which means
the mobs wear the template's body: a redcap walks, fights and drops like a
zombie, and looks like one too. Names, drops and the biome spawn lists are the
mod's.

Thrown things (`ice_arrow`, `lich_bolt`), boats and effect entities are left
out: a thrown type needs one of the mod's own items bound to it, and a boat
needs its item and a client renderer.
"""
import json
import glob
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
LANG = os.path.join(ROOT, 'assets/twilightforest/lang/en_us.json')
OUT = os.path.join(ROOT, 'data/twilightforest/horizon/entity_type')

# This build admits seven mob templates: zombie, villager, wandering trader,
# cat, parrot, wolf and snowball. Everything the mod has must wear one of them.
RULES = [
    ('wolf', 'minecraft:wolf'),
    ('raven', 'minecraft:parrot'),
    ('bird', 'minecraft:parrot'),
    ('parrot', 'minecraft:parrot'),
    ('rabbit', 'minecraft:cat'),
    ('squirrel', 'minecraft:cat'),
    ('cat', 'minecraft:cat'),
    # Passive grazers and villagers: the villager walks, wanders and looks alive.
    ('deer', 'minecraft:villager'),
    ('boar', 'minecraft:villager'),
    ('pig', 'minecraft:villager'),
    ('sheep', 'minecraft:villager'),
    ('bighorn', 'minecraft:villager'),
    ('dwarf', 'minecraft:villager'),
    ('kobold', 'minecraft:villager'),
]

# Never a living mob: boats, projectiles and effect-only entities.
SKIP = ('_boat', '_chest_boat', 'arrow', 'bomb', 'bolt', 'mortar', 'effect',
        'chain_block', 'falling_ice', 'ice_crystal', 'plural', 'spawner')

# Bosses and heavies: health, attack damage and armour, where the template's
# would be far below the original. A zombie hits for 3; a hydra should not.
TOUGH = {
    'lich': (100.0, 10.0, 10.0),
    'hydra': (120.0, 14.0, 4.0),
    'snow_queen': (200.0, 12.0, 10.0),
    'ur_ghast': (150.0, 12.0, 4.0),
    'alpha_yeti': (120.0, 14.0, 6.0),
    'armored_giant': (120.0, 16.0, 20.0),
    'naga': (60.0, 8.0, 4.0),
    'minoshroom': (60.0, 8.0, 2.0),
    'yeti': (40.0, 8.0, 2.0),
    'minotaur': (40.0, 9.0, 2.0),
    'knight_phantom': (35.0, 7.0, 4.0),
    'troll': (50.0, 10.0, 2.0),
    'giant_miner': (60.0, 9.0, 4.0),
}


def template_for(name):
    for fragment, template in RULES:
        if fragment in name:
            return template
    return 'minecraft:zombie'


def main():
    os.makedirs(OUT, exist_ok=True)
    for stale in glob.glob(os.path.join(OUT, '*.json')):
        os.remove(stale)

    lang = json.load(open(LANG))
    names = sorted(key.split('.')[-1] for key in lang
                   if key.startswith('entity.twilightforest.'))

    made, skipped = [], []
    for name in names:
        if any(marker in name for marker in SKIP):
            skipped.append(name)
            continue
        decl = {'template': template_for(name)}
        if name in TOUGH:
            health, damage, armor = TOUGH[name]
            decl['attributes'] = {
                'minecraft:max_health': health,
                'minecraft:attack_damage': damage,
                'minecraft:armor': armor,
            }
        with open(os.path.join(OUT, name + '.json'), 'w') as handle:
            json.dump(decl, handle, separators=(',', ':'))
        made.append((name, decl['template']))

    print(f'entity types: {len(made)}, skipped: {len(skipped)}')
    counts = {}
    for _, template in made:
        counts[template] = counts.get(template, 0) + 1
    for template, count in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f'  {count:3} {template}')
    if skipped:
        print('skipped:', ', '.join(sorted(set(skipped))))


if __name__ == '__main__':
    main()
