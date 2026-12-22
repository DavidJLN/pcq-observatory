"""Le dump quotidien de crates.io : extraction des tables utiles, calcul de la population.

crates.io publie chaque nuit une copie de la partie publique de sa base PostgreSQL
(https://static.crates.io/db-dump.tar.gz, ~2,5 Go) : une archive tar.gz avec un fichier CSV
par table, sous un dossier racine daté (`2026-12-11-020012/data/crates.csv`…). Pour des
milliers de crates, c'est la source recommandée par crates.io, plutôt que des milliers
d'appels à son API.

Tables utilisées (colonnes relevées sur le dump du 2026-12-11) :
- `crates` : `id`, `name` ;
- `versions` : une ligne par version publiée (`num` = numéro, `tar_sha256` = empreinte de
  l'archive `.crate`, `yanked` = retirée) ;
- `default_versions` : la version par défaut de chaque crate, choisie par crates.io (la plus
  haute version stable non retirée, s'il y en a une) ;
- `version_downloads` : téléchargements par version et par jour, sur les 90 derniers jours
  seulement (l'historique complet est archivé à part par crates.io).
"""

import csv
import io
import json
import shutil
import sys
import tarfile
import urllib.request
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import IO

DUMP_URL = "https://static.crates.io/db-dump.tar.gz"

# Taille visée par le scan : les 2 000 crates les plus téléchargées.
POPULATION_SIZE = 2000

# Colonnes à garder, par table, pour calculer la population.
POPULATION_COLUMNS: Mapping[str, Sequence[str]] = {
    "crates": ["id", "name"],
    "versions": ["id", "crate_id", "num", "yanked", "tar_sha256"],
    "default_versions": ["crate_id", "version_id"],
    "version_downloads": ["version_id", "downloads"],
}


# crates.io demande aux clients automatiques un User-Agent qui les identifie.
_USER_AGENT = "pqcobs-pipeline"


def download(url: str, path: Path) -> None:
    """Télécharge `url` dans `path`, en flux (sans tout garder en mémoire).

    On écrit d'abord dans un fichier voisin, renommé à la fin : un téléchargement interrompu
    ne laisse jamais une archive tronquée sous le nom attendu.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as out:
        shutil.copyfileobj(response, out, length=1024 * 1024)
    partial.replace(path)


@dataclass(frozen=True)
class CrateRelease:
    """Une crate de la population, à la version qui sera scannée."""

    name: str
    version: str
    checksum: str  # SHA-256 de l'archive `.crate`, en hexadécimal (comme dans l'index)
    recent_downloads: int  # téléchargements des 90 derniers jours, toutes versions confondues


def extract_tables(archive: Path, destination: Path, columns: Mapping[str, Sequence[str]]) -> str:
    """Écrit dans `destination` les `columns` de chaque table demandée ; renvoie la date du dump.

    L'archive est lue au fil de l'eau (mode `r|gz` : flux, sans retour en arrière), membre par
    membre, sans jamais être décompressée entière : le dump complet pèse ~10 Go décompressé,
    surtout à cause des `readme` de `crates.csv`.
    """
    # Un `readme` dépasse souvent la taille de champ maximale par défaut du module csv
    # (128 Kio). Réglage global au module csv : sans effet ailleurs dans ce programme.
    csv.field_size_limit(sys.maxsize)
    destination.mkdir(parents=True, exist_ok=True)
    timestamp = ""
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            name = member.name.rsplit("/", 1)[-1]
            table = name.removesuffix(".csv")
            if name == "metadata.json":
                timestamp = json.load(_member(tar, member))["timestamp"]
            elif member.name.endswith(f"/data/{name}") and table in columns:
                _write_columns(_member(tar, member), destination / name, columns[table])
    return timestamp


def _member(tar: tarfile.TarFile, member: tarfile.TarInfo) -> IO[str]:
    """Le contenu texte d'un membre de l'archive, lisible ligne à ligne."""
    raw = tar.extractfile(member)
    if raw is None:
        raise ValueError(f"{member.name} n'est pas un fichier")
    # En lecture de flux, l'objet renvoyé ne sait pas répondre à `seekable()` (Python 3.12),
    # ce qu'exige `TextIOWrapper` : on l'enveloppe dans un flux binaire minimal.
    # `newline=""` : les fins de ligne sont laissées au module csv, qui gère celles qui
    # apparaissent à l'intérieur d'un champ entre guillemets (un `readme` sur plusieurs lignes).
    return io.TextIOWrapper(io.BufferedReader(_Unseekable(raw)), encoding="utf-8", newline="")


class _Unseekable(io.RawIOBase):
    def __init__(self, source: IO[bytes]) -> None:
        self._source = source

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: bytearray) -> int:  # type: ignore[override]
        data = self._source.read(len(buffer))
        buffer[: len(data)] = data
        return len(data)


def _write_columns(source: IO[str], path: Path, columns: Sequence[str]) -> None:
    reader = csv.reader(source)
    header = next(reader)
    indices = [header.index(column) for column in columns]
    with path.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(columns)
        for row in reader:
            writer.writerow([row[i] for i in indices])


def read_population(tables: Path, size: int = POPULATION_SIZE) -> list[CrateRelease]:
    """Les `size` crates les plus téléchargées ces 90 derniers jours, à leur version par défaut.

    Lit les tables extraites avec `POPULATION_COLUMNS`. Une crate dont la version par défaut
    est retirée (toutes ses versions le sont) est écartée. À téléchargements égaux, l'ordre
    alphabétique départage, pour un résultat indépendant de l'ordre des lignes du dump.
    """
    names = {row["id"]: row["name"] for row in _rows(tables / "crates.csv")}
    default_ids = {row["version_id"] for row in _rows(tables / "default_versions.csv")}

    crate_of_version: dict[str, str] = {}
    defaults: dict[str, dict[str, str]] = {}  # crate_id → sa version par défaut
    for row in _rows(tables / "versions.csv"):
        crate_of_version[row["id"]] = row["crate_id"]
        if row["id"] in default_ids:
            defaults[row["crate_id"]] = row

    downloads: dict[str, int] = defaultdict(int)  # crate_id → téléchargements récents
    for row in _rows(tables / "version_downloads.csv"):
        crate_id = crate_of_version.get(row["version_id"])
        if crate_id is not None:
            downloads[crate_id] += int(row["downloads"])

    releases = [
        CrateRelease(
            name=names[crate_id],
            version=default["num"],
            # Type `bytea` de PostgreSQL : octets exportés en hexadécimal, précédés de `\x`.
            checksum=default["tar_sha256"].removeprefix("\\x"),
            recent_downloads=downloads[crate_id],
        )
        for crate_id, default in defaults.items()
        if default["yanked"] != "t" and crate_id in names  # booléens PostgreSQL : `t` / `f`
    ]
    releases.sort(key=lambda r: (-r.recent_downloads, r.name))
    return releases[:size]


def write_population(releases: Sequence[CrateRelease], path: Path, dump_timestamp: str) -> None:
    """Écrit l'instantané de la population : une ligne JSON par crate, avec son rang.

    Chaque ligne porte la date du dump : l'entrepôt (phase 3) empile les instantanés et suit
    ainsi, dump après dump, quelles crates dominent et à quelle version.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = (
        json.dumps(
            {
                "dump": dump_timestamp,
                "rank": rank,
                "crate": release.name,
                "version": release.version,
                "checksum": release.checksum,
                "recent_downloads": release.recent_downloads,
            }
        )
        + "\n"
        for rank, release in enumerate(releases, start=1)
    )
    path.write_text("".join(lines), encoding="utf-8")


def latest_population(snapshots: Path) -> list[CrateRelease]:
    """La population du dernier dump, relue depuis son instantané (`[]` s'il n'y en a aucun).

    Les instantanés s'appellent `AAAA-MM-JJ.jsonl` : l'ordre alphabétique est l'ordre
    chronologique.
    """
    paths = sorted(snapshots.glob("*.jsonl"))
    if not paths:
        return []
    return [
        CrateRelease(row["crate"], row["version"], row["checksum"], row["recent_downloads"])
        for row in map(json.loads, paths[-1].read_text(encoding="utf-8").splitlines())
    ]


def latest_dump_date(snapshots: Path) -> date | None:
    """La date du dernier dump, lue dans le nom de son instantané (`None` s'il n'y en a aucun)."""
    names = [path.stem for path in snapshots.glob("*.jsonl")]
    return date.fromisoformat(max(names)) if names else None


def _rows(path: Path) -> Iterator[dict[str, str]]:
    """Les lignes d'un CSV extrait, une à la fois (les tables complètes ne tiennent pas toutes
    en mémoire sous forme de dictionnaires)."""
    with path.open(newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)
