//! difflib's rule for "did you mean": `get_close_matches` with n=1, ported
//! byte for byte (task-31, scope decision (g)).
//!
//! The comparison is Python's `SequenceMatcher(None, candidate, word)`:
//! `set_seq2(word)` so the junk heuristic reads the word, then the candidate's
//! `ratio()` -- twice the matching characters over both lengths, from the
//! queue of regions `find_longest_match` splits at. A candidate that scores
//! at least the cutoff is a contender; among contenders the largest
//! `(ratio, candidate)` tuple wins, so a tie goes to the larger word. The
//! `real_quick_ratio`/`quick_ratio` prefilters Python runs first are upper
//! bounds: they can drop a candidate that would fail the final `ratio()`
//! gate, never one that would pass, so computing only `ratio()` answers the
//! same.

use std::collections::HashMap;

/// The one of `among` that `word` was probably meant to be, or `None` when
/// none is close enough -- `>= cutoff`, as difflib tests it.
pub fn near<S: AsRef<str>>(word: &str, among: &[S], cutoff: f64) -> Option<String> {
    let b: Vec<char> = word.chars().collect();
    let mut best: Option<(f64, &str)> = None;
    for candidate in among {
        let candidate = candidate.as_ref();
        let a: Vec<char> = candidate.chars().collect();
        let score = ratio(&a, &b);
        let better = match best {
            None => true,
            Some((old_score, old_word)) => (score, candidate) > (old_score, old_word),
        };
        if score >= cutoff && better {
            best = Some((score, candidate));
        }
    }
    best.map(|(_, candidate)| candidate.to_string())
}

/// `SequenceMatcher(None, a, b).ratio()`: `2.0 * matches / total`, `1.0`
/// when both sequences are empty.
fn ratio(a: &[char], b: &[char]) -> f64 {
    let total = a.len() + b.len();
    if total == 0 {
        return 1.0;
    }
    let b2j = chain_b(b);
    let mut matches: usize = 0;
    let mut queue = vec![(0, a.len(), 0, b.len())];
    while let Some((alo, ahi, blo, bhi)) = queue.pop() {
        let (i, j, k) = find_longest_match(a, b, &b2j, alo, ahi, blo, bhi);
        if k == 0 {
            continue;
        }
        matches += k;
        if alo < i && blo < j {
            queue.push((alo, i, blo, j));
        }
        if i + k < ahi && j + k < bhi {
            queue.push((i + k, ahi, j + k, bhi));
        }
    }
    2.0 * matches as f64 / total as f64
}

/// `SequenceMatcher.__chain_b`: every index of every element of `b`, and the
/// automatic junk purge -- on `b` (the word), when it has 200 characters or
/// more, an element seen more than `len // 100 + 1` times is popular and is
/// left out of the map.
fn chain_b(b: &[char]) -> HashMap<char, Vec<usize>> {
    let mut b2j: HashMap<char, Vec<usize>> = HashMap::new();
    for (index, &element) in b.iter().enumerate() {
        b2j.entry(element).or_default().push(index);
    }
    if b.len() >= 200 {
        let ntest = b.len() / 100 + 1;
        b2j.retain(|_, indices| indices.len() <= ntest);
    }
    b2j
}

/// `SequenceMatcher.find_longest_match` over the whole region: the longest
/// matching block, earliest in `a` and then earliest in `b`, extended in both
/// directions by equality.
///
/// No element is junk here (the Python call passes `isjunk=None`), so the
/// extension loops never test for junk and the junk-sucking loops never run;
/// popular elements are absent from `b2j` and so cannot *start* the block,
/// but the extension crosses them like any other character.
fn find_longest_match(
    a: &[char],
    b: &[char],
    b2j: &HashMap<char, Vec<usize>>,
    alo: usize,
    ahi: usize,
    blo: usize,
    bhi: usize,
) -> (usize, usize, usize) {
    let (mut besti, mut bestj, mut bestsize) = (alo, blo, 0);
    // j2len[j]: the length of the longest match ending at a[i - 1] and b[j].
    let mut j2len: HashMap<usize, usize> = HashMap::new();
    for (offset, &letter) in a[alo..ahi].iter().enumerate() {
        let i = alo + offset;
        let mut newj2len: HashMap<usize, usize> = HashMap::new();
        if let Some(js) = b2j.get(&letter) {
            for &j in js {
                if j < blo {
                    continue;
                }
                if j >= bhi {
                    break;
                }
                let previous = if j == 0 {
                    0
                } else {
                    j2len.get(&(j - 1)).copied().unwrap_or(0)
                };
                let k = previous + 1;
                newj2len.insert(j, k);
                if k > bestsize {
                    besti = i + 1 - k;
                    bestj = j + 1 - k;
                    bestsize = k;
                }
            }
        }
        j2len = newj2len;
    }
    while besti > alo && bestj > blo && a[besti - 1] == b[bestj - 1] {
        besti -= 1;
        bestj -= 1;
        bestsize += 1;
    }
    while besti + bestsize < ahi
        && bestj + bestsize < bhi
        && a[besti + bestsize] == b[bestj + bestsize]
    {
        bestsize += 1;
    }
    (besti, bestj, bestsize)
}

#[cfg(test)]
mod tests {
    use super::near;

    fn words(items: &[&str]) -> Vec<String> {
        items.iter().map(|word| word.to_string()).collect()
    }

    #[test]
    fn difflib_examples() {
        let among = words(&["ape", "apple", "peach", "puppy"]);
        assert_eq!(near("appel", &among, 0.6), Some("apple".to_string()));
        assert_eq!(
            near("wheel", &words(&["while"]), 0.6),
            Some("while".to_string())
        );
        assert_eq!(near("Apple", &words(&["while"]), 0.6), None);
        assert_eq!(
            near("accept", &words(&["except"]), 0.6),
            Some("except".to_string())
        );
    }

    #[test]
    fn ties_go_to_the_larger_candidate() {
        // ratio("ab", "abX") == ratio("ab", "abY") == 0.8: the larger wins.
        let among = words(&["abY", "abX"]);
        assert_eq!(near("ab", &among, 0.75), Some("abY".to_string()));
    }

    #[test]
    fn the_cutoff_is_inclusive() {
        // ratio("timse", "times") == 0.8; 0.8 >= 0.8 is a match.
        let among = words(&["times"]);
        assert_eq!(near("timse", &among, 0.8), Some("times".to_string()));
        assert_eq!(near("timse", &among, 0.81), None);
    }
}
