"""Chiffres d'un passage que l'entrepôt ne contient pas : durées des scans et dépendances
absentes de la base de connaissances.

Tout chiffre publié d'un passage doit pouvoir être refait par une commande versionnée
(constats S4 à S6 de l'audit). La plupart se tirent de l'entrepôt (`warehouse/analyses/`).
Deux n'y sont pas :
- les **durées** : seul l'historique de Dagster les connaît (`$DAGSTER_HOME`, hors git). Les
  scans eux-mêmes n'en gardent pas, volontairement : leurs fichiers sont reproductibles octet
  pour octet, et une durée varie d'une exécution à l'autre ;
- les **dépendances absentes de la base** : N1 ne note que celles qu'elle connaît. On relit
  donc les manifestes des sources téléchargées (`data/sources/`).

Usage, depuis la racine du dépôt (venv activé) :

    export DAGSTER_HOME="$PWD/data/dagster"
    python -m pqcobs_pipeline.pass_report durations --dump 2026-12-11 --detector 0.0.1-d42b62b2de08
    python -m pqcobs_pipeline.pass_report dependencies --dump 2026-12-11 --top 30
"""

import argparse
import json
import statistics
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pqcobs.knowledge import KnowledgeBase, load_knowledge
from pqcobs.manifest import read_dependencies

# Même dossier par défaut que le pipeline (`definitions.DEFAULT_DATA_DIR`), sans importer
# ses définitions : les charger régénère le manifeste dbt, inutile pour un comptage.
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data"


@dataclass(frozen=True)
class ScanRun:
    """Une exécution réussie du scan d'une partition (`nom@version`), en secondes Unix."""

    partition: str
    start: float
    end: float

    @property
    def seconds(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class DurationSummary:
    """Les durées d'un passage, telles que publiées dans pipeline/README.md."""

    scans: int
    median_seconds: float
    p95_seconds: float
    slowest: str
    slowest_seconds: float
    wall_minutes: float  # du premier départ à la dernière fin


def summarize_durations(runs: Sequence[ScanRun]) -> DurationSummary:
    """Médiane, 95ᵉ centile, pire cas et durée totale des exécutions `runs`.

    Le 95ᵉ centile est celui du « rang le plus proche » : la valeur de rang ⌊0,95 × n⌋ de la
    liste triée. C'est une durée réellement observée, sans interpolation.
    """
    if not runs:
        raise ValueError("aucun scan : rien à résumer (dump ou détecteur sans exécution ?)")
    ordered = sorted(runs, key=lambda r: r.seconds)
    durations = [r.seconds for r in ordered]
    return DurationSummary(
        scans=len(runs),
        median_seconds=statistics.median(durations),
        p95_seconds=durations[min(int(0.95 * len(durations)), len(durations) - 1)],
        slowest=ordered[-1].partition,
        slowest_seconds=ordered[-1].seconds,
        wall_minutes=(max(r.end for r in runs) - min(r.start for r in runs)) / 60,
    )


def unknown_dependencies(manifests: Iterable[Path], kb: KnowledgeBase) -> Counter[str]:
    """Dépendances absentes de la base, en nombre de crates qui en dépendent.

    Mêmes règles que N1 (`read_dependencies`) : features par défaut, ni dépendances de
    développement ni de construction. Sert à repérer les crates à ajouter à la base ; dire
    lesquelles sont de la cryptographie reste un jugement humain.
    """
    counts: Counter[str] = Counter()
    for manifest in manifests:
        counts.update(name for name in read_dependencies(manifest) if name not in kb.crates)
    return counts


# --- Lecture des données réelles -------------------------------------------------------------
# Les fonctions ci-dessous ne font que lire : l'historique de Dagster, les populations, les
# sources. Elles ne sont pas testées à part : leur résultat se vérifie contre les chiffres
# publiés (pipeline/README.md).


def _population(data_dir: Path, dump: str) -> list[dict]:
    path = data_dir / "populations" / f"{dump}.jsonl"
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def scan_runs(detector: str, partitions: set[str]) -> list[ScanRun]:
    """Les exécutions qui ont produit les scans de `partitions` avec `detector`.

    Les exécutions Dagster ne portent pas le détecteur ; leurs matérialisations, si : Dagster
    y note la `code_version` de l'asset, ici l'empreinte du détecteur. On part donc des
    matérialisations de `crate_scan`, puis on retrouve leur exécution. Une partition scannée
    deux fois par le même détecteur garde la dernière.
    """
    from dagster import AssetKey, DagsterInstance  # import local : lent, et inutile aux tests

    instance = DagsterInstance.get()  # lit $DAGSTER_HOME
    run_of_partition: dict[str, str] = {}
    cursor = None
    while True:
        result = instance.fetch_materializations(AssetKey("crate_scan"), limit=1000, cursor=cursor)
        for record in result.records:
            materialization = record.asset_materialization
            if (
                materialization is not None
                and materialization.partition in partitions
                and (materialization.tags or {}).get("dagster/code_version") == detector
            ):
                # Les enregistrements viennent du plus récent au plus ancien : le premier vu
                # est le dernier scan.
                run_of_partition.setdefault(materialization.partition, record.run_id)
        if not result.has_more:
            break
        cursor = result.cursor

    runs = []
    for partition, run_id in run_of_partition.items():
        record = instance.get_run_record_by_id(run_id)
        if record is not None and record.start_time is not None and record.end_time is not None:
            runs.append(ScanRun(partition, record.start_time, record.end_time))
    return runs


def _durations(arguments: argparse.Namespace) -> None:
    partitions = {
        f"{r['crate']}@{r['version']}" for r in _population(arguments.data, arguments.dump)
    }
    summary = summarize_durations(scan_runs(arguments.detector, partitions))
    print(f"Scans : {summary.scans} sur {len(partitions)}")
    print(f"Durée totale : {summary.wall_minutes:.1f} min")
    print(
        f"Par exécution : médiane {summary.median_seconds:.2f} s, "
        f"95ᵉ centile {summary.p95_seconds:.2f} s, "
        f"pire {summary.slowest_seconds:.2f} s ({summary.slowest})"
    )


def _dependencies(arguments: argparse.Namespace) -> None:
    population = _population(arguments.data, arguments.dump)
    manifests = [
        arguments.data / "sources" / f"{r['crate']}-{r['version']}" / "Cargo.toml"
        for r in population
    ]
    missing = [m for m in manifests if not m.is_file()]
    counts = unknown_dependencies((m for m in manifests if m.is_file()), load_knowledge())
    print(f"Manifestes lus : {len(manifests) - len(missing)} sur {len(manifests)}")
    for name, crates in counts.most_common(arguments.top):
        print(f"{crates:5d}  {name}")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR, help="dossier data/")
    commands = parser.add_subparsers(required=True)

    durations = commands.add_parser("durations", help="durées des scans d'un passage")
    durations.add_argument("--dump", required=True, help="jour du dump (AAAA-MM-JJ)")
    durations.add_argument("--detector", required=True, help="empreinte du détecteur")
    durations.set_defaults(handler=_durations)

    dependencies = commands.add_parser(
        "dependencies", help="dépendances absentes de la base, par nombre de crates"
    )
    dependencies.add_argument("--dump", required=True, help="jour du dump (AAAA-MM-JJ)")
    dependencies.add_argument("--top", type=int, default=30, help="nombre de lignes affichées")
    dependencies.set_defaults(handler=_dependencies)

    arguments = parser.parse_args(argv)
    arguments.handler(arguments)


if __name__ == "__main__":
    main()
