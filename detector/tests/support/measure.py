"""Mesure du détecteur sur le corpus, et génération des chiffres publiés (`corpus/RESULTS.md`).

Usage, depuis la racine du dépôt (venv activé) :

    python detector/tests/support/measure.py                      # régénère RESULTS.md
    python detector/tests/support/measure.py --first-contact LOT  # fige la mesure d'un lot

Le test `tests/test_corpus_measure.py` vérifie que le fichier publié est à jour.
"""

import argparse
from collections.abc import Callable
from datetime import date
from pathlib import Path

from corpus_labels import CORPUS_DIR, Label, load_corpus
from evaluation import TOTAL, Score, render_markdown, score_corpus
from first_contact import (
    FIRST_CONTACT_FILE,
    FirstContact,
    load_first_contacts,
    record_first_contact,
    render_first_contacts,
)
from pqcobs import __version__
from pqcobs.fetch import fetch_crate
from pqcobs.knowledge import KnowledgeBase, load_knowledge
from pqcobs.manifest import detect_from_manifest
from pqcobs.source import detect_from_source

RESULTS_FILE = CORPUS_DIR / "RESULTS.md"
# Cache des sources du corpus, à la racine du dépôt (`data/` est ignoré par git) : les sources
# ne sont pas commitées (poids, licences), elles sont téléchargées au premier passage.
# tests/support/ → tests/ → detector/ → racine du dépôt.
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "corpus"

_HEADER = """\
# Mesures du détecteur sur le corpus

Fichier généré par `python detector/tests/support/measure.py` : ne pas modifier à la main.
`pytest detector -m corpus` vérifie qu'il est à jour.

VP : vrais positifs, FP : faux positifs, FN : faux négatifs (définitions dans
`tests/test_evaluation.py`). « Sans FP » : nombre de crates où le détecteur n'a rien
inventé, seul chiffre qui juge les crates sans crypto. Un « — » signale un ratio indéfini
(division par zéro).

Entre parenthèses, l'intervalle de confiance à 95 % : la plage où se trouve probablement la
vraie valeur. C'est le plus large de deux intervalles. Celui de Wilson tient compte du petit
nombre d'observations, mais suppose les détections indépendantes. Le bootstrap par crate
(10 000 tirages de crates avec remise, graine fixe) tient compte de ce qu'elles ne le sont
pas : les faux positifs de N1 viennent par paquets d'une même crate (dépendre de `rustls` en
fait annoncer une quinzaine d'un coup). Les lots de première rencontre figés avant le
2026-12-14 n'ont gardé que leurs totaux : leur intervalle est celui de Wilson seul, donc
trop étroit.
"""

_FIRST_CONTACT_INTRO = """## Première rencontre (estimation honnête)

Chaque lot tiré au hasard est mesuré **avant** toute correction du détecteur, et ce
résultat est figé (`measures/first_contact.yaml`). C'est la meilleure estimation de ce que
vaut le détecteur sur des crates inconnues. Les tableaux suivants portent sur tout le
corpus après corrections : le détecteur a été réglé sur ces crates, ils sont donc
optimistes.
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
`src/main.rs`…) par les `mod` actifs, code sous `#[cfg(test)]` ou sous une feature non
activée exclu, script de construction (`build.rs`, non livré) exclu.
Les chemins sont résolus à travers les imports et les réexports de la crate
(`pub(crate) use ring::*;` dans un module). Limites actuelles, qui expliquent l'essentiel des
erreurs : ce que la crate implémente elle-même, avec ou sans bibliothèque, n'est pas vu (faux
négatifs) ; un symbole ambigu de la base désigne plusieurs algorithmes (faux positifs).
"""


def measure_n1(
    kb: KnowledgeBase, cache_dir: Path = DEFAULT_CACHE_DIR, batch: str | None = None
) -> dict[str, Score]:
    """Scores N1 sur le corpus (ou un seul lot). Une détection compte si une piste la propose."""
    return _measure(
        kb, cache_dir, batch, lambda root: detect_from_manifest(root / "Cargo.toml", kb)
    )


def measure_n2(
    kb: KnowledgeBase, cache_dir: Path = DEFAULT_CACHE_DIR, batch: str | None = None
) -> dict[str, Score]:
    """Scores N2 sur le corpus (ou un seul lot). Une détection compte si une occurrence la
    propose."""
    return _measure(kb, cache_dir, batch, lambda root: detect_from_source(root, kb))


def _measure(
    kb: KnowledgeBase, cache_dir: Path, batch: str | None, detect: Callable[[Path], list]
) -> dict[str, Score]:
    results = []
    for label in _labels(kb, batch):
        root = fetch_crate(label.crate, label.version, label.checksum, cache_dir)
        results.append((label, {d.algorithm for d in detect(root)}))
    return score_corpus(results)


def _labels(kb: KnowledgeBase, batch: str | None) -> list[Label]:
    labels = load_corpus(CORPUS_DIR, kb)
    return labels if batch is None else [label for label in labels if label.batch == batch]


def measure_first_contact(batch: str, cache_dir: Path = DEFAULT_CACHE_DIR) -> FirstContact:
    """Mesure un lot tel quel, sans rien corriger : à lancer juste après l'étiquetage."""
    kb = load_knowledge()
    crates = tuple(label.crate for label in _labels(kb, batch))
    if not crates:
        raise SystemExit(f"Aucune étiquette avec `batch: {batch}` dans {CORPUS_DIR}")
    return FirstContact(
        batch=batch,
        measured_on=date.today(),
        detector_version=__version__,
        crates=crates,
        n1=measure_n1(kb, cache_dir, batch)[TOTAL],
        n2=measure_n2(kb, cache_dir, batch)[TOTAL],
    )


def render_results(cache_dir: Path = DEFAULT_CACHE_DIR) -> str:
    """Contenu complet de RESULTS.md."""
    kb = load_knowledge()
    return "\n".join(
        [
            _HEADER,
            _FIRST_CONTACT_INTRO,
            render_first_contacts(load_first_contacts(FIRST_CONTACT_FILE)),
            _N1_INTRO,
            render_markdown(measure_n1(kb, cache_dir)),
            _N2_INTRO,
            render_markdown(measure_n2(kb, cache_dir)),
        ]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--first-contact",
        metavar="LOT",
        help="mesure ce lot avant toute correction et fige le résultat (une seule fois)",
    )
    arguments = parser.parse_args()
    if arguments.first_contact:
        record_first_contact(FIRST_CONTACT_FILE, measure_first_contact(arguments.first_contact))
        print(f"Lot {arguments.first_contact} figé dans {FIRST_CONTACT_FILE}")
    RESULTS_FILE.write_text(render_results(), encoding="utf-8")
    print(f"Écrit : {RESULTS_FILE}")
