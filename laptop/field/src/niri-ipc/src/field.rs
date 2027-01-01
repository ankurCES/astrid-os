//! The field: words of the action [`Action::Field`](crate::Action::Field), and what the event
//! [`Event::FieldChanged`] says.

use std::fmt;
use std::str::FromStr;

use serde::de::value::Error;
use serde::de::IntoDeserializer as _;
use serde::{Deserialize, Serialize};

use crate::state::EventStreamStatePart;
use crate::Event;

/// What the field shall do. Written as in the config: `tab-back`, `home-1`.
///
/// "Thing" is a window that has a home, "Flare" is a workspace. Without an id a word means the
/// thing with the keyboard.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq, Eq)]
#[cfg_attr(feature = "json-schema", derive(schemars::JsonSchema))]
#[serde(rename_all = "kebab-case")]
pub enum What {
    /// Bring in the thing used before; pressed again while Super is down, the one before that.
    Tab,
    /// The same walk, the other way.
    TabBack,
    /// Bring in the thing at the same height in the left column.
    Left,
    /// Bring in the thing at the same height in the right column.
    Right,
    /// Bring in the thing above in the column.
    Up,
    /// Bring in the thing below in the column.
    Down,
    /// Exchange homes with the left column, or push a dialog.
    ToLeft,
    /// Exchange homes with the right column, or push a dialog.
    ToRight,
    /// Exchange homes with the thing above, or push a dialog.
    ToUp,
    /// Exchange homes with the thing below, or push a dialog.
    ToDown,
    /// Bring in the thing with this number.
    #[serde(rename = "home-1")]
    Home1,
    /// Bring in the thing with this number.
    #[serde(rename = "home-2")]
    Home2,
    /// Bring in the thing with this number.
    #[serde(rename = "home-3")]
    Home3,
    /// Bring in the thing with this number.
    #[serde(rename = "home-4")]
    Home4,
    /// Bring in the thing with this number.
    #[serde(rename = "home-5")]
    Home5,
    /// Bring in the thing with this number.
    #[serde(rename = "home-6")]
    Home6,
    /// Bring in the thing with this number.
    #[serde(rename = "home-7")]
    Home7,
    /// Bring in the thing with this number.
    #[serde(rename = "home-8")]
    Home8,
    /// Bring in the thing with this number.
    #[serde(rename = "home-9")]
    Home9,
    /// Put the thing `id`, or else the one used before, beside the middle; again: undo.
    Pair,
    /// The same for the thing under the pointer. On a single middle: `wide`.
    PairHere,
    /// Give the middle the whole width; again: undo.
    Wide,
    /// Close what is under the pointer once the button was held for half a second.
    HoldClose,
    /// Give the thing the home, or the dialog the offset, that stands in `to`.
    Home,
    /// Read the thing while it rests; again: undo.
    Read,
    /// One distance further away.
    Further,
    /// One distance closer.
    Closer,
    /// From afar: back to where you were.
    Back,
    /// Go to the empty Flare at the end.
    NewFlare,
    /// Put the Flare `id`, or else the present one, out of sight and close it 10 s later.
    DeleteFlare,
    /// Bring back the Flare that is being deleted.
    UndeleteFlare,
    /// One tick of a movement with two fingers. The whole movement counts as one `further`.
    ScrollFurther,
    /// One tick of a movement with two fingers. The whole movement counts as one `closer`.
    ScrollCloser,
    /// Astrid asks for the window `id`.
    Hold,
    /// End her hold.
    LetGo,
    /// End her hold and everything else that she does. Every new hold is refused until that is
    /// done.
    Stop,
    /// Hands-free speech, on or off. Only a real key can say this, never a program.
    Free,
    /// Write the numbers of the last frames into the log.
    Meter,
    /// Call the door: somebody may work here from outside. Who and where, only the door says.
    Guest,
}

impl What {
    /// The number in `home-1` to `home-9`.
    pub fn number(self) -> Option<u8> {
        let first = Self::Home1 as u8;
        (first..=Self::Home9 as u8)
            .contains(&(self as u8))
            .then(|| self as u8 - first + 1)
    }
}

impl FromStr for What {
    type Err = Error;

    // The list of words stands only once, above. A wrong word is answered with all of them.
    fn from_str(s: &str) -> Result<Self, Self::Err> {
        Self::deserialize(s.into_deserializer())
    }
}

/// Column in which a thing rests.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Side {
    /// Left of the middle.
    Left,
    /// Right of the middle.
    Right,
}

impl Side {
    /// The column on the other side of the middle.
    pub fn other(self) -> Self {
        match self {
            Self::Left => Self::Right,
            Self::Right => Self::Left,
        }
    }
}

/// The fixed place of a thing. As text the uppermost is 1: `left:1`.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq, Eq)]
#[cfg_attr(
    feature = "json-schema",
    derive(schemars::JsonSchema),
    schemars(with = "String")
)]
#[serde(try_from = "String", into = "String")]
pub struct Home {
    /// The column.
    pub side: Side,
    /// How many homes are above it in the column. From outside it can lie below the last one.
    pub index: usize,
}

impl fmt::Display for Home {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        let side = match self.side {
            Side::Left => "left",
            Side::Right => "right",
        };
        write!(f, "{side}:{}", self.index.saturating_add(1))
    }
}

impl FromStr for Home {
    type Err = &'static str;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        const ERR: &str = r#"invalid home, must be like "left:1" or "right:2""#;

        let (side, place) = s.split_once(':').ok_or(ERR)?;
        let side = match side {
            "left" => Side::Left,
            "right" => Side::Right,
            _ => return Err(ERR),
        };
        let place: usize = place.parse().map_err(|_| ERR)?;
        let index = place.checked_sub(1).ok_or(ERR)?;
        Ok(Self { side, index })
    }
}

impl TryFrom<String> for Home {
    type Error = &'static str;

    fn try_from(s: String) -> Result<Self, Self::Error> {
        s.parse()
    }
}

impl From<Home> for String {
    fn from(home: Home) -> Self {
        home.to_string()
    }
}

/// Where [`What::Home`] puts a thing or a dialog. As text: `left:2`, or `x,y` such as `48,-20`.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq)]
#[cfg_attr(
    feature = "json-schema",
    derive(schemars::JsonSchema),
    schemars(with = "String")
)]
#[serde(try_from = "String", into = "String")]
pub enum To {
    /// Home of a thing; the one that lives there gets the old home.
    Home(Home),
    /// How far the middle of a dialog is from the middle of its window, in logical pixels.
    Offset {
        /// To the right.
        x: f64,
        /// Down.
        y: f64,
    },
}

impl fmt::Display for To {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        match self {
            Self::Home(home) => home.fmt(f),
            Self::Offset { x, y } => write!(f, "{x},{y}"),
        }
    }
}

impl FromStr for To {
    type Err = &'static str;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let Some((x, y)) = s.split_once(',') else {
            return s.parse().map(Self::Home);
        };

        // "inf" and "NaN" are numbers for Rust, but no places.
        let number = |s: &str| s.trim().parse().ok().filter(|v: &f64| v.is_finite());
        match (number(x), number(y)) {
            (Some(x), Some(y)) => Ok(Self::Offset { x, y }),
            _ => Err(r#"invalid offset, must be like "48,-20""#),
        }
    }
}

impl TryFrom<String> for To {
    type Error = &'static str;

    fn try_from(s: String) -> Result<Self, Self::Error> {
        s.parse()
    }
}

impl From<To> for String {
    fn from(to: To) -> Self {
        to.to_string()
    }
}

/// The present state of the field. Places are final ones, never those of a movement.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq)]
#[cfg_attr(feature = "json-schema", derive(schemars::JsonSchema))]
pub struct Field {
    /// 0: in a Flare, 1: all Flares, 2: the world.
    pub distance: u8,
    /// Id of the window that Astrid holds.
    pub held: Option<u64>,
    /// Whether every hold is refused, see [`What::Stop`].
    pub stopped: bool,
    /// Whether something moves.
    pub moving: bool,
    /// Whether names and numbers shall be shown, because Super is held.
    pub names: bool,
    /// Whether Super+Space is held, so the person speaks to Astrid. After an update the engine
    /// that still runs may not know it.
    #[serde(default)]
    pub talk: bool,
    /// Who works here from outside. Nobody is said as well, or nobody could tell this engine from
    /// one that lets none in.
    #[serde(default)]
    pub guest: Option<Guest>,
    /// The Flares of all screens.
    pub flares: Vec<Flare>,
}

/// Somebody works in windows from another device of the person.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq)]
#[cfg_attr(feature = "json-schema", derive(schemars::JsonSchema))]
pub struct Guest {
    /// Id of the thing that gets their keys. None if there is none, or if it is private.
    pub window: Option<u64>,
    /// The name of the device.
    pub name: String,
    /// Whether their keys get there now.
    pub state: GuestState,
}

/// What becomes of the keys of a [`Guest`].
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq, Eq)]
#[cfg_attr(feature = "json-schema", derive(schemars::JsonSchema))]
#[serde(rename_all = "kebab-case")]
pub enum GuestState {
    /// They get there.
    Works,
    /// They are thrown away for now.
    Waits,
}

/// A Flare.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq)]
#[cfg_attr(feature = "json-schema", derive(schemars::JsonSchema))]
pub struct Flare {
    /// Id of its workspace.
    pub workspace: u64,
    /// Where it stands on its screen at the present distance.
    pub rect: Rect,
    /// Whether it is being deleted and can still be brought back.
    pub deleted: bool,
    /// Ids of the one or two things in the middle, from left to right.
    pub middle: Vec<u64>,
    /// Whether the middle has the whole width.
    pub wide: bool,
    /// All things, by column and from top to bottom.
    pub things: Vec<Thing>,
}

/// A window that has a home.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq)]
#[cfg_attr(feature = "json-schema", derive(schemars::JsonSchema))]
pub struct Thing {
    /// Id of the window.
    pub id: u64,
    /// Its home, also while it is in the middle.
    pub home: Home,
    /// Its number for Super+1 to 9. There is none from the tenth on.
    pub number: Option<u8>,
    /// Where the window is drawn, without its dialogs, counted from the corner of its Flare at
    /// distance 0.
    pub rect: Rect,
    /// Drawn size divided by the size of the window.
    pub zoom: f64,
    /// Whether it has the size for reading at rest.
    pub read: bool,
}

/// A rectangle in logical pixels.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq)]
#[cfg_attr(feature = "json-schema", derive(schemars::JsonSchema))]
pub struct Rect {
    /// Left edge.
    pub x: f64,
    /// Upper edge.
    pub y: f64,
    /// Width.
    pub width: f64,
    /// Height.
    pub height: f64,
}

/// The field's state communicated over the event stream.
#[derive(Debug, Default)]
pub struct FieldState {
    /// The last state. `None` while the field is off: then nobody is told about it.
    pub field: Option<Field>,
}

impl EventStreamStatePart for FieldState {
    fn replicate(&self) -> Vec<Event> {
        self.field
            .iter()
            .cloned()
            .map(Event::FieldChanged)
            .collect()
    }

    fn apply(&mut self, event: Event) -> Option<Event> {
        match event {
            Event::FieldChanged(field) => self.field = Some(field),
            event => return Some(event),
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Action;

    fn field_action(json: &str) -> Result<(What, Option<u64>, Option<To>), serde_json::Error> {
        match serde_json::from_str(&format!(r#"{{"Field":{json}}}"#))? {
            Action::Field { what, id, to } => Ok((what, id, to)),
            _ => unreachable!(),
        }
    }

    #[test]
    fn words() {
        // Every word of the design, sections 1, 7.1 and 7.2. The answer to a wrong word lists the
        // same ones, so none can be added or lost without a look at this line.
        let words = "tab tab-back left right up down to-left to-right to-up to-down home-1 home-2 \
            home-3 home-4 home-5 home-6 home-7 home-8 home-9 pair pair-here wide hold-close home \
            read further closer back new-flare delete-flare undelete-flare scroll-further \
            scroll-closer hold let-go stop free meter guest";
        let mut numbers = vec![];
        for word in words.split_whitespace() {
            let what: What = word.parse().unwrap();
            assert_eq!(serde_json::to_string(&what).unwrap(), format!("\"{word}\""));
            numbers.extend(what.number());
        }
        assert_eq!(numbers, [1, 2, 3, 4, 5, 6, 7, 8, 9]);

        let err = "home-0".parse::<What>().unwrap_err().to_string();
        let listed: Vec<_> = err.split('`').skip(3).step_by(2).collect();
        assert_eq!(
            listed.join(" "),
            words.split_whitespace().collect::<Vec<_>>().join(" ")
        );
    }

    #[test]
    fn action() {
        let left = To::Home(Home {
            side: Side::Left,
            index: 1,
        });
        let push = To::Offset { x: 48., y: -20.5 };
        for (json, action) in [
            (r#"{"what":"pair"}"#, (What::Pair, None, None)),
            (
                r#"{"what":"home","id":7,"to":"left:2"}"#,
                (What::Home, Some(7), Some(left)),
            ),
            (
                r#"{"what":"home","to":"48, -20.5"}"#,
                (What::Home, None, Some(push)),
            ),
        ] {
            assert_eq!(field_action(json).unwrap(), action);
        }

        // What a program can send must end here and not in the engine.
        for to in [
            "", "left", "left:0", "left:-1", "up:1", "NaN,0", "0,inf", "1e999,0", "1,2,3",
        ] {
            field_action(&format!(r#"{{"what":"home","to":"{to}"}}"#)).unwrap_err();
        }
        field_action(r#"{"what":"explode"}"#).unwrap_err();
    }

    #[test]
    fn event() {
        let json = r#"{"FieldChanged":{"distance":0,"held":null,"stopped":false,"moving":true,"names":false,"talk":false,"guest":{"window":7,"name":"Phone","state":"waits"},"flares":[{"workspace":3,"rect":{"x":0.0,"y":0.0,"width":1707.0,"height":1067.0},"deleted":false,"middle":[7],"wide":false,"things":[{"id":7,"home":"left:1","number":1,"rect":{"x":325.0,"y":21.0,"width":1056.0,"height":984.0},"zoom":1.0,"read":false}]}]}}"#;
        let event: Event = serde_json::from_str(json).unwrap();

        let mut state = FieldState::default();
        assert!(state.replicate().is_empty());
        assert!(state.apply(Event::ScreenTaken { pid: 1 }).is_some());
        assert!(state.apply(event).is_none());
        assert_eq!(serde_json::to_string(&state.replicate()[0]).unwrap(), json);

        // An engine from before the last two, and what this one says when nobody is there.
        let guest = r#""guest":{"window":7,"name":"Phone","state":"waits"}"#;
        let old = json.replace(r#""talk":false,"#, "");
        let old = old.replace(&format!("{guest},"), "");
        assert!(state.apply(serde_json::from_str(&old).unwrap()).is_none());
        let nobody = json.replace(guest, r#""guest":null"#);
        assert_eq!(
            serde_json::to_string(&state.replicate()[0]).unwrap(),
            nobody
        );
    }
}
