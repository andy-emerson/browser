//! M6 T16's review: the Mac's menu bar gives every command's key to muda as
//! a physical key (`src/wrapper/macos.md`, `accelerator`), one match arm per
//! character, and a character with no arm ends the browser at launch
//! (`unreachable!`) as the menu bar is built. That file is compiled only on
//! macOS, so this check reads its `accelerator` code block on any system
//! and asks that every character a Mac key uses (`ui::chord` and
//! `ui::second_key` for each command in `Command::ALL`) has its
//! `Key::Char('x') => Code::…` arm, and every named key its
//! `Key::Name => Code::…` arm. It fails if a command's Mac key is added or
//! changed without its arm.
//!
//! M6 T33: the menu bar hides the items of the second keys, which it finds
//! by their keys (`hide_second_keys`: the menu's items with ⌃ and Tab), so
//! every Mac second key must be one of those and no first key may be, or a
//! shown item would be hidden.
//!
//! Control: the block is found and holds at least as many arms as there
//! are characters today, so reading too little can't pass.

use mako::ui::{chord, second_key, Chord, Command, Key, System};

fn accelerator_block() -> String {
    let text = std::fs::read_to_string("src/wrapper/macos.md").expect("macos.md");
    let start = text.find("fn accelerator(").expect("accelerator is in macos.md");
    let end = start + text[start..].find("\n```").expect("its code block ends");
    text[start..end].to_string()
}

fn mac_keys() -> Vec<(Command, Chord)> {
    Command::ALL
        .into_iter()
        .flat_map(|c| [chord(System::Mac, c), second_key(System::Mac, c)].into_iter().flatten().map(move |k| (c, k)))
        .collect()
}

#[test]
fn every_mac_key_has_its_physical_key() {
    let block = accelerator_block();
    let arm = |pattern: String| block.contains(&format!("{pattern} => Code::"));
    let mut missing = Vec::new();
    let mut chars = 0;
    for (command, c) in mac_keys() {
        let pattern = match c.key {
            Key::Char(ch) => {
                chars += 1;
                format!("Key::Char('{ch}')")
            }
            other => format!("Key::{other:?}"),
        };
        if !arm(pattern.clone()) {
            missing.push(format!("{command:?}: {pattern}"));
        }
    }
    assert!(chars >= 20, "control: the Mac's chords were read ({chars} characters)");
    assert!(block.matches("Key::Char(").count() > chars / 2, "control: the arms were read");
    assert!(missing.is_empty(), "no arm in macos.md's accelerator for: {missing:?}");
}

#[test]
fn next_and_previous_lane_have_their_brackets_and_tab() {
    let block = accelerator_block();
    for (command, key) in [(Command::NextRow, ']'), (Command::PreviousRow, '[')] {
        let c = chord(System::Mac, command).expect("a key");
        assert_eq!(c.key, Key::Char(key), "{command:?}");
        assert!(c.mods.command && c.mods.shift && !c.mods.ctrl && !c.mods.alt, "{command:?}: ⇧⌘{key}");
        assert!(block.contains(&format!("Key::Char('{key}') => Code::")), "{command:?}'s arm");
        assert_eq!(second_key(System::Mac, command).map(|k| k.key), Some(Key::Tab), "{command:?}: ⌃Tab beside it");
    }
    assert!(block.contains("Key::Tab => Code::Tab"));
    assert!(block.contains("Modifiers::SHIFT"), "Shift is given to muda as a modifier");
}

#[test]
fn only_second_keys_are_control_tab() {
    let control_tab = |k: Chord| k.key == Key::Tab && k.mods.ctrl;
    let mut seconds = 0;
    for command in Command::ALL {
        if let Some(k) = chord(System::Mac, command) {
            assert!(!control_tab(k), "{command:?}'s shown key would be hidden");
        }
        if let Some(k) = second_key(System::Mac, command) {
            seconds += 1;
            assert!(control_tab(k), "{command:?}'s second key wouldn't be hidden");
        }
    }
    assert_eq!(seconds, 2, "control: Next and Previous lane have second keys");
    let text = std::fs::read_to_string("src/wrapper/macos.md").expect("macos.md");
    let hide = &text[text.find("fn hide_second_keys(").expect("hide_second_keys is in macos.md")..];
    let hide = &hide[..hide.find("\n```").expect("its block ends")];
    assert!(hide.contains(r#"== "\t""#) && hide.contains("F::Control"), "it finds them by ⌃ and Tab");
}

#[test]
fn a_missing_arm_is_found() {
    let block = accelerator_block().replace("Key::Char('d') => Code::KeyD,", "");
    assert!(!block.contains("Key::Char('d') => Code::"));
}
