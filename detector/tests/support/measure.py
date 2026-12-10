"""Mesure du détecteur sur le corpus, et génération des chiffres publiés (`corpus/RESULTS.md`).

Usage, depuis la racine du dépôt (venv activé) :

    python detector/tests/support/measure.py

Le test `tests/test_corpus_measure.py` vérifie que le fichier publié est à jour.
"""

from pathlib import Path

from corpus_labels import CORPUS_DIR, load_corpus
from corpus_sources import DEFAULT_CACHE_DIR, fetch_crate
from evaluation import Score, render_markdown, score_corpus
from pqcobs.knowledge import KnowledgeBase, load_knowledge
from pqcobs.manifest import detect_from_manifest
from pqcobs.source import detect_from_source

RESULTS_FILE = CORPUS_DIR / "RESULTS.md"

_HEADER = """\
# Mesures du détecteur sur le corpus

Fichier généré par `python detector/tests/support/measure.py` : ne pas modifier à la main.
`pytest detector -m corpus` vérifie qu'il est à jour.

VP : vrais positifs, FP : faux positifs, FN : faux négatifs (définitions dans
`tests/test_evaluation.py`). « Sans FP » : nombre de crates où le détecteur n'a rien
inventé, seul chiffre qui juge les crates sans crypto. Un « — » signale un ratio indéfini
(division par zéro).
"""

_N1_INTRO = """\
## N1 — manifeste

Algorithmes déduits des dépendances compilées par défaut, via la base de connaissances, et
ceux de la crate elle-même quand elle figure dans la base (elle les implémente). Une crate
absente de la base qui recode un algorithme à la main n'est pas vue.
"""


_N2_INTRO = """\
## N2 — code source

Algorithmes désignés par les chemins du code (importés par `use` ou écrits directement,
comme `md5::Md5::new()`), via les symboles de la base de connaissances, dans le code compilé
par une installation par défaut : fichiers atteints depuis les racines (`src/lib.rs`,
`build.rs`…) par les `mod` actifs, code sous `#[cfg(test)]` ou sous une feature non activée
exclu. Les chemins sont résolus à travers les imports et les réexports de la crate
(`pub(crate) use ring::*;` dans un module). Limites actuelles, qui expliquent l'essentiel des
erreurs : ce que la crate implémente elle-même, avec ou sans bibliothèque, n'est pas vu (faux
négatifs) ; un symbole ambigu de la base désigne plusieurs algorithmes (faux positifs).
"""


def measure_n1(kb: KnowledgeBase, cache_dir: Path = DEFAULT_CACHE_DIR) -> dict[str, Score]:
    """Scores N1 sur tout le corpus. Une détection compte si au moins une piste la propose."""
    results = []
    for label in load_corpus(CORPUS_DIR, kb):
        root = fetch_crate(label.crate, label.version, label.checksum, cache_dir)
        detected = {d.algorithm for d in detect_from_manifest(root / "Cargo.toml", kb)}
        results.append((label, detected))
    return score_corpus(results)


def measure_n2(kb: KnowledgeBase, cache_dir: Path = DEFAULT_CACHE_DIR) -> dict[str, Score]:
    """Scores N2 sur tout le corpus. Une détection compte si au moins une occurrence la propose."""
    results = []
    for label in load_corpus(CORPUS_DIR, kb):
        root = fetch_crate(label.crate, label.version, label.checksum, cache_dir)
        detected = {d.algorithm for d in detect_from_source(root, kb)}
        results.append((label, detected))
    return score_corpus(results)


def render_results(cache_dir: Path = DEFAULT_CACHE_DIR) -> str:
    """Contenu complet de RESULTS.md."""
    kb = load_knowledge()
    return "\n".join(
        [
            _HEADER,
            _N1_INTRO,
            render_markdown(measure_n1(kb, cache_dir)),
            _N2_INTRO,
            render_markdown(measure_n2(kb, cache_dir)),
        ]
    )


if __name__ == "__main__":
    RESULTS_FILE.write_text(render_results(), encoding="utf-8")
    print(f"Écrit : {RESULTS_FILE}")
