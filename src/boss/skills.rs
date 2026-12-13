//! The boss moves a `GoalSpec` set cannot say: summons and thrown attacks.
//!
//! `GoalSpec` names a vanilla goal with its parameters, so it covers "walk at
//! the player and bite" but not "every ten seconds, put a minion on the
//! ground" or "throw a fireball". Those are code on a timer, and the engine
//! gives a mod the pieces: `server_tick` runs every tick, `summon` spawns any
//! entity from a compound as `/summon` does, `mob_target` reads who the boss
//! has picked, and `entity_position` reads the field. So each skill here is a
//! small clock.
//!
//! Clocks are keyed by the boss's entity id and kept in the mod. A boss that
//! dies, unloads or leaves takes its clock with it on the next sweep; nothing
//! is saved, which matches goals: after a reload the fight starts over.

use std::cell::RefCell;
use std::collections::HashMap;

use mod_api::{Compound, ServerHost, Tag};

/// One boss's timer.
#[derive(Clone, Copy, Debug)]
struct Clock {
    /// Ticks since the boss was first seen.
    ticks: u32,
}

thread_local! {
    /// Every boss this module has seen join: its id, its type and the level it
    /// joined. The tick sweep walks this instead of the level's entity list.
    static SEEN: RefCell<Vec<(u32, String, String)>> = RefCell::new(Vec::new());
    /// One clock per boss, by entity id.
    static CLOCKS: RefCell<HashMap<u32, Clock>> = RefCell::new(HashMap::new());
    /// The minions each lich has out, by the lich's entity id. Only the ones
    /// this module summoned are here, so a minion the player killed drops out
    /// of the count and the lich refills.
    static MINIONS: RefCell<HashMap<u32, Vec<u32>>> = RefCell::new(HashMap::new());
}

/// Records a boss that just joined, so the tick sweep finds it.
pub(crate) fn remember(id: u32, kind: &str, dimension: &str) {
    SEEN.with(|seen| {
        let mut seen = seen.borrow_mut();
        if let Some(entry) = seen.iter_mut().find(|(seen_id, _, _)| *seen_id == id) {
            entry.1.clear();
            entry.1.push_str(kind);
            entry.2.clear();
            entry.2.push_str(dimension);
            return;
        }
        seen.push((id, kind.to_owned(), dimension.to_owned()));
    });
}

/// Every boss this module has seen join, as `(id, kind)`.
pub(crate) fn registered() -> Vec<(u32, String)> {
    SEEN.with(|seen| {
        seen.borrow()
            .iter()
            .map(|(id, kind, _)| (*id, kind.clone()))
            .collect()
    })
}

/// The level a remembered boss joined, if it is still remembered.
pub(crate) fn dimension_of(id: u32) -> Option<String> {
    SEEN.with(|seen| {
        seen.borrow()
            .iter()
            .find(|(seen_id, _, _)| *seen_id == id)
            .map(|(_, _, dimension)| dimension.clone())
    })
}

/// Drops a boss that is gone, so its id cannot be reused with a stale clock.
pub(crate) fn forget(boss: u32) {
    SEEN.with(|seen| {
        seen.borrow_mut().retain(|(id, _, _)| *id != boss);
    });
    CLOCKS.with(|c| {
        c.borrow_mut().remove(&boss);
    });
    MINIONS.with(|m| {
        m.borrow_mut().remove(&boss);
    });
}

/// What a skill needs to know about the boss and its quarry.
pub(crate) struct Field {
    /// The boss's own id.
    pub boss: u32,
    /// Its position.
    pub at: [f64; 3],
    /// The player the boss has picked, when its target selector has one.
    pub target_at: Option<[f64; 3]>,
    /// The level the boss is in.
    pub dimension: String,
}

/// Ticks between one Lich summon and the next.
const LICH_SUMMON: u32 = 200;
/// The most minions one Lich keeps at once.
const LICH_MINIONS: usize = 4;
/// Ticks between one Ur-Ghast fireball and the next.
const GHAST_FIRE: u32 = 60;
/// Ticks between one Snow Queen ice volley and the next.
const QUEEN_VOLLEY: u32 = 80;

/// Runs one tick of `kind`'s skills.
pub(crate) fn step(host: &mut dyn ServerHost, kind: &str, field: &Field) -> bool {
    // Bump the clock entirely inside the closure: a `RefMut` cannot outlive it.
    let ticks = CLOCKS.with(|c| {
        let mut clocks = c.borrow_mut();
        let clock = clocks.entry(field.boss).or_insert(Clock { ticks: 0 });
        clock.ticks = clock.ticks.saturating_add(1);
        clock.ticks
    });

    match kind {
        "twilightforest:lich" => lich(host, field, ticks),
        "twilightforest:ur_ghast" => ur_ghast(host, field, ticks),
        "twilightforest:snow_queen" => snow_queen(host, field, ticks),
        _ => {}
    }
    true
}

/// Summons a lich minion beside the Lich when its clock is due and the field
/// is thin.
fn lich(host: &mut dyn ServerHost, field: &Field, ticks: u32) {
    if ticks % LICH_SUMMON != 0 {
        return;
    }
    // Drop the minions that are gone, so what is left is what is still
    // standing: `entity` answers None for an id the level no longer holds.
    let alive = MINIONS.with(|m| {
        let minions = m.borrow();
        minions.get(&field.boss).cloned().unwrap_or_default()
    });
    let alive: Vec<u32> = alive
        .into_iter()
        .filter(|id| host.entity(*id).is_some())
        .collect();
    if alive.len() >= LICH_MINIONS {
        MINIONS.with(|m| {
            m.borrow_mut().insert(field.boss, alive);
        });
        return;
    }
    // One beside the boss, not inside it.
    let spot = [field.at[0] + 1.5, field.at[1], field.at[2] + 1.5];
    let spawned = host.summon(
        &field.dimension,
        "twilightforest:lich_minion",
        spot,
        Compound::default(),
    );
    let mut alive = alive;
    alive.extend(spawned);
    MINIONS.with(|m| {
        m.borrow_mut().insert(field.boss, alive);
    });
}

/// Drops a fireball on the player from above, as the original's heads do.
fn ur_ghast(host: &mut dyn ServerHost, field: &Field, ticks: u32) {
    if ticks % GHAST_FIRE != 0 {
        return;
    }
    let Some(target_at) = field.target_at else {
        return;
    };
    // A small fireball spawned just under the ghast, aimed at the player. Its
    // motion is set through the compound, so the engine's own projectile tick
    // carries it: no per-tick steering here.
    let from = [field.at[0], field.at[1] - 1.0, field.at[2]];
    let motion = aim(from, target_at, 0.1);
    // A fireball steers by `power` — the direction its own tick accelerates
    // in — and starts where `Motion` puts it, so it wants both.
    let nbt = shot(&motion, true);
    let _ = host.summon(&field.dimension, "minecraft:small_fireball", from, nbt);
}

/// Throws a fan of snowballs toward the player.
fn snow_queen(host: &mut dyn ServerHost, field: &Field, ticks: u32) {
    if ticks % QUEEN_VOLLEY != 0 {
        return;
    }
    let Some(target_at) = field.target_at else {
        return;
    };
    let from = [field.at[0], field.at[1] + 1.5, field.at[2]];
    let base = aim(from, target_at, 0.1);
    // Three shots: straight on, and one each side of it.
    for spread in [-0.12, 0.0, 0.12] {
        let motion = [base[0] + spread, base[1], base[2] + spread];
        let nbt = shot(&motion, false);
        let _ = host.summon(&field.dimension, "minecraft:snowball", from, nbt);
    }
}

/// The compound a thrown shot is spawned with.
///
/// `Motion` is what every entity's own load reads, so it is what throws a
/// snowball; a fireball also steers by `power`, the vector its tick
/// accelerates along, so it gets that too.
fn shot(motion: &[f64; 3], steers: bool) -> Compound {
    let vec = || {
        Tag::List(vec![
            Tag::Double(motion[0].to_bits()),
            Tag::Double(motion[1].to_bits()),
            Tag::Double(motion[2].to_bits()),
        ])
    };
    let mut entries: Vec<(&str, Tag)> = vec![("Motion", vec())];
    if steers {
        entries.push(("power", vec()));
    }
    Compound::try_from(Tag::compound(entries)).unwrap_or_default()
}

/// A unit direction from `from` to `to`, scaled by `speed`, with a fixed
/// vertical lift so a thrown shot arcs instead of sliding flat.
fn aim(from: [f64; 3], to: [f64; 3], speed: f64) -> [f64; 3] {
    let dx = to[0] - from[0];
    let dy = to[1] - from[1];
    let dz = to[2] - from[2];
    let len = (dx * dx + dy * dy + dz * dz).sqrt();
    if len < 1e-6 {
        return [0.0, 0.0, 0.0];
    }
    [
        dx / len * speed,
        dy / len * speed + 0.05,
        dz / len * speed,
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn aim_points_at_the_target_and_arcs_up() {
        let shot = aim([0.0, 64.0, 0.0], [10.0, 64.0, 0.0], 0.1);
        assert!(shot[0] > 0.0, "moves toward the target");
        assert!(shot[1] > 0.0, "lifts above the line");
        assert_eq!(shot[2], 0.0);
    }

    #[test]
    fn aim_at_itself_draws_nothing() {
        let shot = aim([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 0.1);
        assert_eq!(shot, [0.0, 0.0, 0.0]);
    }

    #[test]
    fn aim_is_length_bounded_by_speed_plus_lift() {
        let shot = aim([0.0, 0.0, 0.0], [100.0, 0.0, 0.0], 0.1);
        let len = (shot[0] * shot[0] + shot[1] * shot[1] + shot[2] * shot[2]).sqrt();
        assert!(len < 0.2, "a thrown shot stays slow: {len}");
    }
}
