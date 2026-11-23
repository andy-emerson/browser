//! The integration harness defines each top-level name once. Python lets a
//! second `def` or assignment of a name replace the first without a word,
//! so two branches merged with the same helper name leave one scenario
//! calling the other's helper (M5: favicons' `near` for colours replaced
//! anchoring's `near` for numbers, and every anchoring check broke). This
//! reads `tests/integration/run.py` and `tests/support/server.py` and
//! fails on any top-level `def`, `class` or `NAME =` given twice.

use std::collections::HashMap;

fn top_level_names(source: &str) -> Vec<(String, usize)> {
    let mut names = Vec::new();
    for (n, line) in source.lines().enumerate() {
        let name = if let Some(rest) = line.strip_prefix("def ").or_else(|| line.strip_prefix("class ")) {
            rest.split(|c: char| !(c.is_alphanumeric() || c == '_')).next()
        } else if line.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_') {
            line.split_once(" = ").map(|(lhs, _)| lhs).filter(|lhs| lhs.chars().all(|c| c.is_alphanumeric() || c == '_'))
        } else {
            None
        };
        if let Some(name) = name.filter(|s| !s.is_empty()) {
            names.push((name.to_string(), n + 1));
        }
    }
    names
}

#[test]
fn each_top_level_name_of_the_harness_is_defined_once() {
    for file in ["tests/integration/run.py", "tests/support/server.py"] {
        let source = std::fs::read_to_string(file).expect(file);
        let mut seen: HashMap<String, usize> = HashMap::new();
        let mut twice = Vec::new();
        for (name, line) in top_level_names(&source) {
            if let Some(first) = seen.insert(name.clone(), line) {
                twice.push(format!("{file}: {name} at lines {first} and {line}"));
            }
        }
        assert!(twice.is_empty(), "defined twice:\n{}", twice.join("\n"));
    }
}

#[test]
fn a_second_definition_is_found() {
    let names = top_level_names("def near(a, b):\n    pass\nX = 1\ndef near(rgb):\n    pass\n  Y = 2\n");
    let near: Vec<_> = names.iter().filter(|(n, _)| n == "near").collect();
    assert_eq!(near.len(), 2);
    assert!(names.iter().any(|(n, _)| n == "X"));
    assert!(!names.iter().any(|(n, _)| n == "Y"));
}
