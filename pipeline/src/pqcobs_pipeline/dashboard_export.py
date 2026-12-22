"""Export de l'entrepôt vers le tableau de bord public (phase 4).

Le tableau de bord est un site statique (GitHub Pages) : il ne lit pas la base DuckDB, mais
des fichiers JSON. Chacun est le résultat d'une requête SQL versionnée du dossier
`dashboard_queries/` : un fichier `<nom>.sql` donne un fichier `<nom>.json`. Tout chiffre
affiché remonte ainsi à une requête du dépôt (même exigence que pour les chiffres publiés
dans les README, constats S4 à S6 de l'audit).

Certains chiffres ne sont pas dans l'entrepôt : la précision et le rappel du détecteur,
mesurés sur le corpus étiqueté (`detector/tests/corpus/RESULTS.json`). L'export les recopie
tels quels à côté, pour que le tableau de bord n'ait qu'un dossier de données et ne présente
jamais un statut sans la précision du niveau qui l'a produit.

Les fichiers produits sont commités (`dashboard/public/data/`) : la CI, où `data/` est vide,
construit le site avec eux, et une mise à jour des chiffres publiés se relit comme un diff.
D'où un format choisi pour la relecture : indentation, accents tels quels, ordre stable
(chaque requête finit par un `order by` complet).

Dans Dagster, l'export est l'asset `dashboard_data`, en aval des modèles dbt (job
`build_warehouse`). Sans Dagster, après un `dbt build` lancé à la main, depuis la racine du
dépôt (venv activé) :

    python -m pqcobs_pipeline.dashboard_export
"""

import argparse
import json
import shutil
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path

import duckdb

QUERIES_DIR = Path(__file__).parent / "dashboard_queries"

# Le pipeline tourne depuis le dépôt (comme pass_report) :
# src/pqcobs_pipeline/ → src/ → pipeline/ → racine du dépôt.
_ROOT = Path(__file__).resolve().parents[3]

# La base construite par dbt (data/, ignoré par git), et le dossier publié du tableau de bord
# (commité : Vite copie tel quel le contenu de public/ dans le site construit).
DEFAULT_WAREHOUSE = _ROOT / "data" / "warehouse.duckdb"
DEFAULT_OUT_DIR = _ROOT / "dashboard" / "public" / "data"

# Les mesures du corpus, écrites par detector/tests/support/measure.py.
CORPUS_RESULTS = _ROOT / "detector" / "tests" / "corpus" / "RESULTS.json"

# Fichiers recopiés tels quels : nom publié → fichier source.
COPIES: Mapping[str, Path] = {"corpus_measures.json": CORPUS_RESULTS}


def export(
    warehouse: Path,
    out_dir: Path,
    queries: Path = QUERIES_DIR,
    copies: Mapping[str, Path] = COPIES,
) -> list[Path]:
    """Exécute chaque requête de `queries` sur `warehouse` et écrit son résultat dans
    `out_dir`, en tableau d'objets JSON (une ligne de résultat, un objet), puis y recopie
    les fichiers de `copies`. Renvoie les fichiers écrits : les requêtes dans l'ordre des
    noms, puis les copies.

    Le dossier de sortie appartient à l'export : un `.json` qu'il n'a pas écrit est
    supprimé, sinon il resterait publié, figé à sa dernière valeur.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    # Lecture seule : une requête qui tenterait d'écrire échoue, et l'entrepôt reste celui
    # que dbt a construit et testé.
    with duckdb.connect(str(warehouse), read_only=True) as db:
        written = write_results(db, sorted(queries.glob("*.sql")), out_dir)

    for name, source in copies.items():
        # copyfile lève FileNotFoundError si la source manque : pas de publication sans
        # la précision.
        written.append(Path(shutil.copyfile(source, out_dir / name)))

    for stale in set(out_dir.glob("*.json")) - set(written):
        stale.unlink()
    return written


def write_results(
    db: duckdb.DuckDBPyConnection, queries: Sequence[Path], out_dir: Path
) -> list[Path]:
    """Écrit le résultat de chaque requête dans `out_dir`, en `<nom de la requête>.json`.

    Partagé avec les rapports (`report_export.py`) : même format, mêmes diffs lisibles.
    """
    written = []
    for query in queries:
        relation = db.sql(query.read_text(encoding="utf-8"))
        records = [dict(zip(relation.columns, row, strict=True)) for row in relation.fetchall()]
        path = out_dir / f"{query.stem}.json"
        path.write_text(_to_json(records), encoding="utf-8")
        written.append(path)
    return written


def _to_json(records: list[dict]) -> str:
    # `ensure_ascii=False` garde « détectée » lisible dans les diffs, au lieu de « dé… ».
    return json.dumps(records, indent=2, ensure_ascii=False, default=_iso_date) + "\n"


def _iso_date(value: object) -> str:
    """JSON n'a pas de type date : on écrit la forme ISO 8601, qui se trie comme du texte."""
    if isinstance(value, date | datetime):
        return value.isoformat()
    raise TypeError(f"type non exportable en JSON : {type(value).__name__}")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--warehouse", type=Path, default=DEFAULT_WAREHOUSE, help="base DuckDB de l'entrepôt"
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT_DIR, help="dossier des données publiées"
    )
    arguments = parser.parse_args(argv)
    for path in export(arguments.warehouse, arguments.out):
        print(f"Écrit : {path}")


if __name__ == "__main__":
    main()
