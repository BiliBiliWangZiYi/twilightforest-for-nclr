//! The eight map items are compasses in this port: rather than drawing a real
//! map (the engine has no map-rendering API), a held map points at the nearest
//! tower and shows its distance.
//!
//! `LevelRef::find_nearest_structure` is server-only, so the server locates the
//! tower and sends its position to the owning client as a small payload.

use mod_api::{
    ClientHost, GuiRenderPostEvent, IPayloadContext, PayloadCodec, PayloadId, Registrar, ServerHost,
    ServerTickEvent, StructureSearch, ToClient,
};

/// The structures a map points at.
const TOWERS: &[&str] = &[
    "twilightforest:dark_tower",
    "twilightforest:lich_tower",
    "twilightforest:mushroom_tower",
];

/// How often the server re-locates a tower, in ticks (5 s).
const SEARCH_INTERVAL: u64 = 100;

/// The map items that act as compasses.
const MAP_ITEMS: &[&str] = &[
    "twilightforest:magic_map",
    "twilightforest:filled_magic_map",
    "twilightforest:magic_map_focus",
    "twilightforest:maze_map",
    "twilightforest:filled_maze_map",
    "twilightforest:maze_map_focus",
    "twilightforest:ore_map",
    "twilightforest:filled_ore_map",
];

/// The nearest tower's id and position, last reported to this client.
#[derive(Clone, Debug, PartialEq, PayloadCodec)]
struct TowerSync {
    id: String,
    x: i32,
    y: i32,
    z: i32,
}

/// The last tower the server sent, read by the client HUD.
static TOWER: std::sync::Mutex<Option<TowerSync>> = std::sync::Mutex::new(None);

#[derive(Default)]
pub struct SharedState {
    token: std::sync::Mutex<Option<ToClient<TowerSync>>>,
    tick: std::sync::Mutex<u64>,
}

/// Register the to-client payload and store its send token on `state`.
pub fn register(state: &SharedState, registrar: &mut dyn Registrar) {
    let token = registrar
        .payload_handlers()
        .registrar("1")
        .play_to_client_typed::<TowerSync>(
            PayloadId("twilightforest:tower".into()),
            |value, _: &mut dyn IPayloadContext| {
                *TOWER.lock().unwrap() = Some(value);
                Ok(())
            },
        );
    *state.token.lock().unwrap() = Some(token);
}

/// Server: locate the nearest tower for every player and send it.
pub fn on_server_tick(host: &mut dyn ServerHost, _: &mut ServerTickEvent<'_>, state: &SharedState) {
    let mut tick = state.tick.lock().unwrap();
    *tick += 1;
    if *tick % SEARCH_INTERVAL != 0 {
        return;
    }
    drop(tick);
    for player in host.players().server_players() {
        let Some(level) = player.level(host) else {
            continue;
        };
        let entity: mod_api::EntityRef = player.into();
        let Some(pos) = entity.position(host) else {
            continue;
        };
        let origin = [pos[0] as i32, pos[1] as i32, pos[2] as i32];
        let search = StructureSearch::new(origin, StructureSearch::MAX_RADIUS);
        let mut best: Option<(i64, TowerSync)> = None;
        for tower in TOWERS {
            let Some(result) = level.find_nearest_structure(host, tower, search.clone()) else {
                continue;
            };
            let p = result.position;
            let dist = dx_dz(origin, p);
            if best.as_ref().is_none_or(|(d, _)| dist < *d) {
                best = Some((
                    dist,
                    TowerSync {
                        id: tower.to_string(),
                        x: p[0],
                        y: p[1],
                        z: p[2],
                    },
                ));
            }
        }
        if let Some((_, value)) = best {
            // Never hold the token lock across a host call, and never lock it
            // twice: this wasm runtime panics on recursive locks.
            let guard = state.token.lock().unwrap();
            if let Some(token) = guard.as_ref() {
                let _ = token.send(host, player, &value);
            }
        }
    }
}

fn dx_dz(a: [i32; 3], b: [i32; 3]) -> i64 {
    let dx = (a[0] - b[0]) as i64;
    let dz = (a[2] - b[2]) as i64;
    dx * dx + dz * dz
}

/// Client: while a map is held, draw a compass arrow and the distance.
pub fn on_gui_render(host: &dyn ClientHost, event: &mut GuiRenderPostEvent<'_>) {
    if event.gui_hidden || !host.playing() {
        return;
    }
    let Some(camera) = host.camera_entity() else {
        return;
    };
    let Some(living) = host.living(camera) else {
        return;
    };
    let Some(held) = living.hand_item(host, mod_api::Hand::Main) else {
        return;
    };
    let id = held.item().id(host);
    if !MAP_ITEMS.contains(&id.as_str()) {
        return;
    }
    let Some(tower) = TOWER.lock().unwrap().clone() else {
        return;
    };
    let Some(pos) = camera.position(host) else {
        return;
    };
    let Some(rotation) = camera.rotation(host) else {
        return;
    };
    let dx = tower.x as f64 - pos[0];
    let dz = tower.z as f64 - pos[2];
    let distance = (dx * dx + dz * dz).sqrt() as i64;
    // Yaw is in radians; the arrow glyph is chosen from the bearing relative
    // to the direction the player faces (screen up).
    let bearing = dx.atan2(dz) - rotation[0] as f64;
    let name = tower.id.strip_prefix("twilightforest:").unwrap_or(&tower.id);
    let text = format!("{name}: {distance} m");

    let size = event.batch.size();
    let cx = size[0] / 2.0;
    let cy = size[1] - 58.0;
    event.batch.fill([cx - 52.0, cy - 14.0, 104.0, 30.0], 0xb0_10_10_10);
    event.batch.text(&text, [cx - 46.0, cy - 10.0], 0xff_ff_ff_ff, true);
    // Eight-way compass rose: screen up is the direction the player faces.
    let dir = ((bearing / std::f64::consts::PI * 4.0).round() as i64).rem_euclid(8);
    let arrow = [
        "↑", "↗", "→", "↘", "↓", "↙", "←", "↖",
    ][dir as usize];
    event.batch.text(arrow, [cx - 4.0, cy + 3.0], 0xff_ff_d7_00, true);
}
