"""Mesure du détecteur sur le corpus, et génération des chiffres publiés (`corpus/RESULTS.md`).

Usage, depuis la racine du dépôt (venv activé) :

    python detector/tests/support/measure.py                      # régénère RESULTS.md et .json
    python detector/tests/support/measure.py --first-contact LOT  # fige la mesure d'un lot

Deux fichiers, une seule mesure : `RESULTS.md` se lit, `RESULTS.json` se lit par programme
(le tableau de bord en tire la précision qu'il affiche). Le test
`tests/test_corpus_measure.py` vérifie que les deux sont à jour.
"""

import argparse
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from corpus_labels import CORPUS_DIR, Category, Group, Label, load_corpus
from evaluation import TOTAL, Score, render_markdown, score_corpus, score_record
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
RESULTS_JSON_FILE = CORPUS_DIR / "RESULTS.json"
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


_CENSUS_INTRO = """\
## Recensement (mesuré à part)

Crates du top 2 000 où le détecteur a vu de la crypto, vérifiées à la main une par une pour
le rapport sur l'état de crates.io (étiquettes avec `census`). Celles que le corpus contenait
déjà dans la même version n'y sont pas répétées. Ces crates ne comptent dans aucun tableau
ci-dessus, et leurs chiffres se lisent autrement :

- elles sont choisies **parce que** le détecteur y a vu quelque chose. Le rappel ne porte que
  sur ces crates : la crypto des crates où il n'a rien vu n'y apparaît pas ;
- elles ne sont pas étiquetées à l'aveugle, contrairement aux lots tirés au hasard ;
- le détecteur a été corrigé grâce à elles : ces chiffres sont devenus optimistes. **Avant
  toute correction** (détecteur 0.2.0), seule mesure honnête : précision 0,40 (0,26–0,54) et
  rappel 0,97 (0,93–0,99) pour N1, 1,00 (0,96–1,00) et 0,39 (0,21–0,66) pour N2.
"""


_MISSED_INTRO = """\
## Crates ratées (mesurées à part)

Crates Rust du top 2 000 où le détecteur 0.2.0 n'a rien vu, alors qu'une recherche ciblée y a
trouvé de la crypto compilée par défaut (étiquettes avec `missed`, liste et méthode dans
`samples/undetected-sweep-2026-12-22.txt`). Choisies parce que ratées, elles sont parties d'un
rappel nul (0 algorithme sur 30), et la base a été complétée grâce à elles : ces chiffres ne
disent rien du rappel général, ils servent à suivre les corrections du détecteur. La liste est
un minimum, d'autres crates ont pu échapper à la recherche.
"""


def measure_n1(
    kb: KnowledgeBase,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    batch: str | None = None,
    group: Group = Group.CORPUS,
) -> dict[str, Score]:
    """Scores N1 sur le corpus, un seul lot ou un autre groupe. Une détection compte si une
    piste la propose."""
    labels = select_labels(load_corpus(CORPUS_DIR, kb), batch, group)
    return _measure(labels, cache_dir, lambda root: detect_from_manifest(root / "Cargo.toml", kb))


def measure_n2(
    kb: KnowledgeBase,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    batch: str | None = None,
    group: Group = Group.CORPUS,
) -> dict[str, Score]:
    """Scores N2 sur le corpus, un seul lot ou un autre groupe. Une détection compte si une
    occurrence la propose."""
    labels = select_labels(load_corpus(CORPUS_DIR, kb), batch, group)
    return _measure(labels, cache_dir, lambda root: detect_from_source(root, kb))


def _measure(
    labels: list[Label], cache_dir: Path, detect: Callable[[Path], list]
) -> dict[str, Score]:
    results = []
    for label in labels:
        root = fetch_crate(label.crate, label.version, label.checksum, cache_dir)
        results.append((label, {d.algorithm for d in detect(root)}))
    return score_corpus(results)


def select_labels(
    labels: Iterable[Label], batch: str | None = None, group: Group = Group.CORPUS
) -> list[Label]:
    """Les étiquettes d'un groupe : le corpus (ou un seul de ses lots), par défaut.

    Jamais deux groupes à la fois : les crates du recensement sont choisies parce que le
    détecteur y a vu de la crypto, les crates ratées parce qu'il n'y a rien vu. Elles
    fausseraient la précision ou le rappel du corpus.
    """
    return [
        label
        for label in labels
        if label.group is group and (batch is None or label.batch == batch)
    ]


def measure_first_contact(batch: str, cache_dir: Path = DEFAULT_CACHE_DIR) -> FirstContact:
    """Mesure un lot tel quel, sans rien corriger : à lancer juste après l'étiquetage."""
    kb = load_knowledge()
    crates = tuple(label.crate for label in select_labels(load_corpus(CORPUS_DIR, kb), batch))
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


@dataclass(frozen=True)
class Measures:
    """Tout ce que publient RESULTS.md et RESULTS.json : les lots figés à leur première
    rencontre, et les scores par catégorie (et au total) pour chaque niveau, sur le corpus
    complet, puis sur le recensement et les crates ratées (RESULTS.md seulement).
    """

    first_contacts: list[FirstContact]
    n1: dict[str, Score]
    n2: dict[str, Score]
    census_n1: dict[str, Score]
    census_n2: dict[str, Score]
    missed_n1: dict[str, Score]
    missed_n2: dict[str, Score]


def measure_corpus(cache_dir: Path = DEFAULT_CACHE_DIR) -> Measures:
    """Mesure tout le corpus, une fois, pour les deux fichiers publiés."""
    kb = load_knowledge()
    return Measures(
        first_contacts=load_first_contacts(FIRST_CONTACT_FILE),
        n1=measure_n1(kb, cache_dir),
        n2=measure_n2(kb, cache_dir),
        census_n1=measure_n1(kb, cache_dir, group=Group.CENSUS),
        census_n2=measure_n2(kb, cache_dir, group=Group.CENSUS),
        missed_n1=measure_n1(kb, cache_dir, group=Group.MISSED),
        missed_n2=measure_n2(kb, cache_dir, group=Group.MISSED),
    )


def render_results(measures: Measures) -> str:
    """Contenu complet de RESULTS.md."""
    return "\n".join(
        [
            _HEADER,
            _FIRST_CONTACT_INTRO,
            render_first_contacts(measures.first_contacts),
            _N1_INTRO,
            render_markdown(measures.n1),
            _N2_INTRO,
            render_markdown(measures.n2),
            _CENSUS_INTRO,
            "### N1 sur le recensement\n",
            render_markdown(measures.census_n1),
            "### N2 sur le recensement\n",
            render_markdown(measures.census_n2),
            _MISSED_INTRO,
            "### N1 sur les crates ratées\n",
            render_markdown(measures.missed_n1),
            "### N2 sur les crates ratées\n",
            render_markdown(measures.missed_n2),
        ]
    )


def render_results_json(measures: Measures) -> str:
    """Contenu complet de RESULTS.json : les chiffres de RESULTS.md, sans le texte.

    Ni le recensement ni les crates ratées n'y sont : le tableau de bord affiche les chiffres
    du corpus, que des crates choisies d'après les sorties du détecteur fausseraient.

    La première rencontre vient en tête : c'est l'estimation honnête, celle que le tableau
    de bord présente d'abord ; le corpus complet, sur lequel le détecteur a été réglé, est
    optimiste. Format choisi pour un fichier commité : indentation, fin de ligne finale.
    """
    results = {
        "first_contact": [
            {
                "batch": c.batch,
                "measured_on": c.measured_on.isoformat(),
                "detector_version": c.detector_version,
                "crates": list(c.crates),
                "n1": score_record(c.n1),
                "n2": score_record(c.n2),
            }
            for c in measures.first_contacts
        ],
        "corpus": {
            # Même ordre que les tableaux de RESULTS.md : les catégories, puis le total.
            level: {str(key): score_record(scores[key]) for key in [*Category, TOTAL]}
            for level, scores in [("n1", measures.n1), ("n2", measures.n2)]
        },
    }
    return json.dumps(results, indent=2, ensure_ascii=False) + "\n"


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
    corpus_measures = measure_corpus()
    RESULTS_FILE.write_text(render_results(corpus_measures), encoding="utf-8")
    RESULTS_JSON_FILE.write_text(render_results_json(corpus_measures), encoding="utf-8")
    print(f"Écrit : {RESULTS_FILE} et {RESULTS_JSON_FILE}")
