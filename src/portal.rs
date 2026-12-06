//! Server-side gameplay for the port and its boss bar.
//!
//! The original mod's portal is a multi-block structure with its own Java
//! block behaviour. This port only has a data-driven block, so the walk-in
//! check lives here: every server tick we look at the block under each player's
//! feet and move them between the Overworld and `twilightforest:twilight_forest`.
//!
//! A small return portal is built once at the arrival site, otherwise a player
//! who entered the forest would have no way back. A Naga is spawned once near
//! that site and a custom boss bar follows its health, since the original boss
//! spawner blocks have no behaviour in this port.
use mod_api::{
    BlockKey, BlockUpdateFlags, BossBarRef, EntityRef, ServerHost, ServerTickEvent,
    ServerTickPhase, SpawnReason, Text,
};
use std::collections::HashMap;
use std::sync::Mutex;

pub const DIMENSION: &str = "twilightforest:twilight_forest";
pub const PORTAL_BLOCK: &str = "twilightforest:twilight_portal";

const OVERWORLD: &str = "minecraft:overworld";
const FLOOR_Y: i32 = 79;
const ARRIVAL: [f64; 3] = [0.5, 80.1, 0.5];
const PORTAL_X: i32 = 3;
const PORTAL_Z: i32 = 0;

/// A per-player cooldown of 100 ticks stops the walk-in check firing again
/// while the player is still standing in (or arrives on) a portal block.
pub struct PortalState {
    tick: u64,
    cooldown: HashMap<u128, u64>,
    last_overworld: HashMap<u128, [f64; 3]>,
    hub_ready: bool,
    boss_attempted: bool,
    boss: Option<(EntityRef, BossBarRef)>,
}

impl Default for PortalState {
    fn default() -> Self {
        Self {
            tick: 0,
            cooldown: HashMap::new(),
            last_overworld: HashMap::new(),
            hub_ready: false,
            boss_attempted: false,
            boss: None,
        }
    }
}

pub type SharedState = Mutex<PortalState>;

pub fn on_server_tick(host: &mut dyn ServerHost, event: &mut ServerTickEvent<'_>, shared: &SharedState) {
    if !matches!(event.phase, ServerTickPhase::ServerTickStart { .. }) {
        return;
    }
    let mut state = shared.lock().unwrap_or_else(|e| e.into_inner());
    state.tick = state.tick.wrapping_add(1);
    let now = state.tick;

    let players = host.players().server_players();
    if players.iter().any(|player| in_twilight(host, *player)) {
        ensure_hub(host, &mut state);
        update_boss(host, &mut state);
    }

    let Some(portal) = host.block_key(PORTAL_BLOCK) else {
        return;
    };
    for player in players {
        let uuid = player.uuid();
        if state.cooldown.get(&uuid).is_some_and(|until| *until > now) {
            continue;
        }
        let entity = player.entity();
        let Some(pos) = entity.block_position(host) else {
            continue;
        };
        let Some(level) = player.level(host) else {
            continue;
        };
        let standing_in_portal = is_portal(host, level, pos, portal)
            || is_portal(host, level, [pos[0], pos[1] - 1, pos[2]], portal);
        if !standing_in_portal {
            continue;
        }

        let in_twilight = in_twilight(host, player);
        let (dimension, destination) = if in_twilight {
            let spawn = host
                .level(OVERWORLD)
                .and_then(|overworld| overworld.respawn_data(host))
                .map(|d| {
                    [
                        d.pos[0] as f64 + 0.5,
                        d.pos[1] as f64 + 1.0,
                        d.pos[2] as f64 + 0.5,
                    ]
                })
                .unwrap_or([0.5, 80.0, 0.5]);
            let back = state.last_overworld.remove(&uuid).unwrap_or(spawn);
            (OVERWORLD, back)
        } else {
            if let Some(origin) = entity.position(host) {
                state.last_overworld.insert(uuid, origin);
            }
            ensure_hub(host, &mut state);
            (DIMENSION, ARRIVAL)
        };

        if entity.teleport_to_level(host, dimension, destination, Some([0.0, 0.0])) {
            state.cooldown.insert(uuid, now.saturating_add(100));
        }
    }
}

fn in_twilight(host: &dyn ServerHost, player: mod_api::PlayerRef) -> bool {
    player.dimension(host).is_some_and(|d| {
        d.namespace() == "twilightforest" && d.path() == "twilight_forest"
    })
}

fn is_portal(host: &dyn ServerHost, level: mod_api::LevelRef, pos: [i32; 3], key: BlockKey) -> bool {
    level
        .block_state(host, pos)
        .is_some_and(|state| state.block() == key)
}

/// Build a small stone platform with a two-wide obsidian portal on the first
/// arrival. The chunk may still be unloaded, so we retry until the portal block
/// reads back. The platform also keeps the arrival off a steep hillside.
fn ensure_hub(host: &mut dyn ServerHost, state: &mut PortalState) {
    if state.hub_ready {
        return;
    }
    let Some(level) = host.level(DIMENSION) else {
        return;
    };
    let Some(portal) = host.block_state_id(PORTAL_BLOCK) else {
        return;
    };
    let Some(obsidian) = host.block_state_id("minecraft:obsidian") else {
        return;
    };
    let Some(stone) = host.block_state_id("minecraft:stone") else {
        return;
    };
    let Some(air) = host.block_state_id("minecraft:air") else {
        return;
    };
    let flags = BlockUpdateFlags::NEIGHBORS;

    for x in -2..=7 {
        for z in -2..=2 {
            let _ = level.set_block(host, [x, FLOOR_Y, z], stone, flags);
        }
    }
    for x in -2..=2 {
        for z in -2..=2 {
            for y in FLOOR_Y + 1..=FLOOR_Y + 4 {
                let _ = level.set_block(host, [x, y, z], air, flags);
            }
        }
    }
    for y in FLOOR_Y..=FLOOR_Y + 5 {
        let _ = level.set_block(host, [PORTAL_X - 1, y, PORTAL_Z], obsidian, flags);
        let _ = level.set_block(host, [PORTAL_X + 2, y, PORTAL_Z], obsidian, flags);
    }
    for x in PORTAL_X..=PORTAL_X + 1 {
        let _ = level.set_block(host, [x, FLOOR_Y + 5, PORTAL_Z], obsidian, flags);
        for y in FLOOR_Y + 1..=FLOOR_Y + 4 {
            let _ = level.set_block(host, [x, y, PORTAL_Z], portal, flags);
        }
    }

    state.hub_ready = level
        .block_state(host, [PORTAL_X, FLOOR_Y + 1, PORTAL_Z])
        .is_some_and(|actual| actual.block() == portal.block());
}

/// Spawn one Naga by the hub and keep a custom boss bar in step with it. The
/// original boss spawners are plain blocks in this port, so this is the only
/// boss a player can actually meet here.
fn update_boss(host: &mut dyn ServerHost, state: &mut PortalState) {
    let Some(level) = host.level(DIMENSION) else {
        return;
    };
    if !state.boss_attempted {
        let Some(entity) = level.spawn_mob(
            host,
            "twilightforest:naga",
            [20.5, FLOOR_Y as f64 + 2.0, 0.5],
            SpawnReason::Command,
        ) else {
            return;
        };
        state.boss_attempted = true;
        let bar = host.boss_bar("twilightforest:naga").or_else(|| {
            host.create_boss_bar("twilightforest:naga", Text::literal("Naga"))
                .ok()
                .flatten()
        });
        let Some(bar) = bar else {
            return;
        };
        let max = host
            .mob(entity)
            .and_then(|mob| mob.living().max_health(host))
            .unwrap_or(60.0)
            .ceil() as i32;
        bar.set_max(host, max);
        bar.set_value(host, max);
        bar.set_visible(host, true);
        state.boss = Some((entity, bar));
    }

    let Some((entity, bar)) = state.boss else {
        return;
    };
    let Some(mob) = host.mob(entity) else {
        bar.set_visible(host, false);
        state.boss = None;
        return;
    };
    let living = mob.living();
    let Some(max) = living.max_health(host).filter(|max| *max > 0.0) else {
        bar.set_visible(host, false);
        state.boss = None;
        return;
    };
    let value = living.health(host).unwrap_or(0.0).max(0.0).ceil() as i32;
    bar.set_max(host, max.ceil() as i32);
    bar.set_value(host, value);
    if let Some(players) = level.online_players(host) {
        for player in players {
            bar.add_player(host, player);
        }
    }
}
