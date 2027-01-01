//! Settings of the field, `layout { field { } }`. Without this section the layout is niri's own.

use regex::Regex;

use crate::utils::{MergeWith, RegexEq};
use crate::FloatOrInt;

#[derive(Debug, Clone, PartialEq)]
pub struct Field {
    /// Width of the middle, as a part of the screen.
    pub middle: f64,
    /// Largest width of a column, in logical pixels.
    pub column: f64,
    /// Frame signals a second for a program at rest.
    pub rest_rate: f64,
    /// Size of a thing that is read at rest.
    pub read_size: ReadSize,
    /// App ids of the programs that are read at rest from the start.
    pub read_at_rest: RegexEq,
    /// Program that is started when a hold of Astrid ends.
    pub let_go: String,
    /// Program that is started when Escape was held for a second.
    pub halt: String,
}

impl Default for Field {
    fn default() -> Self {
        Self {
            middle: 0.62,
            column: 420.,
            rest_rate: 60.,
            read_size: ReadSize {
                width: 500,
                height: 370,
            },
            read_at_rest: RegexEq(Regex::new("^(foot|astrid-piece)").unwrap()),
            let_go: String::from("/usr/lib/astrid/let-go"),
            halt: String::from("/usr/lib/astrid/halt"),
        }
    }
}

#[derive(knuffel::Decode, Debug, Clone, Copy, PartialEq, Eq)]
pub struct ReadSize {
    #[knuffel(argument)]
    pub width: u16,
    #[knuffel(argument)]
    pub height: u16,
}

#[derive(knuffel::Decode, Debug, Default, Clone, PartialEq)]
pub struct FieldPart {
    #[knuffel(child, unwrap(argument))]
    pub middle: Option<FloatOrInt<0, 1>>,
    #[knuffel(child, unwrap(argument))]
    pub column: Option<FloatOrInt<1, 65535>>,
    #[knuffel(child, unwrap(argument))]
    pub rest_rate: Option<FloatOrInt<1, 1000>>,
    #[knuffel(child)]
    pub read_size: Option<ReadSize>,
    #[knuffel(child, unwrap(argument, str))]
    pub read_at_rest: Option<RegexEq>,
    #[knuffel(child, unwrap(argument))]
    pub let_go: Option<String>,
    #[knuffel(child, unwrap(argument))]
    pub halt: Option<String>,
}

impl MergeWith<FieldPart> for Field {
    fn merge_with(&mut self, part: &FieldPart) {
        merge!((self, part), middle, column, rest_rate);
        merge_clone!((self, part), read_size, read_at_rest, let_go, halt);
    }
}

// The section itself is the switch: naming it turns the field on.
impl MergeWith<FieldPart> for Option<Field> {
    fn merge_with(&mut self, part: &FieldPart) {
        self.get_or_insert_with(Field::default).merge_with(part);
    }
}

#[cfg(test)]
mod tests {
    use niri_ipc::field::What;
    use pretty_assertions::assert_eq;

    use super::*;
    use crate::{Action, BoundAction, Config};

    fn field(text: &str) -> Option<Field> {
        Config::parse_mem(text).unwrap().layout.field
    }

    #[test]
    fn section_is_the_switch() {
        assert_eq!(field(""), None);
        assert_eq!(field("layout { gaps 14; }"), None);
        assert_eq!(field("layout { field { }; }"), Some(Field::default()));

        // The text of the design, with the built-in numbers.
        let text = r#"layout {
            field {
                middle 0.62; column 420; rest-rate 60
                read-size 500 370; read-at-rest "^(foot|astrid-piece)"
                let-go "/usr/lib/astrid/let-go"; halt "/usr/lib/astrid/halt"
            }
        }"#;
        assert_eq!(field(text), Some(Field::default()));
    }

    #[test]
    fn settings() {
        let changed = Field {
            middle: 0.5,
            read_size: ReadSize {
                width: 640,
                height: 480,
            },
            ..Field::default()
        };
        assert_eq!(
            field("layout { field { middle 0.5; read-size 640 480; }; }"),
            Some(changed)
        );

        for wrong in [
            "middle 62",
            "column 0",
            "rest-rate 0",
            "read-at-rest \"(\"",
            "midle 0.5",
        ] {
            assert!(Config::parse_mem(&format!("layout {{ field {{ {wrong}; }}; }}")).is_err());
        }
    }

    #[test]
    fn action() {
        let config = Config::parse_mem(r#"binds { Mod+Tab { field "tab"; }; }"#).unwrap();
        assert_eq!(
            config.binds.0[0].action,
            BoundAction::Press(Action::Field(What::Tab, None, None))
        );
        assert!(Config::parse_mem(r#"binds { Mod+Tab { field "tap"; }; }"#).is_err());
    }
}
