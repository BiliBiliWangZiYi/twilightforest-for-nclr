"""Maps every entity renderer to the sheet it draws with.

Each `client/renderer/entity/XxxRenderer.class` names its texture as a string
constant, e.g. `ldc "twilightlich64.png"` in `LichRenderer`. Reading those gives
the exact sheet per entity, which no naming convention could guess: the lich's
sheet is `twilightlich64`, the yeti's is `yeti2`, the snow queen's `snowqueen`.

It also reports the model class each renderer names, whose parent decides the
texture layout (see scan_models.py).
"""
import glob
import json
import os
import re
import subprocess

JAR = '/Users/tiaolou/1/twilightforest-fabric-26.2.0-4.10.845.jar'
WORK = '/tmp/tfrender'
PACKAGE = 'twilightforest/client/renderer/entity/*.class'
OUT = '/Users/tiaolou/111/_build/snapshot-54/mods/twilightforest/entity_textures.json'


def snake(name):
    """`LichRenderer` -> `lich`, `AlphaYetiRenderer` -> `alpha_yeti`."""
    stem = name[:-len('Renderer')] if name.endswith('Renderer') else name
    stem = re.sub(r'(?<!^)(?=[A-Z])', '_', stem).lower()
    return stem


def model_of(renderer, depth=0):
    """The model class a renderer builds, following `super(...)` up the chain.

    A subclass like RedcapSapperRenderer only calls `super(context)`; the model
    is built in the renderer it extends, so the search walks up until it finds
    one that names a model class.
    """
    if depth > 6:
        return None
    rel = f'twilightforest/client/renderer/entity/{renderer}.class'
    if not os.path.exists(os.path.join(WORK, rel)):
        subprocess.run(['unzip', '-q', '-o', JAR, rel, '-d', WORK],
                       capture_output=True)
    out = subprocess.run(['javap', '-p', '-c', rel], cwd=WORK,
                         capture_output=True, text=True).stdout
    found = re.search(r'// class ([\w/]*[Mm]odel)', out)
    if found:
        return found.group(1).split('/')[-1]
    parent = re.search(r'invokespecial.*?// Method ([\w/]+)\."<init>"', out)
    if parent:
        return model_of(parent.group(1).split('/')[-1], depth + 1)
    return None


def main():
    os.makedirs(WORK, exist_ok=True)
    subprocess.run(['unzip', '-q', '-o', JAR, PACKAGE, '-d', WORK], check=True)

    found = {}
    for path in sorted(glob.glob(os.path.join(WORK, 'twilightforest/client/renderer/entity/*.class'))):
        name = os.path.basename(path)[:-6]
        rel = os.path.relpath(path, WORK)
        out = subprocess.run(['javap', '-p', '-c', rel], cwd=WORK,
                             capture_output=True, text=True).stdout
        sheets = re.findall(r'// String ([\w/]+\.png)', out)
        model = model_of(name)
        if sheets:
            found[snake(name)] = {
                'renderer': name,
                'texture': sheets[0][:-4],
                'model': model,
            }

    with open(OUT, 'w') as handle:
        json.dump(found, handle, indent=1, sort_keys=True)

    print(f'renderers with a sheet: {len(found)}')
    for key in sorted(found)[:12]:
        info = found[key]
        print(f"  {key:22} -> {info['texture']:22} model={info['model']}")


if __name__ == '__main__':
    main()
