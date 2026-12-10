"""Tirage au hasard, reproductible, des lots du corpus.

Usage, depuis la racine du dépôt (venv activé) :

    python detector/tests/support/sample.py fetch            # instantané de la population
    python detector/tests/support/sample.py draw LOT -k 10   # tire un lot dans l'instantané

La population est un instantané des crates les plus téléchargées sur crates.io ces 90
derniers jours (`--size`, 2 000 par défaut : la taille visée par le scan de la phase 2).
Il est conservé dans `corpus/samples/` : le tirage peut ainsi être refait à l'identique.

Le tirage trie la population par empreinte SHA-256 de `LOT:crate` et garde les premières :
- reproductible, et indépendant de la version de Python (pas de `random`) ;
- non manipulable : le nom du lot sert de graine et doit être fixé **avant** le tirage
  (convention : `random-AAAA-MM-JJ`, la date du tirage). Retirer avec un autre nom pour
  obtenir un lot « plus facile » se verrait dans l'historique du dépôt.
"""

import argparse
import hashlib
import json
import time
import urllib.request
from collections.abc import Collection, Iterable
from datetime import date
from pathlib import Path

from corpus_labels import CORPUS_DIR, load_corpus
from pqcobs.knowledge import load_knowledge

SAMPLES_DIR = CORPUS_DIR / "samples"
_API = "https://crates.io/api/v1/crates?sort=recent-downloads&per_page=100&page={page}"
# Politique d'accès de crates.io : au plus une requête par seconde, et un User-Agent qui
# désigne l'outil.
_USER_AGENT = "pqcobs-corpus-sampling"


class SampleError(ValueError):
    """Tirage impossible."""


def draw_sample(
    population: Iterable[str], size: int, batch: str, exclude: Collection[str] = ()
) -> list[str]:
    """Les `size` crates de `population` (hors `exclude`) aux plus petites empreintes."""
    candidates = sorted(set(population) - set(exclude))
    if size > len(candidates):
        raise SampleError(f"{size} crates demandées, seulement {len(candidates)} disponibles")
    return sorted(candidates, key=lambda crate: _fingerprint(batch, crate))[:size]


def _fingerprint(batch: str, crate: str) -> str:
    return hashlib.sha256(f"{batch}:{crate}".encode()).hexdigest()


def read_population(path: Path) -> list[str]:
    """Les noms de crates d'un instantané, sans les commentaires (`#`) ni les lignes vides."""
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def fetch_population(size: int) -> list[str]:
    """Les `size` crates les plus téléchargées ces 90 derniers jours, dans l'ordre."""
    names: list[str] = []
    page = 1
    while len(names) < size:
        request = urllib.request.Request(
            _API.format(page=page), headers={"User-Agent": _USER_AGENT}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            crates = json.load(response)["crates"]
        if not crates:
            break
        names += [crate["name"] for crate in crates]
        page += 1
        time.sleep(1)  # une requête par seconde au plus
    return names[:size]


def _write_snapshot(names: list[str], size: int) -> Path:
    today = date.today().isoformat()
    path = SAMPLES_DIR / f"recent-downloads-top{size}-{today}.txt"
    header = (
        f"# Population de tirage : les {size} crates les plus téléchargées sur crates.io\n"
        f"# ces 90 derniers jours (tri recent-downloads), relevées le {today}.\n"
        "# Fichier écrit par `sample.py fetch` : ne pas modifier.\n"
    )
    SAMPLES_DIR.mkdir(exist_ok=True)
    path.write_text(header + "\n".join(names) + "\n", encoding="utf-8")
    return path


def _latest_snapshot() -> Path:
    snapshots = sorted(SAMPLES_DIR.glob("recent-downloads-top*.txt"))
    if not snapshots:
        raise SampleError("aucun instantané : lancer d'abord `sample.py fetch`")
    return snapshots[-1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="relève la population sur crates.io")
    fetch.add_argument("--size", type=int, default=2000)
    draw = commands.add_parser("draw", help="tire un lot dans le dernier instantané")
    draw.add_argument("batch", help="nom du lot, qui sert de graine (random-AAAA-MM-JJ)")
    draw.add_argument("-k", type=int, default=10, help="taille du lot")
    arguments = parser.parse_args()

    if arguments.command == "fetch":
        print(f"Écrit : {_write_snapshot(fetch_population(arguments.size), arguments.size)}")
    else:
        snapshot = _latest_snapshot()
        corpus = {label.crate for label in load_corpus(CORPUS_DIR, load_knowledge())}
        print(f"# Lot {arguments.batch}, tiré dans {snapshot.name}")
        for crate in draw_sample(read_population(snapshot), arguments.k, arguments.batch, corpus):
            print(crate)
