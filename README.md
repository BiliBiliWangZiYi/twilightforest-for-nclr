# Twilight Forest for NCLR

Port of [Twilight Forest](https://github.com/TeamTwilight/twilightforest) to the Horizon mod API, built for the current NCLR engine (`69ab572` + NCLR's 45 iOS patches + NclRf's engine series).

- Mod id: `twilightforest`
- Version: `0.7.11`
- License: `LGPL-2.1-only` — the upstream license file is included verbatim in this repository.
- Credits: Original Twilight Forest by TeamTwilight; ported to Horizon.

The Twilight Forest dimension: its biomes and terrain, with the mod's own structures. A port of TeamTwilight's Twilight Forest to the Horizon mod API.

## Assets

`0.7.5` closes the last asset errors: the nine trophy item definitions carried a
`twilightforest:jarred` display context, which this engine's `ItemDisplayContext` has no slot for and
rejects outright, and `0.7.4`'s synthesized `composite` nodes repeated the same model. Every item
definition, blockstate and model now decodes with the engine's own decoder (663 / 528 / 2092 files,
none failing).

`0.7.4` made the assets load on the 6-patch client at all: `normalize_assets.py` (re-runnable, in this
repository) declares the block state properties each blockstate needs, rewrites the Fabric-format
blockstates (`fabric:type` variants) as vanilla `variants`/`multipart`, replaces Twilight Forest's
own item model types and special model types with vanilla nodes, and inlines the
`minecraft:block/template_farmland` geometry the prepared tables leave out. The item textures and
item models the port had not carried over are taken from the upstream jar.

## Build

Place this directory at `sdk-tree/mods/twilightforest/` in a Horizon SDK checkout, then:

```sh
cargo-horizon-mod build --wasm
```

The relative path dependency in `Cargo.toml` expects the SDK's `crates/horizon-mod-api`.
