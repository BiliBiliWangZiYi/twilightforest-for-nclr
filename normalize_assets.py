#!/usr/bin/env python3
"""Normalize Twilight Forest assets to the asset formats the Horizon client loads.

Four passes, all driven by the files themselves so the script is re-runnable:

  1. block declarations gain the state properties their blockstate references but
     their vanilla template does not have (`data/twilightforest/horizon/block/*.json`).
     Without them no variant matches a state, which the client reports as
     "blockstate definition ... not loaded: missing model".
  2. blockstates written in Fabric's extension format (`fabric:type` inside a variant)
     are rewritten as vanilla `variants` / `multipart`.
  3. item definitions using Twilight Forest's own item model types, its own special
     model types, or its own data components are rewritten to vanilla nodes.
  4. `minecraft:block/template_farmland` is shipped beside the mod's models, because
     the client's prepared vanilla tables leave intermediate templates out.

Run from the mod root:  python3 normalize_assets.py
"""
import json
import os
import glob
import collections

ROOT = os.path.dirname(os.path.abspath(__file__))
NS = "twilightforest"
ASSETS = os.path.join(ROOT, "assets", NS)
BLOCKS = os.path.join(ROOT, "data", NS, "horizon", "block")

# Properties each vanilla template already has; a block may not declare those again.
TEMPLATE_PROPS = {
    "minecraft:stone": set(),
    "minecraft:stone_bricks": set(),
    "minecraft:oak_planks": set(),
    "minecraft:light_blue_stained_glass": set(),
    "minecraft:oak_sapling": {"stage"},
    "minecraft:oak_log": {"axis"},
    "minecraft:oak_wood": {"axis"},
    "minecraft:quartz_pillar": {"axis"},
    "minecraft:oak_leaves": {"distance", "persistent", "waterlogged"},
    "minecraft:oak_stairs": {"facing", "half", "shape", "waterlogged"},
    "minecraft:oak_slab": {"type", "waterlogged"},
    "minecraft:oak_door": {"facing", "half", "hinge", "open", "powered"},
    "minecraft:oak_trapdoor": {"facing", "half", "open", "powered", "waterlogged"},
    "minecraft:oak_fence": {"north", "east", "south", "west", "waterlogged"},
    "minecraft:oak_fence_gate": {"facing", "in_wall", "open", "powered"},
    "minecraft:oak_pressure_plate": {"powered"},
    "minecraft:oak_button": {"face", "facing", "powered"},
    "minecraft:oak_sign": {"rotation", "waterlogged"},
    "minecraft:oak_wall_sign": {"facing", "waterlogged"},
    "minecraft:oak_hanging_sign": {"attached", "rotation", "waterlogged"},
    "minecraft:oak_wall_hanging_sign": {"facing", "waterlogged"},
}

DEFAULT_VALUE = {
    "axis": "y", "facing": "north", "half": "lower", "type": "bottom", "shape": "straight",
    "hinge": "left", "face": "floor", "part": "head", "rotation": "0", "distance": "7",
    "power": "0", "stage": "0", "age": "0", "layers": "1", "post": "post",
    "active": "false", "open": "false", "powered": "false", "waterlogged": "false",
    "persistent": "false", "attached": "false", "in_wall": "false", "vanish": "false",
    "vanished": "false", "is_one_way": "false", "up": "false", "down": "false",
    "north": "false", "east": "false", "south": "false", "west": "false",
    "left": "false", "right": "false", "x": "false", "y": "false", "z": "false",
}

# Twilight Forest item model types -> vanilla: the base model is what they draw.
VANILLA_NODES = {
    "minecraft:empty", "minecraft:model", "minecraft:composite", "minecraft:condition",
    "minecraft:select", "minecraft:range_dispatch", "minecraft:special",
    "minecraft:bundle/selected_item", "neoforge:fluid_container",
}
VANILLA_SPECIAL = {
    "minecraft:bell", "minecraft:banner", "minecraft:book", "minecraft:conduit",
    "minecraft:chest", "minecraft:copper_golem_statue", "minecraft:decorated_pot",
    "minecraft:end_cube", "minecraft:head", "minecraft:player_head",
    "minecraft:shulker_box", "minecraft:shield", "minecraft:trident",
}
# `minecraft:display_context` cases are validated against vanilla's `ItemDisplayContext`; Twilight
# Forest extends it with `twilightforest:jarred`, which this engine rejects outright.
DISPLAY_CONTEXTS = {
    "none", "thirdperson_lefthand", "thirdperson_righthand", "firstperson_lefthand",
    "firstperson_righthand", "head", "gui", "ground", "fixed", "on_shelf",
}

COMPONENTS = set("""
minecraft:additional_trade_cost minecraft:attack_animation minecraft:attack_range
minecraft:attribute_modifiers minecraft:axolotl/variant minecraft:banner_patterns
minecraft:base_color minecraft:bees minecraft:block_entity_data minecraft:block_state
minecraft:block_transformer minecraft:blocks_attacks minecraft:break_sound
minecraft:bucket_entity_data minecraft:bundle_contents minecraft:can_break
minecraft:can_place_on minecraft:cat/collar minecraft:cat/variant minecraft:charged_projectiles
minecraft:chicken/variant minecraft:consumable minecraft:container minecraft:container_loot
minecraft:copper_golem_pose minecraft:creative_slot_lock minecraft:custom_data
minecraft:custom_model_data minecraft:custom_name minecraft:damage minecraft:damage_resistant
minecraft:damage_type minecraft:death_protection minecraft:debug_stick_state
minecraft:dyed_color minecraft:enchantment_glint_override minecraft:enchantments
minecraft:entity_data minecraft:equippable minecraft:fire_resistant minecraft:firework_explosion
minecraft:fireworks minecraft:food minecraft:fox/variant minecraft:frog/variant
minecraft:glider minecraft:horse/variant minecraft:intangible_projectile minecraft:instrument
minecraft:item_model minecraft:item_name minecraft:jukebox_playable minecraft:kinetic_weapon
minecraft:llama/variant minecraft:lock minecraft:lodestone_tracker minecraft:lore
minecraft:map_color minecraft:map_decorations minecraft:map_id minecraft:max_damage
minecraft:max_stack_size minecraft:mooshroom/variant minecraft:note_block_sound
minecraft:ominous_bottle_amplifier minecraft:parrot/variant minecraft:potion_contents
minecraft:potion_duration_scale minecraft:profile minecraft:provides_banner_patterns
minecraft:provides_trim_material minecraft:rabbit/variant minecraft:rarity
minecraft:recipes minecraft:repair_cost minecraft:repairable minecraft:salmon/size
minecraft:sheep/color minecraft:shulker/color minecraft:shulker_box
minecraft:stored_enchantments minecraft:sulfur_cube_content minecraft:suspicious_stew_effects
minecraft:tool minecraft:tooltip_display minecraft:tooltip_style minecraft:trim
minecraft:tropical_fish/base_color minecraft:tropical_fish/pattern
minecraft:tropical_fish/pattern_color minecraft:unbreakable minecraft:use_cooldown
minecraft:use_remainder minecraft:weapon minecraft:writable_book_content
minecraft:written_book_content
""".split())

stats = collections.Counter()


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"), sort_keys=False)
        f.write("\n")


def split_values(raw):
    out = []
    for part in str(raw).split("|"):
        if part and part not in out:
            out.append(part)
    return out


def sort_values(values):
    try:
        return sorted(values, key=lambda v: int(v))
    except ValueError:
        return sorted(values)


def blockstate_properties(state_file):
    """Every property, and the values it is compared against, in one blockstate."""
    props = collections.defaultdict(set)

    def when(node):
        for key, value in node.items():
            if key in ("AND", "OR"):
                for sub in value:
                    when(sub)
            else:
                props[key].update(split_values(value))

    if not os.path.isfile(state_file):
        return props
    d = load(state_file)
    for key in d.get("variants", {}):
        for part in key.split(","):
            if "=" in part:
                name, value = part.split("=", 1)
                props[name].add(value)
    for part in d.get("multipart", []):
        when(part.get("when", {}))
    return props


def pass_declarations():
    """Add the state properties a block's blockstate needs and its template lacks."""
    for path in sorted(glob.glob(os.path.join(BLOCKS, "*.json"))):
        name = os.path.basename(path)[:-5]
        state_file = os.path.join(ASSETS, "blockstates", name + ".json")
        needed = blockstate_properties(state_file)
        if not needed:
            continue
        decl = load(path)
        template = decl.get("template", "minecraft:stone")
        have = set(decl.get("state_properties", {})) | TEMPLATE_PROPS.get(template, set())
        missing = {k: v for k, v in needed.items() if k not in have}
        if not missing:
            continue
        declared = decl.setdefault("state_properties", {})
        defaults = decl.setdefault("default_state", {})
        for prop, values in missing.items():
            values = sort_values(values)
            if set(values) <= {"true", "false"}:
                declared[prop] = {"type": "boolean"}
            else:
                declared[prop] = {"type": "enum", "values": values}
            pick = DEFAULT_VALUE.get(prop)
            defaults[prop] = pick if pick in values else values[0]
            stats["declared properties"] += 1
        dump(path, decl)
        stats["blocks with new properties"] += 1


def face_block(lo, hi, texture_ref, cull=True):
    """Six-face element; a face is culled only where it lies on the block boundary."""
    faces = {}
    for axis, index, low_face, high_face in (
        ("x", 0, "west", "east"),
        ("y", 1, "down", "up"),
        ("z", 2, "north", "south"),
    ):
        if lo[index] == 0.0 and cull:
            faces[low_face] = {"texture": texture_ref, "cullface": low_face}
        else:
            faces[low_face] = {"texture": texture_ref}
        if hi[index] == 16.0 and cull:
            faces[high_face] = {"texture": texture_ref, "cullface": high_face}
        else:
            faces[high_face] = {"texture": texture_ref}
    return {"from": lo, "to": hi, "faces": faces}


def write_model(name, model):
    dump(os.path.join(ASSETS, "models", "block", name + ".json"), model)


def convert_composite(name, variants):
    parts = []
    for key, value in variants.items():
        where = {}
        if key:
            for part in key.split(","):
                prop, val = part.split("=", 1)
                where[prop] = val
        for model in value.get("models", []):
            entry = {"apply": dict(model)}
            if where:
                entry["when"] = dict(where)
            parts.append(entry)
    return {"multipart": parts}


def convert_connected_texture(name, variants):
    """A plain cube (plus the pattern overlay) from the Fabric definition's own data."""
    upstream = os.path.join(ASSETS, "models", "block", name + ".json")
    if os.path.isfile(upstream):
        # The mod ships the upstream model for this block: draw it as it is.
        return {"variants": {key: {"model": f"{NS}:block/{name}"} for key in variants}}
    out = {}
    for key, value in variants.items():
        textures = value.get("textures", {})
        base = textures.get("base_texture") or textures.get("overlay_texture")
        overlay = textures.get("overlay_texture")
        element = value.get("element", {"from": [0, 0, 0], "to": [16, 16, 16]})
        lo = [float(x) for x in element.get("from", [0, 0, 0])]
        hi = [float(x) for x in element.get("to", [16, 16, 16])]
        if not base:
            for fallback in (f"{NS}:block/{name}", f"{NS}:block/{name}_base"):
                if os.path.isfile(os.path.join(ASSETS, "models", "block", name + ".json")):
                    out[key] = {"model": f"{NS}:block/{name}"}
                    break
            if key in out:
                continue
            return None
        model_name = name if len(variants) == 1 else f"{name}_{key.replace('=', '_') or 'base'}"
        textures = {"particle": base, "base": base}
        elements = [face_block(lo, hi, "#base")]
        if overlay and overlay != base:
            textures["overlay"] = overlay
            grown = [max(0.0, x - 0.05) for x in lo]
            tall = [min(16.0, x + 0.05) for x in hi]
            elements.append(face_block(grown, tall, "#overlay", cull=False))
        write_model(model_name, {
            "parent": "minecraft:block/block",
            "textures": textures,
            "elements": elements,
        })
        out[key] = {"model": f"{NS}:block/{model_name}"}
    return {"variants": out}


def convert_force_field(name, value):
    texture = value.get("texture")
    if not texture:
        return None
    elements = []
    for element in value.get("elements", []):
        condition = element.get("condition")
        if isinstance(condition, dict) and condition.get("if") is False:
            continue
        faces = {}
        for side, face in element.get("faces", {}).items():
            kept = {"texture": "#all"}
            kept.update({k: v for k, v in face.items() if k not in ("texture",)})
            faces[side] = kept
        elements.append({
            "from": element.get("from", [0, 0, 0]),
            "to": element.get("to", [16, 16, 16]),
            "faces": faces,
        })
    if not elements:
        return None
    write_model(name, {
        "parent": "minecraft:block/block",
        "textures": {"particle": texture, "all": texture},
        "elements": elements,
    })
    return {"variants": {"": {"model": f"{NS}:block/{name}"}}}


def convert_plant_patch(name, value):
    texture = value.get("texture")
    if not texture:
        return None
    write_model(name, {
        "parent": "minecraft:block/block",
        "textures": {"particle": texture, "all": texture},
        "elements": [{
            "from": [0, 0, 0],
            "to": [16, 1, 16],
            "faces": {
                "down": {"texture": "#all", "cullface": "down"},
                "up": {"texture": "#all", "tintindex": 0},
                "north": {"texture": "#all"},
                "south": {"texture": "#all"},
                "west": {"texture": "#all"},
                "east": {"texture": "#all"},
            },
        }],
    })
    return {"variants": {"": {"model": f"{NS}:block/{name}"}}}


def pass_blockstates():
    for path in sorted(glob.glob(os.path.join(ASSETS, "blockstates", "*.json"))):
        name = os.path.basename(path)[:-5]
        d = load(path)
        variants = d.get("variants")
        if not variants:
            continue
        kinds = {v.get("fabric:type") or v.get("neoforge:type")
                 for v in variants.values() if isinstance(v, dict)}
        kinds.discard(None)
        if not kinds:
            continue
        rewritten = None
        if kinds == {"fabric:composite"}:
            rewritten = convert_composite(name, variants)
        elif kinds == {"twilightforest:connected_texture_block"}:
            rewritten = convert_connected_texture(name, variants)
        elif kinds == {"twilightforest:force_field"}:
            rewritten = convert_force_field(name, next(iter(variants.values())))
        elif kinds == {"twilightforest:giant_block"}:
            source = next(iter(variants.values())).get("source_model", {})
            if source.get("model"):
                rewritten = {"variants": {"": {"model": source["model"]}}}
        elif kinds == {"twilightforest:plant_patch"}:
            rewritten = convert_plant_patch(name, next(iter(variants.values())))
        elif kinds == {"twilightforest:noise_varying"}:
            models = next(iter(variants.values())).get("models", [])
            if models:
                rewritten = {"variants": {"": {"model": models[0]["model"]}}}
        if rewritten is None:
            stats["blockstates left as written"] += 1
            continue
        dump(path, rewritten)
        stats["blockstates converted"] += 1


def model_file(model_id):
    ns, _, path = model_id.partition(":")
    if not path:
        ns, path = "minecraft", model_id
    if ns != NS:
        return None
    return os.path.isfile(os.path.join(ASSETS, "models", path + ".json"))


def fallback_node(name):
    for candidate in (f"{NS}:item/{name}", f"{NS}:block/{name}"):
        if model_file(candidate):
            return {"type": "minecraft:model", "model": candidate}
    return {"type": "minecraft:empty"}


def normalize_node(node, name):
    if not isinstance(node, dict):
        return {"type": "minecraft:empty"}
    kind = node.get("type")
    if kind == "minecraft:condition":
        component = node.get("component")
        if isinstance(component, str) and component not in COMPONENTS and "on_false" in node:
            return normalize_node(node["on_false"], name)
    if kind == "minecraft:special":
        special = (node.get("model") or {}).get("type")
        if special not in VANILLA_SPECIAL:
            base = node.get("base")
            if isinstance(base, str) and model_file(base):
                return {"type": "minecraft:model", "model": base}
            return fallback_node(name)
    if kind not in VANILLA_NODES:
        for key in ("base_model", "on_false"):
            if key in node:
                return normalize_node(node[key], name)
        models = node.get("models")
        if isinstance(models, list) and models:
            return normalize_node(models[0], name)
        if isinstance(node.get("model"), str):
            return {"type": "minecraft:model", "model": node["model"]}
        return fallback_node(name)
    out = dict(node)
    if kind == "minecraft:select" and node.get("property") == "minecraft:display_context":
        cases = []
        for case in node.get("cases", []) or []:
            when = case.get("when")
            raw = when if isinstance(when, list) else [when]
            if any(v not in DISPLAY_CONTEXTS for v in raw):
                stats["select cases dropped"] += 1
                continue
            cases.append(case)
        out["cases"] = cases
    if isinstance(node.get("models"), list):
        out["models"] = [normalize_node(m, name) for m in node["models"]]
    elif isinstance(node.get("models"), dict):
        out["models"] = {k: normalize_node(v, name) for k, v in node["models"].items()}
    if isinstance(out.get("models"), list):
        deduped, seen_models = [], set()
        for model in out["models"]:
            key = json.dumps(model, sort_keys=True)
            if key in seen_models:
                stats["duplicate composite models dropped"] += 1
                continue
            seen_models.add(key)
            deduped.append(model)
        if not deduped:
            return {"type": "minecraft:empty"}
        out["models"] = deduped
    for key in ("on_true", "on_false", "fallback", "base_model"):
        if isinstance(node.get(key), dict):
            out[key] = normalize_node(node[key], name)
    if "cases" in out and isinstance(out["cases"], list):
        out["cases"] = [
            dict(case, model=normalize_node(case.get("model", {}), name))
            for case in out["cases"]
        ]
    if isinstance(node.get("entries"), list):
        out["entries"] = [
            dict(entry, model=normalize_node(entry.get("model", {}), name))
            for entry in node["entries"]
        ]
    return out


def pass_items():
    for path in sorted(glob.glob(os.path.join(ASSETS, "items", "*.json"))):
        name = os.path.basename(path)[:-5]
        d = load(path)
        before = json.dumps(d, sort_keys=True)
        d["model"] = normalize_node(d.get("model", {}), name)
        after = json.dumps(d, sort_keys=True)
        if before != after:
            dump(path, d)
            stats["item definitions rewritten"] += 1


def pass_missing_templates():
    """Inline a vanilla intermediate template a model parents, since only vanilla may
    own `assets/minecraft/`. `template_farmland` is the one the prepared tables leave out."""
    farmland_element = {
        "from": [0, 0, 0],
        "to": [16, 15, 16],
        "faces": {
            "down": {"texture": "#dirt", "cullface": "down"},
            "up": {"texture": "#top", "cullface": "up"},
            "north": {"texture": "#dirt", "cullface": "north"},
            "south": {"texture": "#dirt", "cullface": "south"},
            "west": {"texture": "#dirt", "cullface": "west"},
            "east": {"texture": "#dirt", "cullface": "east"},
        },
    }
    for path in sorted(glob.glob(os.path.join(ASSETS, "models", "**", "*.json"), recursive=True)):
        try:
            model = load(path)
        except ValueError:
            continue
        if model.get("parent") != "minecraft:block/template_farmland":
            continue
        model["parent"] = "minecraft:block/block"
        model.setdefault("elements", []).append(farmland_element)
        dump(path, model)
        stats["vanilla templates inlined"] += 1


def pass_model_display():
    """Drop `display` contexts the engine's `ItemDisplayContext` has no slot for: a model key
    outside vanilla's ten is never read, and Twilight Forest's `twilightforest:jarred` only
    applies while the item sits in one of its own masonry jars."""
    for path in sorted(glob.glob(os.path.join(ASSETS, "models", "**", "*.json"), recursive=True)):
        try:
            model = load(path)
        except ValueError:
            continue
        display = model.get("display")
        if not isinstance(display, dict):
            continue
        kept = {k: v for k, v in display.items() if k in DISPLAY_CONTEXTS}
        if len(kept) == len(display):
            continue
        if kept:
            model["display"] = kept
        else:
            model.pop("display")
        dump(path, model)
        stats["display contexts dropped"] += len(display) - len(kept)


def main():
    pass_declarations()
    pass_blockstates()
    pass_items()
    pass_model_display()
    pass_missing_templates()
    for key, value in stats.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
