//! Which renderer a record is written through (task-72): the reference's
//! `find_renderer`, over the IR's declared types.
//!
//! Python resolves a renderer by the value's own type, because a Python
//! value carries one. A `serde_json::Value` does not, so the *declaration*
//! answers instead: a command says what it returns (`Invoice | None`,
//! `list[Invoice]`), and those words are the keys a renderer registers
//! under. The order is the reference's (`output/shapes.py::candidates`):
//! the most specific word first, a container's own key before the item
//! type it holds, and the nearest app in the chain before the ones
//! further out.

use crate::ir::model::{Node, Renderer, Return};

/// The renderer keys a declared return type answers to, most specific
/// first; the flag says the key applies to each item of a list.
///
/// `None` and the empty type answer no keys; a union is tried left to
/// right; `list[T]` offers the container's own key and then `T` per item,
/// which is the reference's `("seq", T)` and `T`-per-item pair.
pub fn candidates(returns: Option<&str>) -> Vec<(String, bool)> {
    let mut keys: Vec<(String, bool)> = Vec::new();
    let Some(returns) = returns else {
        return keys;
    };
    for part in returns.split('|') {
        let part = part.trim();
        if part.is_empty() || part == "None" {
            continue;
        }
        if let Some(inner) = part
            .strip_prefix("list[")
            .or_else(|| part.strip_prefix("sequence["))
            .or_else(|| part.strip_prefix("set["))
            .and_then(|rest| rest.strip_suffix(']'))
        {
            add(&mut keys, "list", false);
            for item in inner.split(',') {
                let item = item.trim();
                if !item.is_empty() && !item.contains('[') {
                    add(&mut keys, item, true);
                }
            }
            continue;
        }
        if part.starts_with("dict[") || part.starts_with("map[") {
            add(&mut keys, "dict", false);
            continue;
        }
        add(&mut keys, part, false);
    }
    keys
}

/// One key, once, in the order it was first offered.
fn add(keys: &mut Vec<(String, bool)>, key: impl Into<String>, per_item: bool) {
    let key = key.into();
    if keys.iter().any(|(seen, _)| seen == &key) {
        return;
    }
    keys.push((key, per_item));
}

/// The nodes a command runs under: the root first, the innermost app last
/// — the chain [`Renderer`] lookups walk backwards.
pub fn nodes<'a>(root: &'a Node, path: &[String]) -> Vec<&'a Node> {
    let mut chain = vec![root];
    let mut current = root;
    for word in path.iter().skip(1) {
        let Some(full) = &current.full else {
            break;
        };
        let Some(child) = full.apps.iter().find(|node| &node.name == word) else {
            break;
        };
        current = child;
        chain.push(child);
    }
    chain
}

/// The renderer for a record of this declared type, and whether it renders
/// one item at a time: the nearest app in `chain` that registered a key the
/// declaration offers.
pub fn find<'a>(chain: &[&'a Node], returns: Option<&Return>) -> Option<(&'a Renderer, bool)> {
    let return_type = returns.and_then(|returns| returns.r#type.as_deref());
    // A renderer registered for the exact parameterized return word takes
    // precedence over container and item renderers. `Renderer.name` is the
    // declared shape (`list[Invoice]`, `dict[str, Invoice]`), whereas
    // `Renderer.returns` describes the renderer function's own `str` result.
    if let Some(return_type) = return_type {
        for node in chain.iter().rev() {
            let Some(full) = &node.full else {
                continue;
            };
            if let Some(renderer) = full
                .renderers
                .iter()
                .find(|renderer| renderer.name == return_type)
            {
                return Some((renderer, false));
            }
        }
    }
    for (key, per_item) in candidates(return_type) {
        for node in chain.iter().rev() {
            let Some(full) = &node.full else {
                continue;
            };
            if let Some(renderer) = full.renderers.iter().find(|renderer| renderer.name == key) {
                return Some((renderer, per_item));
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_union_offers_its_members_and_skips_none() {
        assert_eq!(
            candidates(Some("Invoice | None")),
            vec![("Invoice".to_string(), false)]
        );
    }

    #[test]
    fn a_list_offers_the_container_before_the_item_type() {
        assert_eq!(
            candidates(Some("list[Invoice]")),
            vec![("list".to_string(), false), ("Invoice".to_string(), true)]
        );
    }

    #[test]
    fn a_mapping_offers_its_own_key() {
        assert_eq!(
            candidates(Some("dict[str, Any]")),
            vec![("dict".to_string(), false)]
        );
        assert!(candidates(None).is_empty());
        assert!(candidates(Some("None")).is_empty());
    }
}
