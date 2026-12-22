"""Point d'entrée Dagster : les assets du pipeline et l'objet `Definitions` qui les regroupe.

`dagster dev` (lancé depuis pipeline/) importe ce module et lit `defs` (voir `[tool.dagster]`
dans pyproject.toml).

Le graphe : `crates_io_dump` → `population` → `crate_scan` (une partition par crate), et à
part `knowledge_base`, l'export de la base de connaissances pour l'entrepôt. Puis les modèles
dbt de l'entrepôt, et `dashboard_data`, l'export des données du tableau de bord.

Fichiers produits, sous le dossier de données (`data/` à la racine du dépôt) :
- `crates-io-dump/` : l'archive du dump et ses tables allégées (écrasées à chaque dump) ;
- `populations/<date du dump>.jsonl` : un instantané par dump, jamais réécrit ;
- `sources/<crate>-<version>/` : les sources téléchargées et vérifiées (cache) ;
- `scans/<détecteur>/<crate>@<version>/` : les résultats, un dossier par détecteur ;
- `knowledge/<détecteur>/algorithms.jsonl` : le catalogue des algorithmes de ce détecteur.

Hors du dossier de données, `dashboard_data` écrit dans `dashboard/public/data/` (commité).
"""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path

from dagster import (
    AssetExecutionContext,
    AssetKey,
    ConfigurableResource,
    DagsterInstance,
    DagsterRunStatus,
    DefaultSensorStatus,
    Definitions,
    DynamicPartitionsDefinition,
    Failure,
    MaterializeResult,
    MetadataValue,
    Output,
    RetryRequested,
    RunRequest,
    RunsFilter,
    SensorEvaluationContext,
    SensorResult,
    SkipReason,
    asset,
    define_asset_job,
    sensor,
)
from dagster_dbt import (
    DagsterDbtTranslator,
    DagsterDbtTranslatorSettings,
    DbtCliResource,
    DbtProject,
    dbt_assets,
)
from pqcobs.fetch import CRATES_IO, SourceError
from pqcobs.knowledge import KnowledgeBase, load_knowledge

from pqcobs_pipeline.automation import plan_scans, refresh_skip_reason, warehouse_skip_reason
from pqcobs_pipeline.crates_io import (
    DUMP_URL,
    POPULATION_COLUMNS,
    POPULATION_SIZE,
    CrateRelease,
    download,
    extract_tables,
    latest_dump_date,
    latest_population,
    read_population,
    write_population,
)
from pqcobs_pipeline.dashboard_export import DEFAULT_OUT_DIR, export
from pqcobs_pipeline.knowledge_export import write_algorithms
from pqcobs_pipeline.scan import (
    detector_fingerprint,
    partition_key,
    pending_releases,
    scan_release,
)
from pqcobs_pipeline.warehouse import latest_input_time, manifest_is_stale

# pipeline/src/pqcobs_pipeline/ → src/ → pipeline/ → racine du dépôt. Le dossier `data/` est
# ignoré par git (données téléchargées ou produites).
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[3] / "data"

# Identité du détecteur installé (version + empreinte de son code et de sa base), calculée au
# chargement des définitions : c'est la `code_version` du scan.
DETECTOR = detector_fingerprint()

# Relances d'une partition dont les sources n'ont pu être obtenues, et attente avant chacune
# (en secondes). Une coupure passagère de crates.io a le temps de se résorber, et une crate
# vraiment introuvable échoue au bout de 3 essais.
SCAN_RETRIES = 2
RETRY_DELAY = 30

# Une partition par crate de la population, de clé `nom@version`. Partitions *dynamiques* :
# leur liste est enregistrée dans l'instance Dagster au fil des dumps, par l'asset `population`.
crate_releases = DynamicPartitionsDefinition(name="crate_releases")


# --- Ressources ------------------------------------------------------------------------------
# Une *ressource* Dagster est un objet fourni aux assets par le pipeline plutôt que créé par
# eux : un système extérieur, un emplacement de stockage. Elle se remplace sans toucher aux
# assets (des URL `file://` et un dossier temporaire dans les tests, par exemple).


class CratesIo(ConfigurableResource):
    """crates.io, vu du pipeline : l'adresse de son dump quotidien et celle des archives."""

    dump_url: str = DUMP_URL
    crates_url: str = CRATES_IO


class DataDirectory(ConfigurableResource):
    """Le dossier où le pipeline range ce qu'il télécharge et produit."""

    path: str

    @property
    def root(self) -> Path:
        return Path(self.path)


class DashboardDirectory(ConfigurableResource):
    """Le dossier des données publiées du tableau de bord (commité, hors de `data/`)."""

    path: str

    @property
    def root(self) -> Path:
        return Path(self.path)


# --- Assets ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class ExtractedDump:
    """Les tables allégées d'un dump, et la date de ce dump."""

    tables: str  # chemin du dossier
    timestamp: str  # ex. 2026-12-11T02:00:12.683133801Z


# Le décorateur `@asset` transforme la fonction en asset : son nom devient la clé de l'asset,
# sa valeur de retour la donnée produite. Les paramètres de la fonction déclarent les assets
# dont elle dépend (c'est ainsi que Dagster construit le graphe) et les ressources qu'elle
# utilise (reconnues à leur type).
@asset
def crates_io_dump(crates_io: CratesIo, data_directory: DataDirectory) -> Output[ExtractedDump]:
    """Les tables utiles du dump de crates.io, extraites en CSV allégés."""
    folder = data_directory.root / "crates-io-dump"
    archive = folder / "db-dump.tar.gz"
    download(crates_io.dump_url, archive)
    tables = folder / "tables"
    timestamp = extract_tables(archive, tables, POPULATION_COLUMNS)
    # `Output` accompagne la valeur de métadonnées, affichées dans l'interface et conservées
    # dans l'historique : ici, la date du dump utilisé.
    return Output(ExtractedDump(str(tables), timestamp), metadata={"dump_timestamp": timestamp})


@asset
def population(
    context: AssetExecutionContext, crates_io_dump: ExtractedDump, data_directory: DataDirectory
) -> Output[list[CrateRelease]]:
    """Les crates à scanner : les plus téléchargées ces 90 jours, à leur version par défaut.

    Écrit l'instantané daté de la population et enregistre une partition de scan par crate.
    Ses métadonnées disent combien de crates restent à scanner avec le détecteur courant
    (`pending`).
    """
    releases = read_population(Path(crates_io_dump.tables), POPULATION_SIZE)
    day = crates_io_dump.timestamp[:10]  # AAAA-MM-JJ
    write_population(
        releases, data_directory.root / "populations" / f"{day}.jsonl", crates_io_dump.timestamp
    )

    # Les partitions déjà connues (scannées ou non) sont gardées : la liste ne fait que
    # grandir, une nouvelle version d'une crate ajoutant une nouvelle partition.
    known = set(context.instance.get_dynamic_partitions(crate_releases.name))
    new = [key for key in map(partition_key, releases) if key not in known]
    context.instance.add_dynamic_partitions(crate_releases.name, new)

    # Ce qui reste à scanner avec le détecteur courant : nouvelles versions et nouvelles
    # venues après un dump, toute la population après un changement de détecteur.
    pending = pending_releases(releases, data_directory.root / "scans", DETECTOR)

    return Output(
        releases,
        metadata={
            "crates": len(releases),
            "new_partitions": len(new),
            "detector": DETECTOR,
            "pending": len(pending),
            "first_pending": MetadataValue.md(
                "\n".join(f"- {partition_key(r)}" for r in pending[:20]) or "—"
            ),
            "first": MetadataValue.md(
                "\n".join(f"- {r.name} {r.version} ({r.recent_downloads})" for r in releases[:10])
            ),
        },
    )


@cache
def _knowledge() -> KnowledgeBase:
    # Chargée une fois par processus, pas à chaque partition.
    return load_knowledge()


@asset(partitions_def=crate_releases, code_version=DETECTOR)
def crate_scan(
    context: AssetExecutionContext,
    population: list[CrateRelease],
    crates_io: CratesIo,
    data_directory: DataDirectory,
) -> MaterializeResult:
    """Le scan d'une crate (N1 + N2) : CBOM, détections à plat et résumé, sur disque.

    Les fichiers sont l'unique résultat : l'asset ne renvoie que des métadonnées
    (`MaterializeResult`), rien n'est rangé par le gestionnaire d'E/S.

    Une erreur de sources (`SourceError`) est relancée : elle peut venir d'un transfert raté
    (délai dépassé, mais aussi archive tronquée, d'où un checksum faux). Les autres erreurs
    (analyse trop longue, bogue du détecteur) se reproduiraient à l'identique : la partition
    échoue tout de suite.
    """
    key = context.partition_key
    release = next((r for r in population if partition_key(r) == key), None)
    if release is None:
        # Partition d'un ancien dump, sortie depuis de la population : on ne sait plus quel
        # checksum attendre. `Failure` marque la partition en échec, avec ce message.
        raise Failure(f"{key} n'est plus dans la population : checksum inconnu")

    root = data_directory.root
    try:
        summary = scan_release(
            release,
            sources_dir=root / "sources",
            output_dir=root / "scans" / DETECTOR / key,
            kb=_knowledge(),
            detector=DETECTOR,
            crates_url=crates_io.crates_url,
        )
    except SourceError as error:
        # `RetryRequested` demande à Dagster de refaire l'étape après une attente, au plus
        # `max_retries` fois ; ensuite, l'étape échoue avec l'erreur d'origine (`from`).
        # Contrairement à une `RetryPolicy`, qui relance quelle que soit l'erreur, on choisit
        # ici lesquelles méritent un nouvel essai.
        raise RetryRequested(max_retries=SCAN_RETRIES, seconds_to_wait=RETRY_DELAY) from error
    return MaterializeResult(
        metadata={
            "detections": summary.detections,
            "algorithms": ", ".join(summary.algorithms) or "—",
        }
    )


@asset(code_version=DETECTOR)
def knowledge_base(data_directory: DataDirectory) -> MaterializeResult:
    """Le catalogue des algorithmes du détecteur courant, en JSON Lines, pour l'entrepôt.

    Rangé sous l'empreinte du détecteur, comme les scans : l'entrepôt relie chaque détection à
    la classification de la base qui l'a produite.
    """
    kb = _knowledge()
    write_algorithms(
        kb, data_directory.root / "knowledge" / DETECTOR / "algorithms.jsonl", detector=DETECTOR
    )
    return MaterializeResult(metadata={"algorithms": len(kb.algorithms), "detector": DETECTOR})


# --- Entrepôt ---------------------------------------------------------------------------------
# Le projet dbt de warehouse/ (phase 3), branché par `dagster-dbt`. Celui-ci lit le *manifeste*
# du projet (target/manifest.json, produit par `dbt parse`) et en tire un asset par modèle et
# un asset check par test dbt. Les sources dbt déclarent, dans `meta.dagster.asset_key`,
# l'asset du pipeline qui écrit leurs fichiers : le graphe va du dump jusqu'aux indicateurs.

WAREHOUSE_DIR = Path(__file__).resolve().parents[3] / "warehouse"

warehouse_project = DbtProject(project_dir=WAREHOUSE_DIR)
# Le manifeste n'est pas versionné (target/ est ignoré par git). On le produit (`dbt parse`,
# quelques secondes) s'il manque (dépôt fraîchement cloné, CI) ou s'il est plus ancien qu'un
# fichier du projet dbt : Dagster exécute toujours le projet tel qu'il est dans le dépôt.
# Pas à chaque chargement : chaque exécution de scan recharge ces définitions dans son
# processus, et la comparaison des dates ne coûte presque rien.
if manifest_is_stale(WAREHOUSE_DIR, warehouse_project.manifest_path):
    warehouse_project.preparer.prepare(warehouse_project)

# La ressource qui lance dbt dans un processus à part, depuis warehouse/ (où il trouve
# profiles.yml).
warehouse_resource = DbtCliResource(project_dir=warehouse_project)


@contextmanager
def _environment(**variables: str) -> Iterator[None]:
    """Pose des variables d'environnement le temps du bloc, puis rétablit les anciennes."""
    previous = {name: os.environ.get(name) for name in variables}
    os.environ.update(variables)
    try:
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


# Le *traducteur* dit comment un nœud dbt devient un asset Dagster. Un seul réglage change :
# deux sources dbt (scans et détections) sont écrites par le même asset, `crate_scan`, et
# portent donc la même clé, ce que dagster-dbt refuse par défaut. Les modèles, eux, gardent
# chacun une clé unique.
warehouse_translator = DagsterDbtTranslator(
    settings=DagsterDbtTranslatorSettings(enable_duplicate_source_asset_keys=True)
)


@dbt_assets(
    manifest=warehouse_project.manifest_path,
    project=warehouse_project,
    dagster_dbt_translator=warehouse_translator,
)
def warehouse_models(
    context: AssetExecutionContext, dbt: DbtCliResource, data_directory: DataDirectory
) -> Iterator:
    """Les modèles de l'entrepôt, construits et testés par `dbt build`.

    `build` enchaîne, dans l'ordre du graphe, modèles et tests : un test qui échoue arrête
    les modèles qui en dépendent, et des faits faux ne sont jamais construits. Chaque test
    est rapporté à Dagster comme un asset check de son modèle.
    """
    # dbt lit le dossier de données dans PQCOBS_DATA_DIR (profiles.yml, sources) : on lui
    # passe celui de la ressource, pour que pipeline et entrepôt lisent et écrivent au même
    # endroit (un dossier temporaire dans les tests). `dagster-dbt` transmet son propre
    # environnement au processus dbt, qui est lancé dès l'appel de `cli`.
    # `--vars` : la taille de population du pipeline, que l'entrepôt vérifie dump par dump.
    variables = json.dumps({"population_size": POPULATION_SIZE})
    with _environment(PQCOBS_DATA_DIR=str(data_directory.root)):
        invocation = dbt.cli(["build", "--vars", variables], context=context)
    # `stream` relaie les événements de dbt (modèle construit, test réussi…) au fil de l'eau.
    yield from invocation.stream()


# --- Tableau de bord --------------------------------------------------------------------------


# `deps` déclare les assets dont celui-ci dépend sans recevoir leur valeur : les modèles dbt
# sont des tables de la base, que l'export relit lui-même. Ce sont les tables que lisent les
# requêtes de dashboard_queries/ : en aval de leurs tests dbt, l'export n'a jamais lieu sur
# un entrepôt invalide.
@asset(
    deps=[
        AssetKey("fct_crate_status"),  # status_counts, algorithm_counts
        AssetKey("crate_statuses"),  # status_counts
        AssetKey("fct_population"),  # algorithm_counts
        AssetKey("fct_detections"),  # algorithm_counts
        AssetKey("dim_algorithm"),  # algorithm_counts
    ]
)
def dashboard_data(
    data_directory: DataDirectory, dashboard_directory: DashboardDirectory
) -> MaterializeResult:
    """Les données du tableau de bord public : un JSON par requête versionnée, et les
    mesures du corpus. À relire puis commiter (`dashboard/public/data/`).
    """
    written = export(data_directory.root / "warehouse.duckdb", dashboard_directory.root)
    return MaterializeResult(
        metadata={
            "files": MetadataValue.md("\n".join(f"- {path.name}" for path in written)),
            "folder": str(dashboard_directory.root),
        }
    )


# --- Automatisation --------------------------------------------------------------------------
# Un *job* est un ensemble d'assets à produire ensemble ; un *sensor* est une fonction que le
# démon de `dagster dev` appelle à intervalle régulier et qui décide, d'après l'état du monde,
# quelles exécutions demander. Pas de *schedule* (lancement à heure fixe) : rien ne tourne quand
# `dagster dev` est arrêté, et les trois sensors rattrapent le retard dès qu'il redémarre.

# Le dump et la population, recalculés ensemble, et l'export de la base de connaissances
# (quelques Ko, réécrit à l'identique tant que le détecteur ne change pas).
refresh_population_job = define_asset_job(
    "refresh_population", selection=[crates_io_dump, population, knowledge_base]
)

# Le scan d'une partition (une exécution par crate, comme depuis l'interface). Le job hérite
# du partitionnement de l'asset `crate_scan`.
crate_scan_job = define_asset_job("crate_scan_job", selection=[crate_scan])

# L'export de la base de connaissances seul, sans dump : pour un nouveau détecteur, dont les
# scans commencent sans attendre le prochain rafraîchissement.
knowledge_job = define_asset_job("export_knowledge_base", selection=[knowledge_base])

# L'entrepôt, reconstruit en entier depuis les fichiers (modèles et tests dbt), puis l'export
# du tableau de bord, qui n'a lieu que si les tests de ses tables passent.
warehouse_job = define_asset_job("build_warehouse", selection=[warehouse_models, dashboard_data])

# Étiquette posée sur chaque scan demandé par le sensor : l'empreinte du détecteur. Elle permet
# de retrouver ce qui a déjà été demandé pour ce détecteur.
DETECTOR_TAG = "pqcobs/detector"

_FINISHED = {DagsterRunStatus.SUCCESS, DagsterRunStatus.FAILURE, DagsterRunStatus.CANCELED}
_UNFINISHED = [status for status in DagsterRunStatus if status not in _FINISHED]

# Étiquette où Dagster range la `run_key` d'une exécution demandée par un sensor.
RUN_KEY_TAG = "dagster/run_key"


def _today() -> date:
    """La date du jour, isolée ici pour que les tests la choisissent."""
    return date.today()


def _in_flight(instance: DagsterInstance, job_name: str, asset: AssetKey) -> bool:
    """Une exécution en attente ou en cours produit `asset` : par le job `job_name`, ou en le
    matérialisant dans l'interface (Dagster nomme alors le job `__ASSET_JOB` et note les assets
    choisis)."""
    return any(
        run.job_name == job_name or asset in (run.asset_selection or ())
        for run in instance.get_runs(RunsFilter(statuses=_UNFINISHED))
    )


def _already_requested(instance: DagsterInstance, job_name: str, run_key: str) -> bool:
    """Un sensor a déjà demandé cette exécution, quel que soit son sort."""
    filters = RunsFilter(job_name=job_name, tags={RUN_KEY_TAG: run_key})
    return bool(instance.get_runs(filters, limit=1))


def _last_build_start(instance: DagsterInstance) -> float | None:
    """Le début de la dernière construction réussie de l'entrepôt, lancée ou non à la main."""
    records = instance.get_run_records(
        RunsFilter(job_name=warehouse_job.name, statuses=[DagsterRunStatus.SUCCESS]), limit=1
    )
    return records[0].start_time if records else None


# Toutes les 10 minutes : l'âge du dump se compte en jours. Le premier passage a lieu dès le
# lancement de `dagster dev`.
@sensor(
    job=refresh_population_job,
    minimum_interval_seconds=600,
    default_status=DefaultSensorStatus.RUNNING,
)
def refresh_sensor(
    context: SensorEvaluationContext, data_directory: DataDirectory
) -> SensorResult | SkipReason:
    """Rafraîchit la population quand le dernier dump a une semaine.

    Un sensor plutôt qu'un schedule : à heure fixe, il faudrait que `dagster dev` tourne à
    cette heure-là. La décision est dans `automation.refresh_skip_reason`.
    """
    today = _today()
    run_key = f"refresh/{today}"  # une demande par jour au plus
    reason = refresh_skip_reason(
        latest_dump_date(data_directory.root / "populations"),
        today=today,
        in_flight=_in_flight(context.instance, refresh_population_job.name, population.key),
        attempted=_already_requested(context.instance, refresh_population_job.name, run_key),
    )
    if reason:
        return SkipReason(reason)
    return SensorResult(run_requests=[RunRequest(run_key=run_key)])


# `jobs`, au pluriel : ce sensor peut demander deux jobs, et chaque demande nomme le sien.
@sensor(
    jobs=[crate_scan_job, knowledge_job],
    minimum_interval_seconds=60,
    default_status=DefaultSensorStatus.RUNNING,
)
def scan_sensor(
    context: SensorEvaluationContext, data_directory: DataDirectory
) -> SensorResult | SkipReason:
    """Lance le scan des crates du dernier dump qui n'en ont pas avec le détecteur courant.

    C'est l'incrémental en marche : après chaque rafraîchissement, les nouvelles
    versions ; après une modification du détecteur, toute la population. La décision et ses
    garde-fous sont dans `automation.plan_scans`.

    Un nouveau détecteur a aussi besoin de son catalogue d'algorithmes, sans lequel
    l'entrepôt refuse ses scans : s'il manque, son export est demandé avant eux.
    """
    root = data_directory.root
    releases = latest_population(root / "populations")
    pending = [partition_key(r) for r in pending_releases(releases, root / "scans", DETECTOR)]
    # Les exécutions déjà demandées pour ce détecteur, de la plus récente à la plus ancienne.
    runs = context.instance.get_runs(
        RunsFilter(job_name=crate_scan_job.name, tags={DETECTOR_TAG: DETECTOR})
    )
    waiting = set(pending)
    plan = plan_scans(
        pending,
        requested={run.tags["dagster/partition"] for run in runs},
        in_flight=sum(run.status not in _FINISHED for run in runs),
        # Un échec ne compte plus si la partition a fini par être scannée (relancée à la main
        # depuis l'interface, par exemple) : c'est ainsi que le disjoncteur se réarme.
        recent_outcomes=[
            run.status == DagsterRunStatus.SUCCESS or run.tags["dagster/partition"] not in waiting
            for run in runs
            if run.status in _FINISHED
        ],
    )
    # `run_key` : Dagster ne lance jamais deux fois une demande de même clé.
    requests = [
        RunRequest(
            run_key=f"{DETECTOR}/{key}",
            job_name=crate_scan_job.name,
            partition_key=key,
            tags={DETECTOR_TAG: DETECTOR},
        )
        for key in plan.keys
    ]
    # Sans population (dépôt fraîchement cloné), pas d'export : un catalogue seul ferait
    # construire un entrepôt sans données.
    exported = (root / "knowledge" / DETECTOR / "algorithms.jsonl").is_file()
    run_key = f"knowledge/{DETECTOR}"
    if (
        releases
        and not exported
        and not _already_requested(context.instance, knowledge_job.name, run_key)
    ):
        requests.insert(0, RunRequest(run_key=run_key, job_name=knowledge_job.name))
    if not requests:
        return SkipReason(plan.skip_reason)
    return SensorResult(run_requests=requests)


@sensor(
    job=warehouse_job,
    minimum_interval_seconds=120,
    default_status=DefaultSensorStatus.RUNNING,
)
def warehouse_sensor(
    context: SensorEvaluationContext, data_directory: DataDirectory
) -> SensorResult | SkipReason:
    """Reconstruit l'entrepôt une fois les scans finis, si ses données ont changé.

    Une construction lancée à la main compte aussi. La décision est dans
    `automation.warehouse_skip_reason`.
    """
    instance, root = context.instance, data_directory.root
    pending = pending_releases(latest_population(root / "populations"), root / "scans", DETECTOR)
    scans = instance.get_runs(
        RunsFilter(job_name=crate_scan_job.name, tags={DETECTOR_TAG: DETECTOR})
    )
    requested = {run.tags["dagster/partition"] for run in scans}
    inputs_at = latest_input_time(root)
    run_key = f"warehouse/{inputs_at}"  # une demande au plus par état des données
    reason = warehouse_skip_reason(
        inputs_at=inputs_at,
        built_at=_last_build_start(instance),
        building=_in_flight(instance, warehouse_job.name, dashboard_data.key),
        producing=_in_flight(instance, refresh_population_job.name, population.key)
        or _in_flight(instance, crate_scan_job.name, crate_scan.key)
        or _in_flight(instance, knowledge_job.name, knowledge_base.key),
        to_request=sum(partition_key(release) not in requested for release in pending),
        attempted=_already_requested(instance, warehouse_job.name, run_key),
    )
    if reason:
        return SkipReason(reason)
    return SensorResult(run_requests=[RunRequest(run_key=run_key)])


defs = Definitions(
    assets=[
        crates_io_dump,
        population,
        crate_scan,
        knowledge_base,
        warehouse_models,
        dashboard_data,
    ],
    jobs=[refresh_population_job, crate_scan_job, knowledge_job, warehouse_job],
    sensors=[refresh_sensor, scan_sensor, warehouse_sensor],
    resources={
        "crates_io": CratesIo(),
        "data_directory": DataDirectory(path=str(DEFAULT_DATA_DIR)),
        "dbt": warehouse_resource,
        "dashboard_directory": DashboardDirectory(path=str(DEFAULT_OUT_DIR)),
    },
)
