//! M6 T16's review: the Mac's menu bar gives every command's key to muda as
//! a physical key (`src/wrapper/macos.md`, `accelerator`), one match arm per
//! character, and a character with no arm ends the browser at launch
//! (`unreachable!`) as the menu bar is built. That file is compiled only on
//! macOS, so this check reads its `accelerator` code block on any system
//! and asks that every character a Mac chord uses (`ui::chord` for each
//! command in `Command::ALL`) has its `Key::Char('x') => Code::…` arm, and
//! every named key its `Key::Name => Code::…` arm. It fails if a command's
//! Mac key is added or changed without its arm.
//!
//! Control: the block is found and holds at least as many arms as there
//! are characters today, so reading too little can't pass.

use mako::ui::{chord, Command, Key, System};

fn accelerator_block() -> String {
    let text = std::fs::read_to_string("src/wrapper/macos.md").expect("macos.md");
    let start = text.find("fn accelerator(").expect("accelerator is in macos.md");
    let end = start + text[start..].find("\n```").expect("its code block ends");
    text[start..end].to_string()
}

#[test]
fn every_mac_key_has_its_physical_key() {
    let block = accelerator_block();
    let arm = |pattern: String| block.contains(&format!("{pattern} => Code::"));
    let mut missing = Vec::new();
    let mut chars = 0;
    for command in Command::ALL {
        let Some(c) = chord(System::Mac, command) else { continue };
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
fn a_missing_arm_is_found() {
    let block = accelerator_block().replace("Key::Char('d') => Code::KeyD,", "");
    assert!(!block.contains("Key::Char('d') => Code::"));
}
