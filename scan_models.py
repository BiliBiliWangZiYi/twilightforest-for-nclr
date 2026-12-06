"""Classifies every Twilight Forest entity model by the vanilla model it extends.

The mod builds on vanilla model classes: `HumanoidModel`, `QuadrupedModel`,
`EntityModel` and so on. A model that extends one of them already speaks that
class's texture layout, which tells us whether the standard skin UVs apply:

    HumanoidModel  -> 64x64 skin: head 8x8x8, body, arms, legs
    QuadrupedModel -> 64x32 animal layout
    EntityModel    -> a layout of its own, not recoverable from the class alone
"""
import glob
import os
import re
import subprocess

JAR = '/Users/tiaolou/1/twilightforest-fabric-26.2.0-4.10.845.jar'
WORK = '/tmp/tfmodel'
MODELS = 'twilightforest/client/model/entity/*.class'


def main():
    os.makedirs(WORK, exist_ok=True)
    subprocess.run(['unzip', '-q', '-o', JAR, MODELS, '-d', WORK], check=True)

    rows = []
    for path in sorted(glob.glob(os.path.join(WORK, 'twilightforest/client/model/entity/*.class'))):
        rel = os.path.relpath(path, WORK)
        out = subprocess.run(['javap', '-p', rel], cwd=WORK,
                             capture_output=True, text=True).stdout
        head = out.splitlines()[1] if len(out.splitlines()) > 1 else ''
        match = re.search(r'extends\s+([\w.]+)', head)
        parent = match.group(1).split('.')[-1] if match else '?'
        rows.append((os.path.basename(path)[:-6], parent))

    counts = {}
    for _, parent in rows:
        counts[parent] = counts.get(parent, 0) + 1
    print('parent model classes:')
    for parent, count in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f'  {count:3} {parent}')

    humanoid = sorted(name for name, parent in rows if parent == 'HumanoidModel')
    print(f'\nHumanoidModel ({len(humanoid)}):')
    for name in humanoid:
        print(f'  {name}')


if __name__ == '__main__':
    main()
