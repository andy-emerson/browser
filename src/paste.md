# Paste: what may be pasted into a terminal

A terminal entry runs a real shell (D11). Pasting into it is a common way to
be tricked: text copied from a web page can hold more than it shows, and a
shell runs whatever reaches it. This module decides whether a paste may reach
the shell at all (D36). The terminal view sends a paste to Rust as its own
message (`TerminalMessage::Paste` in `ipc.md`), separately from keystrokes, and
`main.rs` asks `check` about it before writing anything to the shell.

The rules are:

- **A paste never runs anything.** A paste holding a line break is refused,
  because the shell would treat the line break as Enter and run the text
  before the user had a chance to read it.
- **A paste shows everything it does.** Text with control characters, or with
  characters that are invisible, reorder the text around them, or look like
  an ordinary space, is refused.
- Tab is the only control character allowed.

Accepted text is sent to the shell exactly as it is, as if typed. Bracketed
paste (the terminal convention of wrapping a paste in escape sequences so the
shell knows it was pasted) is not used: the shell gets plain text. Since an
accepted paste has no line break, the user still has to press Enter to run it.

The module refuses rather than cleans: it never strips the offending
characters and sends the rest, so what reaches the shell is always exactly
the text that was pasted.

## Why a paste is refused

A refusal names one of three reasons, carrying the offending character where
there is one:

- `LineBreak`: a newline or carriage return, or one of the other characters
  that end a line (listed in `check` below). This would run the paste.
- `ControlCharacter`: a control character other than tab, such as escape.
- `HiddenCharacter`: a character that takes up no space, reorders text, or
  looks like an ordinary space but isn't one.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refusal {
    LineBreak,
    ControlCharacter(char),
    HiddenCharacter(char),
}
```

Each refusal has a message for the user, which `main.rs` shows as a notice in
the terminal view. The messages for characters name the character by its code
point (`U+001B`), since by definition the user can't see it.

```rust
impl Refusal {
    pub fn message(&self) -> String {
        match self {
            Refusal::LineBreak => {
                "Paste refused: it contains a line break, which would run it. Paste one line at a time.".to_string()
            }
            Refusal::ControlCharacter(c) => {
                format!("Paste refused: it contains a hidden control character (U+{:04X}).", *c as u32)
            }
            Refusal::HiddenCharacter(c) => {
                format!("Paste refused: it contains an invisible or look-alike character (U+{:04X}).", *c as u32)
            }
        }
    }
}
```

## Hidden characters

`is_hidden` lists the characters that are invisible, change how the text
around them displays, or look like a plain space. It is a hand-kept list of
code points and ranges, each labelled with what it is. It covers:

- spaces other than the plain space (no-break, en, em, thin, ideographic and
  the rest), which can make an argument look like two when it is one, or the
  reverse;
- zero-width characters and joiners;
- the bidirectional controls (embeddings, overrides, isolates, and the
  left-to-right and right-to-left marks), which can make text display in a
  different order from the one the shell reads;
- format characters from various scripts, fillers that render as blank,
  variation selectors, tag characters and noncharacters;
- private-use characters, whose appearance depends on the font.

Unassigned code points are not caught. Control characters are not in this
list; `check` tests them separately with `char::is_control`.

```rust
fn is_hidden(c: char) -> bool {
    matches!(c,
        '\u{00A0}'                      // no-break space
        | '\u{00AD}'                    // soft hyphen
        | '\u{034F}'                    // combining grapheme joiner
        | '\u{0600}'..='\u{0605}'       // Arabic number signs (format characters)
        | '\u{061C}'                    // Arabic letter mark
        | '\u{06DD}' | '\u{070F}'       // end of ayah, Syriac abbreviation mark
        | '\u{0890}' | '\u{0891}' | '\u{08E2}' // Arabic format characters
        | '\u{1680}'                    // Ogham space mark
        | '\u{115F}' | '\u{1160}'       // Hangul fillers
        | '\u{17B4}' | '\u{17B5}'       // Khmer inherent vowels
        | '\u{180B}'..='\u{180F}'       // Mongolian variation selectors and vowel separator
        | '\u{2000}'..='\u{200A}'       // en, em, thin, hair and other spaces
        | '\u{200B}'..='\u{200F}'       // zero-width space, joiners, LRM, RLM
        | '\u{202A}'..='\u{202E}'       // bidirectional embeddings and overrides
        | '\u{202F}' | '\u{205F}'       // narrow no-break and math spaces
        | '\u{2060}'..='\u{206F}'       // word joiner, invisible operators, bidi isolates
        | '\u{2800}'                    // braille blank
        | '\u{3000}'                    // ideographic space
        | '\u{3164}'                    // Hangul filler
        | '\u{E000}'..='\u{F8FF}'       // private use
        | '\u{FE00}'..='\u{FE0F}'       // variation selectors
        | '\u{FEFF}'                    // zero-width no-break space
        | '\u{FFA0}'                    // halfwidth Hangul filler
        | '\u{FFF9}'..='\u{FFFC}'       // interlinear annotation, object replacement
        | '\u{FFFE}' | '\u{FFFF}'       // noncharacters
        | '\u{110BD}' | '\u{110CD}'     // Kaithi number signs
        | '\u{13430}'..='\u{1345F}'     // Egyptian hieroglyph format controls
        | '\u{1BCA0}'..='\u{1BCA3}'     // shorthand format controls
        | '\u{1D173}'..='\u{1D17A}'     // musical symbol format controls
        | '\u{E0000}'..='\u{E007F}'     // tags
        | '\u{E0100}'..='\u{E01EF}'     // variation selectors supplement
        | '\u{F0000}'..='\u{10FFFF}'    // private use planes
    )
}
```

One consequence is deliberate: emoji built from several emoji with
zero-width joiners (a family, say) are refused, because the joiner is
invisible and a shell command has no need for one.

## Checking a paste

`check` looks at each character in turn and refuses at the first one that
breaks a rule; `Ok` means the paste may go to the terminal. The order of the
arms matters:

1. Tab is allowed before anything else, since it is a control character.
2. Line breaks are caught next, so they are reported as `LineBreak` rather
   than as control characters. The line breaks are newline, carriage return,
   the Unicode line and paragraph separators (U+2028, U+2029), next line
   (U+0085), vertical tab (U+000B) and form feed (U+000C). Several of these
   are also control characters; the two separators are not, which is why
   they are listed here by name.
3. Any other control character (C0, delete, and C1) is refused. This is
   what stops escape sequences, which begin with the escape character
   (U+001B), or with U+009B in its one-character form.
4. Hidden characters are refused last.

```rust
pub fn check(text: &str) -> Result<(), Refusal> {
    for c in text.chars() {
        match c {
            '\t' => {}
            '\n' | '\r' | '\u{2028}' | '\u{2029}' | '\u{85}' | '\u{0B}' | '\u{0C}' => return Err(Refusal::LineBreak),
            c if c.is_control() => return Err(Refusal::ControlCharacter(c)),
            c if is_hidden(c) => return Err(Refusal::HiddenCharacter(c)),
            _ => {}
        }
    }
    Ok(())
}
```

An empty paste passes.

## The bytes to send

`prepare` returns the bytes an accepted paste sends to the terminal, or why
it is refused. The bytes are the text's own UTF-8, unchanged, which is the
"sent as typed text, not bracketed" rule above in code.

```rust
pub fn prepare(text: &str) -> Result<Vec<u8>, Refusal> {
    check(text).map(|()| text.as_bytes().to_vec())
}
```

At present only the tests call `prepare`: `main.rs` calls `check` and, on
`Ok`, writes the text's bytes to the shell itself, which comes to the same
bytes.
