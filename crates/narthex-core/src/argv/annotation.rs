//! Annotation normalization shared by argv binding, policy, and embedding hosts.
//!
//! Python's `base` and `item_type` remove optional unions before deciding
//! whether an input repeats and which annotation converts each token. Keeping
//! that query here prevents the binder, policy, and hosts from disagreeing
//! about annotations such as `list[T] | None`.

use crate::ir::types::{TypeError, TypeExpr, parse};

/// The annotation forms used by command-line conversion, without the IR text.
#[derive(Debug, Clone, PartialEq)]
pub struct ConversionType {
    scalar: TypeExpr,
    item: TypeExpr,
    repeatable: bool,
}

impl ConversionType {
    /// Normalize an annotation for token conversion.
    pub fn parse(text: &str) -> Result<Self, TypeError> {
        let expression = without_optional(parse(text)?);
        let (item, repeatable) = match &expression {
            TypeExpr::Generic { name, args } if !args.is_empty() => {
                (without_optional(args[0].clone()), is_repeatable(name))
            }
            _ => (TypeExpr::Str, false),
        };
        Ok(Self {
            scalar: expression,
            item,
            repeatable,
        })
    }

    /// The scalar annotation after removing optional unions.
    pub fn scalar(&self) -> &TypeExpr {
        &self.scalar
    }

    /// Whether this input accepts one token per occurrence.
    pub fn repeatable(&self) -> bool {
        self.repeatable
    }

    /// The annotation used for one converted token.
    pub fn conversion_annotation(&self, item: bool) -> &TypeExpr {
        if item { &self.item } else { &self.scalar }
    }
}

/// Remove optional unions recursively, as Python's `base` normalization does.
fn without_optional(mut expression: TypeExpr) -> TypeExpr {
    loop {
        let next = match &expression {
            TypeExpr::Union(members) => {
                let rest: Vec<&TypeExpr> = members
                    .iter()
                    .filter(|member| !matches!(member, TypeExpr::NoneType))
                    .collect();
                (rest.len() == 1 && members.len() > 1).then(|| rest[0].clone())
            }
            _ => None,
        };
        match next {
            Some(inner) => expression = inner,
            None => return expression,
        }
    }
}

fn is_repeatable(name: &str) -> bool {
    matches!(
        name,
        "list"
            | "List"
            | "tuple"
            | "Tuple"
            | "set"
            | "Set"
            | "frozenset"
            | "FrozenSet"
            | "Sequence"
            | "Iterable"
    )
}
