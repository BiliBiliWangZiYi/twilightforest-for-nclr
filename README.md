# Twilight Forest for NCLR

Port of [Twilight Forest](https://github.com/TeamTwilight/twilightforest) to the Horizon mod API, built for the pinned 6-patch SDK (`69ab572` + patches 0001-0006).

- Mod id: `twilightforest`
- Version: `0.7.3`
- License: `LGPL-2.1-only` — the upstream license file is included verbatim in this repository.
- Credits: Original Twilight Forest by TeamTwilight; ported to Horizon.

The Twilight Forest dimension: its biomes and terrain, with the mod's own structures. A port of TeamTwilight's Twilight Forest to the Horizon mod API.

## Build

Place this directory at `sdk-tree/mods/twilightforest/` in a Horizon SDK checkout, then:

```sh
cargo-horizon-mod build --wasm
```

The relative path dependency in `Cargo.toml` expects the SDK's `crates/horizon-mod-api`.
