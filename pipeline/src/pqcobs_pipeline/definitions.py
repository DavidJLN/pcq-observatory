"""Point d'entrée Dagster : les assets du pipeline et l'objet `Definitions` qui les regroupe.

`dagster dev` (lancé depuis pipeline/) importe ce module et lit `defs` (voir `[tool.dagster]`
dans pyproject.toml).
"""

from pathlib import Path

import pqcobs
from dagster import ConfigurableResource, Definitions, MetadataValue, Output, asset

from pqcobs_pipeline.crates_io import (
    DUMP_URL,
    POPULATION_COLUMNS,
    POPULATION_SIZE,
    CrateRelease,
    download,
    extract_tables,
    read_population,
)

# pipeline/src/pqcobs_pipeline/ → src/ → pipeline/ → racine du dépôt. Le dossier `data/` est
# ignoré par git (données téléchargées ou produites).
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data"


# --- Ressources ------------------------------------------------------------------------------
# Une *ressource* Dagster est un objet fourni aux assets par le pipeline plutôt que créé par
# eux : un système extérieur, un emplacement de stockage. Elle se remplace sans toucher aux
# assets (une URL `file://` et un dossier temporaire dans les tests, par exemple).


class CratesIo(ConfigurableResource):
    """crates.io, vu du pipeline : l'adresse de son dump quotidien."""

    dump_url: str = DUMP_URL


class DataDirectory(ConfigurableResource):
    """Le dossier où le pipeline range ce qu'il télécharge et produit."""

    path: str

    @property
    def root(self) -> Path:
        return Path(self.path)


# --- Assets ----------------------------------------------------------------------------------


# Le décorateur `@asset` transforme la fonction en asset : son nom devient la clé de l'asset,
# sa valeur de retour la donnée produite. Les paramètres de la fonction déclarent les assets
# dont elle dépend (c'est ainsi que Dagster construit le graphe) et les ressources qu'elle
# utilise (reconnues à leur type).
@asset
def detector_version() -> str:
    """Version du détecteur `pqcobs` utilisé pour le scan."""
    return pqcobs.__version__


@asset
def crates_io_dump(crates_io: CratesIo, data_directory: DataDirectory) -> Output[str]:
    """Les tables utiles du dump de crates.io, extraites en CSV allégés (chemin du dossier)."""
    folder = data_directory.root / "crates-io-dump"
    archive = folder / "db-dump.tar.gz"
    download(crates_io.dump_url, archive)
    tables = folder / "tables"
    timestamp = extract_tables(archive, tables, POPULATION_COLUMNS)
    # `Output` accompagne la valeur de métadonnées, affichées dans l'interface et conservées
    # dans l'historique : ici, la date du dump utilisé.
    return Output(str(tables), metadata={"dump_timestamp": timestamp})


@asset
def population(crates_io_dump: str) -> Output[list[CrateRelease]]:
    """Les crates à scanner : les plus téléchargées ces 90 jours, à leur version par défaut."""
    releases = read_population(Path(crates_io_dump), POPULATION_SIZE)
    return Output(
        releases,
        metadata={
            "crates": len(releases),
            "first": MetadataValue.md(
                "\n".join(f"- {r.name} {r.version} ({r.recent_downloads})" for r in releases[:10])
            ),
        },
    )


defs = Definitions(
    assets=[detector_version, crates_io_dump, population],
    resources={
        "crates_io": CratesIo(),
        "data_directory": DataDirectory(path=str(DEFAULT_DATA_DIR)),
    },
)
