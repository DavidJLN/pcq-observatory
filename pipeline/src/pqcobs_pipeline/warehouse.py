"""L'entrepôt vu du pipeline : la fraîcheur de son manifeste dbt et de ses données.

`dagster-dbt` construit les assets de l'entrepôt d'après le *manifeste* de dbt
(`target/manifest.json`, produit par `dbt parse`), pas d'après les fichiers du projet. Un
manifeste plus ancien qu'un modèle ou qu'un test décrit donc un autre projet que celui du
dépôt : un modèle ajouté manque au graphe, un test renommé est introuvable à l'exécution.
"""

from pathlib import Path

# Ce que dbt écrit lui-même à chaque exécution (dont le manifeste) : sans effet sur le projet.
DBT_OUTPUTS = {"target", "logs", "dbt_packages"}


def manifest_is_stale(project_dir: Path, manifest: Path) -> bool:
    """Le manifeste manque, ou un fichier du projet dbt a été modifié après lui."""
    if not manifest.exists():
        return True
    built = manifest.stat().st_mtime
    return any(path.stat().st_mtime > built for path in _project_files(project_dir))


def latest_input_time(data_dir: Path) -> float | None:
    """L'instant (secondes Unix) où les données lues par l'entrepôt ont changé pour la dernière
    fois ; `None` s'il n'y en a pas encore.

    Les fichiers font foi, pas l'historique de Dagster, comme pour l'incrémental des scans.
    `scan.json` suffit à dater un scan : ses trois fichiers sont publiés ensemble.
    """
    inputs = ["populations/*.jsonl", "scans/*/*/scan.json", "knowledge/*/algorithms.jsonl"]
    return max(
        (path.stat().st_mtime for pattern in inputs for path in data_dir.glob(pattern)),
        default=None,
    )


def _project_files(project_dir: Path) -> list[Path]:
    # Les fichiers cachés (`.user.yml`, que dbt écrit au premier lancement) sont ignorés
    # comme les sorties de dbt.
    return [
        path
        for path in project_dir.rglob("*")
        if path.is_file()
        and not any(
            part in DBT_OUTPUTS or part.startswith(".")
            for part in path.relative_to(project_dir).parts
        )
    ]
