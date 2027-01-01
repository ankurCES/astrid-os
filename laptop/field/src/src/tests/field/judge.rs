//! The promises of `laptop/field/DESIGN.md`, section 8, that belong to the packages 2, 3 and 4,
//! written from its words by somebody who did not build them.

use super::*;

mod night;
mod reins;
mod sharp;
mod storm;
mod ways;

/// Numbers that look like chance and are the same each time.
struct Chance(u64);

impl Chance {
    fn below(&mut self, end: usize) -> usize {
        self.0 = self.0.wrapping_add(0x9e37_79b9_7f4a_7c15);
        let mut x = self.0;
        x = (x ^ (x >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
        x = (x ^ (x >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
        ((x ^ (x >> 31)) % end as u64) as usize
    }
}

/// The seeds of a random test: a few each time, many with niri's own switch for long tests. A single
/// one is repeated with JUDGE_SEED.
fn seeds(few: u64, many: u64) -> impl Iterator<Item = u64> {
    let is_long = std::env::var_os("RUN_SLOW_TESTS").is_some();
    let one = std::env::var("JUDGE_SEED").ok();
    let one = one.map(|seed| seed.parse().unwrap());
    let first = one.unwrap_or(1);
    let count = if is_long { many } else { few };
    let end = first + if one.is_some() { 1 } else { count };
    (first..end).inspect(|seed| println!("seed {seed}"))
}

/// What one of our actions looks like when it comes over the socket.
fn socket(f: &mut Fixture, text: &str) {
    let action: niri_ipc::Action = serde_json::from_str(text).unwrap();
    f.niri_state()
        .do_action(action.into(), false, InputTime::now());
    f.niri_state().refresh_and_flush_clients();
}

/// A window goes because its program says so.
fn gone(f: &mut Fixture, win: &Win) {
    window(f, win).attach_null();
    window(f, win).commit();
    f.double_roundtrip(win.client);
    f.niri_state().refresh_and_flush_clients();
}

/// Whether the engine has asked for its end.
fn shall_close(f: &mut Fixture, win: &Win) -> bool {
    f.double_roundtrip(win.client);
    window(f, win).close_requested
}

/// What somebody carries, by its title.
fn in_a_hand(f: &mut Fixture) -> Vec<String> {
    let flares = f.niri().layout.workspaces();
    let things = flares.flat_map(|(_, _, ws)| {
        let carried = move |x: &&Mapped| ws.field().in_hand(&x.window).is_some();
        ws.windows().filter(carried).map(title)
    });
    things.collect()
}
