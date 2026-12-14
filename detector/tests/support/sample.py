"""Tirage au hasard, reproductible, des lots du corpus.

Usage, depuis la racine du dépôt (venv activé) :

    python detector/tests/support/sample.py fetch            # instantané de la population
    python detector/tests/support/sample.py stratum          # sous-population « crypto »
    python detector/tests/support/sample.py draw LOT -k 10   # tire un lot dans l'instantané
    python detector/tests/support/sample.py draw LOT -k 10 --population FICHIER

La population est un instantané des crates les plus téléchargées sur crates.io ces 90
derniers jours (`--size`, 2 000 par défaut : la taille visée par le scan de la phase 2).
Il est conservé dans `corpus/samples/` : le tirage peut ainsi être refait à l'identique.

Le tirage trie la population par empreinte SHA-256 de `LOT:crate` et garde les premières :
- reproductible, et indépendant de la version de Python (pas de `random`) ;
- non manipulable : le nom du lot sert de graine et doit être fixé **avant** le tirage
  (convention : `random-AAAA-MM-JJ`, la date du tirage). Retirer avec un autre nom pour
  obtenir un lot « plus facile » se verrait dans l'historique du dépôt.

La plupart des crates populaires n'ont aucune crypto. La sous-population « crypto »
(`stratum`) garde celles dont la dernière version stable dépend directement d'une crate de
la base de connaissances (dépendance normale ou de construction, optionnelle ou non), ou qui
y figurent elles-mêmes. Elle se calcule depuis l'index de crates.io, sans le détecteur. Une
crate qui recode de la crypto sans dépendre de la base n'y est pas : un tirage dans cette
sous-population estime bien la précision, mais surestime le rappel.
"""

import argparse
import hashlib
import json
import re
import time
import urllib.request
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from corpus_labels import CORPUS_DIR, load_corpus
from pqcobs.knowledge import load_knowledge

SAMPLES_DIR = CORPUS_DIR / "samples"
_API = "https://crates.io/api/v1/crates?sort=recent-downloads&per_page=100&page={page}"
# Politique d'accès de crates.io : au plus une requête par seconde, et un User-Agent qui
# désigne l'outil.
_USER_AGENT = "pqcobs-corpus-sampling"
_INDEX = "https://index.crates.io/{path}"
_STABLE = re.compile(r"(\d+)\.(\d+)\.(\d+)(\+.*)?")  # sans pré-version (`-rc.1`)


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


def latest_stable(records: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """La version stable la plus haute, non retirée (`yanked`), parmi les entrées d'index."""
    stable = [
        (tuple(int(part) for part in match.groups()[:3]), record)
        for record in records
        if not record.get("yanked") and (match := _STABLE.fullmatch(record["vers"]))
    ]
    return max(stable, key=lambda item: item[0])[1] if stable else None


def crypto_stratum(
    population: Sequence[str],
    index: Mapping[str, Sequence[Mapping[str, Any]]],
    kb_crates: Collection[str],
) -> list[str]:
    """Les crates de `population` concernées par la crypto, dans l'ordre de la population.

    Concernée : la crate est dans la base, ou sa dernière version stable dépend directement
    d'une crate de la base (hors dépendances de développement et de construction, jamais
    livrées : tests, exemples, `build.rs`).
    Une dépendance renommée compte sous son vrai nom (`package`).
    """
    kept = []
    for crate in population:
        record = latest_stable(index.get(crate, []))
        if record is None:
            continue
        dependencies = {
            dependency.get("package") or dependency["name"]
            for dependency in record["deps"]
            if dependency.get("kind") not in ("dev", "build")
        }
        if crate in kb_crates or dependencies & set(kb_crates):
            kept.append(crate)
    return kept


def fetch_index(crate: str) -> list[dict[str, Any]]:
    """Les entrées de l'index crates.io d'une crate (une par version publiée)."""
    name = crate.lower()
    if len(name) <= 2:
        path = f"{len(name)}/{name}"
    elif len(name) == 3:
        path = f"3/{name[0]}/{name}"
    else:
        path = f"{name[:2]}/{name[2:4]}/{name}"
    request = urllib.request.Request(_INDEX.format(path=path), headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return [json.loads(line) for line in response.read().decode().splitlines() if line]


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


def _write_stratum(population_file: Path) -> Path:
    population = read_population(population_file)
    kb_crates = sorted(load_knowledge().crates)
    index = {}
    for crate in population:
        index[crate] = fetch_index(crate)
        time.sleep(0.1)  # l'index est servi par un CDN ; on reste néanmoins sobre
    stratum = crypto_stratum(population, index, kb_crates)
    path = SAMPLES_DIR / f"crypto-stratum-{population_file.name}"
    header = (
        f"# Sous-population « crypto » de {population_file.name} : {len(stratum)} crates\n"
        "# dont la dernière version stable dépend directement d'une crate de la base de\n"
        "# connaissances (hors dépendances de développement), ou qui y figurent.\n"
        f"# Calculée le {date.today().isoformat()} depuis index.crates.io, avec la base :\n"
        f"# {', '.join(kb_crates)}\n"
        "# Fichier écrit par `sample.py stratum` : ne pas modifier.\n"
    )
    path.write_text(header + "\n".join(stratum) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="relève la population sur crates.io")
    fetch.add_argument("--size", type=int, default=2000)
    draw = commands.add_parser("draw", help="tire un lot dans le dernier instantané")
    draw.add_argument("batch", help="nom du lot, qui sert de graine (random-AAAA-MM-JJ)")
    draw.add_argument("-k", type=int, default=10, help="taille du lot")
    draw.add_argument("--population", type=Path, help="instantané où tirer (défaut : le dernier)")
    commands.add_parser(
        "stratum", help="calcule la sous-population « crypto » du dernier instantané"
    )
    arguments = parser.parse_args()

    if arguments.command == "fetch":
        print(f"Écrit : {_write_snapshot(fetch_population(arguments.size), arguments.size)}")
    elif arguments.command == "stratum":
        print(f"Écrit : {_write_stratum(_latest_snapshot())}")
    else:
        snapshot = arguments.population or _latest_snapshot()
        corpus = {label.crate for label in load_corpus(CORPUS_DIR, load_knowledge())}
        print(f"# Lot {arguments.batch}, tiré dans {snapshot.name}")
        for crate in draw_sample(read_population(snapshot), arguments.k, arguments.batch, corpus):
            print(crate)
