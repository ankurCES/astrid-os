//! What the person has left open behind the lock, for one device of theirs. Root writes it into a
//! file once it was allowed, touches that file each second while everything still holds, and takes
//! it away. Whatever is missing, wrong, old or over there means that nothing is open.

use std::cell::RefCell;
use std::fs::File;
use std::io::Read as _;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use serde::de::Error as _;
use serde::{Deserialize, Deserializer};
use serde_json::Value;

use crate::niri::{LockState, Niri};

/// So long after root touched it last, the file says nothing any more. A laptop that works hard can
/// keep root waiting for some seconds.
const OLD: Duration = Duration::from_secs(15);
/// How far two clocks, or two looks at one, may be apart.
const SLACK: Duration = Duration::from_secs(2);
/// Nothing is left open for longer.
const LONGEST: u64 = 12 * 60 * 60;
/// The file is read anew after so long, so nobody goes by one that is older than 250 ms.
const LOOK: Duration = Duration::from_millis(200);

#[derive(Default)]
pub struct Left {
    /// When this lock began. A lock screen that dies and comes back goes on with the same one.
    lock: Option<(Instant, SystemTime)>,
    /// What the file said when it was read last.
    said: RefCell<Option<(Instant, Option<Open>)>>,
    /// Where a test looks for the file. Never the real place.
    #[cfg(test)]
    pub file: Option<PathBuf>,
}

#[derive(Deserialize, Clone)]
pub struct Open {
    /// The device for which it was left open.
    pub id: String,
    #[serde(rename = "name")]
    _name: String,
    /// The only window that is open, or `None` for everything.
    #[serde(deserialize_with = "which")]
    pub window: Option<u64>,
    #[serde(rename = "thing")]
    _thing: String,
    /// Whether the device may also work there.
    pub work: bool,
    since: u64,
    until: u64,
}

/// The number of a window, or `None` for the word `all`.
pub fn which<'de, D: Deserializer<'de>>(from: D) -> Result<Option<u64>, D::Error> {
    match Value::deserialize(from)? {
        Value::String(word) if word == "all" => Ok(None),
        id => id.as_u64().map(Some).ok_or(D::Error::custom("no window")),
    }
}

impl Open {
    pub fn holds(&self, window: Option<u64>) -> bool {
        self.window.is_none() || self.window == window
    }
}

impl Left {
    pub fn lock_begins(&mut self) {
        self.lock = Some((Instant::now(), SystemTime::now()));
    }

    fn file(&self) -> Option<PathBuf> {
        #[cfg(not(test))]
        return Some(PathBuf::from("/run/astrid-root/left.json"));
        #[cfg(test)]
        self.file.clone()
    }
}

impl Niri {
    /// What is open behind the present lock, now.
    pub fn left(&self) -> Option<Open> {
        let left = &self.field.left;
        // The lock has to be on every screen.
        let is_locked = matches!(self.lock_state, LockState::Locked(_));
        let (since, clock) = left.lock.filter(|_| is_locked)?;
        // Escape was held.
        if self.field.ended.is_some_and(|ended| ended > since) {
            return None;
        }
        let mut said = left.said.borrow_mut();
        if said.as_ref().is_none_or(|(when, _)| when.elapsed() > LOOK) {
            *said = Some((Instant::now(), left.file().and_then(|file| read(&file))));
        }
        let open = said.as_ref()?.1.clone()?;

        let now = SystemTime::now().duration_since(UNIX_EPOCH).ok()?;
        let begin = Duration::from_secs(open.since);
        let is_now = begin <= now && now < Duration::from_secs(open.until);
        let is_short = open.until.saturating_sub(open.since) <= LONGEST;
        // It was allowed for this lock and not for one before.
        let is_ours = begin + SLACK >= clock.duration_since(UNIX_EPOCH).ok()?;
        (is_now && is_short && is_ours).then_some(open)
    }
}

fn read(file: &Path) -> Option<Open> {
    let file = File::open(file).ok()?;
    let is_fresh = match file.metadata().ok()?.modified().ok()?.elapsed() {
        Ok(age) => age <= OLD,
        Err(ahead) => ahead.duration() <= SLACK,
    };
    let mut text = String::new();
    file.take(8192).read_to_string(&mut text).ok()?;
    serde_json::from_str(&text).ok().filter(|_| is_fresh)
}
