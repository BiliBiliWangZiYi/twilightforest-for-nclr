//! The Twilight Forest dimension for Horizon.
//!
//! A mod of TeamTwilight's Twilight Forest. This stage brings the dimension and
//! its 22 biomes, a walk-in portal and a Naga boss bar. The biomes keep only
//! features whose types this engine reads; a slot naming one of the mod's
//! Java-only placed features would fail to resolve.
//!
//! Where the original picks biomes through a `biome_source` of its own Java
//! type (`twilightforest:twilight_biomes`, a ring layout), this port uses the
//! engine's `Checkerboard`, which is the closest built-in that shows every
//! biome without a custom generator.
use mod_api::{
    BiomeModifier, BiomeModifierOperation, BiomeSourceKind, DimensionSettings, Hooks,
    RegisterEntityRenderersEvent, Registrar, RegistrationContext, ServerHost, ServerTickEvent,
};
mod compass;
mod boss;
mod cubes;
mod portal;
mod render;

/// The biomes this dimension lays out, by the files under
/// `data/twilightforest/worldgen/biome`.
const BIOMES: &[&str] = &[
    "twilightforest:clearing",
    "twilightforest:dark_forest",
    "twilightforest:dark_forest_center",
    "twilightforest:dense_forest",
    "twilightforest:dense_mushroom_forest",
    "twilightforest:enchanted_forest",
    "twilightforest:final_plateau",
    "twilightforest:fire_swamp",
    "twilightforest:firefly_forest",
    "twilightforest:forest",
    "twilightforest:glacier",
    "twilightforest:highlands",
    "twilightforest:highlands_underground",
    "twilightforest:lake",
    "twilightforest:mushroom_forest",
    "twilightforest:oak_savannah",
    "twilightforest:snowy_forest",
    "twilightforest:spooky_forest",
    "twilightforest:stream",
    "twilightforest:swamp",
    "twilightforest:thornlands",
    "twilightforest:underground",
];

#[derive(Default)]
pub struct TwilightForest {
    portal: portal::SharedState,
    compass: compass::SharedState,
}

#[mod_api::horizon_mod]
impl Hooks for TwilightForest {
    /// Gives every world the `twilightforest:twilight_forest` level.
    fn register(&self, registrar: &mut dyn Registrar, _: &RegistrationContext) {
        let settings = DimensionSettings {
            min_y: -64,
            height: 384,
            logical_height: 384,
            has_skylight: true,
            has_ceiling: false,
            generator: "minecraft:noise".to_owned(),
            // A copy of the Overworld's router with a little extra noise in
            // `final_density`; the original's custom density function types
            // are not ones this engine reads.
            noise_settings: "twilightforest:twilight_forest".to_owned(),
            biome: BIOMES[0].to_owned(),
            biome_source: BiomeSourceKind::Checkerboard,
            biomes: BIOMES.iter().map(|name| (*name).to_owned()).collect(),
            biome_scale: 3,
            ..Default::default()
        };
        let _ = registrar.register_dimension("twilight_forest", settings);

        // The original biome JSON names placed features that use Java-only
        // feature types; gen_biomes.py filters those out so worldgen does not
        // fail. Re-add the subset that only uses vanilla feature types and
        // placement modifiers, through the same biome-modifier path data packs
        // use. A missing id is skipped by the game with a log line.
        let biomes: Vec<String> = BIOMES.iter().map(|name| (*name).to_owned()).collect();
        let ores: Vec<String> = [
            "twilightforest:legacy_coal_ore",
            "twilightforest:legacy_iron_ore",
            "twilightforest:legacy_gold_ore",
            "twilightforest:legacy_redstone_ore",
            "twilightforest:legacy_diamond_ore",
            "twilightforest:legacy_lapis_ore",
            "twilightforest:legacy_copper_ore",
            "twilightforest:small_andesite",
            "twilightforest:small_diorite",
            "twilightforest:small_granite",
        ]
        .iter()
        .map(|name| (*name).to_owned())
        .collect();
        let _ = registrar.declare_biome_modifier(
            "forest_ores",
            BiomeModifier {
                biomes: biomes.clone(),
                operation: BiomeModifierOperation::AddFeatures {
                    features: ores,
                    step: "underground_ores".to_owned(),
                },
            },
        );
        let _ = registrar.declare_biome_modifier(
            "forest_plants",
            BiomeModifier {
                biomes: biomes.clone(),
                operation: BiomeModifierOperation::AddFeatures {
                    features: vec![
                        "twilightforest:fiddlehead".to_owned(),
                        "twilightforest:sparse_mushglooms".to_owned(),
                    ],
                    step: "vegetal_decoration".to_owned(),
                },
            },
        );
        let _ = registrar.declare_biome_modifier(
            "forest_carvers",
            BiomeModifier {
                biomes,
                operation: BiomeModifierOperation::AddCarvers {
                    carvers: vec!["minecraft:canyon".to_owned()],
                },
            },
        );
        compass::register(&self.compass, registrar);
    }

    /// Draws the humanoid mobs from their own sheets instead of their template's
    /// body. Mobs without a sheet keep the template's.
    fn register_entity_renderers(
        &self,
        _: &RegistrationContext,
        event: &mut RegisterEntityRenderersEvent<'_>,
    ) {
        render::register_renderers(event);
    }

    /// Walks players into and out of the forest when they stand in a portal,
    /// and keeps the Naga's boss bar up to date.
    fn server_tick(&self, host: &mut dyn ServerHost, event: &mut ServerTickEvent<'_>) {
        portal::on_server_tick(host, event, &self.portal);
        compass::on_server_tick(host, event, &self.compass);
        boss::on_server_tick(host);
    }

    /// Gives a boss its goals as it joins a level. Goals go in here rather
    /// than at construction: a mob's own tick holds its goal selectors out.
    fn entity_join_level(
        &self,
        host: &mut dyn ServerHost,
        event: &mut mod_api::EntityJoinLevelEvent<'_>,
    ) -> mod_api::Flow {
        boss::on_join(host, event)
    }

    /// Sizes a boss to the box the original gives it. Its type copies a
    /// zombie's, and a template's size is what a content file cannot change.
    fn entity_size(&self, host: &dyn mod_api::Host, event: &mut mod_api::EntitySizeEvent<'_>) {
        boss::on_entity_size(host, event);
    }

    /// The map items act as compasses: while one is held, draw an arrow to the
    /// nearest tower the server located for this player.
    fn gui_render_post(&self, host: &dyn mod_api::ClientHost, event: &mut mod_api::GuiRenderPostEvent<'_>) {
        compass::on_gui_render(host, event);
    }
}
