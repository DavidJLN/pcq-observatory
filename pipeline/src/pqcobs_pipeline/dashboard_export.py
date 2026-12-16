"""Export de l'entrepôt vers le tableau de bord public (phase 4).

Le tableau de bord est un site statique (GitHub Pages) : il ne lit pas la base DuckDB, mais
des fichiers JSON. Chacun est le résultat d'une requête SQL versionnée du dossier
`dashboard_queries/` : un fichier `<nom>.sql` donne un fichier `<nom>.json`. Tout chiffre
affiché remonte ainsi à une requête du dépôt (même exigence que pour les chiffres publiés
dans les README, constats S4 à S6 de l'audit).

Les fichiers produits sont commités (`dashboard/public/data/`) : la CI, où `data/` est vide,
construit le site avec eux, et une mise à jour des chiffres publiés se relit comme un diff.
D'où un format choisi pour la relecture : indentation, accents tels quels, ordre stable
(chaque requête finit par un `order by` complet).
"""

import json
from datetime import date, datetime
from pathlib import Path

import duckdb

QUERIES_DIR = Path(__file__).parent / "dashboard_queries"


def export(warehouse: Path, out_dir: Path, queries: Path = QUERIES_DIR) -> list[Path]:
    """Exécute chaque requête de `queries` sur `warehouse` et écrit son résultat dans
    `out_dir`, en tableau d'objets JSON (une ligne de résultat, un objet). Renvoie les
    fichiers écrits, dans l'ordre des noms.

    Le dossier de sortie appartient à l'export : un `.json` sans requête correspondante est
    supprimé, sinon il resterait publié, figé à sa dernière valeur.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    # Lecture seule : une requête qui tenterait d'écrire échoue, et l'entrepôt reste celui
    # que dbt a construit et testé.
    with duckdb.connect(str(warehouse), read_only=True) as db:
        for query in sorted(queries.glob("*.sql")):
            relation = db.sql(query.read_text(encoding="utf-8"))
            records = [dict(zip(relation.columns, row, strict=True)) for row in relation.fetchall()]
            path = out_dir / f"{query.stem}.json"
            path.write_text(_to_json(records), encoding="utf-8")
            written.append(path)

    for stale in set(out_dir.glob("*.json")) - set(written):
        stale.unlink()
    return written


def _to_json(records: list[dict]) -> str:
    # `ensure_ascii=False` garde « détectée » lisible dans les diffs, au lieu de « dé… ».
    return json.dumps(records, indent=2, ensure_ascii=False, default=_iso_date) + "\n"


def _iso_date(value: object) -> str:
    """JSON n'a pas de type date : on écrit la forme ISO 8601, qui se trie comme du texte."""
    if isinstance(value, date | datetime):
        return value.isoformat()
    raise TypeError(f"type non exportable en JSON : {type(value).__name__}")
