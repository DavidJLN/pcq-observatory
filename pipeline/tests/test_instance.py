"""La configuration de l'instance Dagster, versionnée dans `pipeline/dagster.yaml`.

L'*instance* Dagster, c'est l'état local de l'orchestrateur : l'historique des exécutions, la
file d'attente, les démons. Elle vit dans `DAGSTER_HOME` (`data/dagster/`, ignoré par git),
et lit sa configuration dans `DAGSTER_HOME/dagster.yaml`. Ce fichier est versionné ici, puis
copié dans `DAGSTER_HOME` : sans lui, un clone du dépôt lancerait 10 exécutions en parallèle
et ne nettoierait pas les exécutions dont le processus a disparu.
"""

import shutil
from pathlib import Path

from dagster import DagsterInstance

CONFIG = Path(__file__).resolve().parents[1] / "dagster.yaml"


def load_instance(home: Path) -> DagsterInstance:
    shutil.copy(CONFIG, home / "dagster.yaml")
    # Lève une erreur si Dagster refuse la configuration (clé inconnue, type faux).
    return DagsterInstance.from_config(str(home))


def test_runs_are_limited_to_four_at_a_time(tmp_path: Path) -> None:
    # Chaque exécution est un processus Python à part : 4 suffisent, et restent courtois
    # avec crates.io.
    instance = load_instance(tmp_path)

    assert instance.get_concurrency_config().run_queue_config.max_concurrent_runs == 4


def test_runs_whose_process_disappeared_are_cleaned_up(tmp_path: Path) -> None:
    # Le cas du premier passage : la machine a redémarré, les processus des exécutions en
    # cours ont disparu, mais Dagster les croyait toujours en cours (« STARTED », puis
    # « CANCELING ») : elles occupaient les 4 places et la file ne bougeait plus. La
    # surveillance des exécutions les fait échouer passé un délai.
    instance = load_instance(tmp_path)

    assert instance.run_monitoring_enabled
    assert instance.run_monitoring_max_runtime_seconds == 600
    assert instance.run_monitoring_cancel_timeout_seconds == 180
    assert instance.run_monitoring_start_timeout_seconds == 180
