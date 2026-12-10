"""Lecture d'un manifeste Cargo (`Cargo.toml`) : quelles crates sont réellement compilées.

C'est la première brique du niveau N1. Lire la liste brute des dépendances ne suffit pas : le
corpus montre que c'est la première source de faux positifs.
- `jsonwebtoken` déclare `rsa`, `p256`, `aws-lc-rs`… mais toutes sont optionnelles, et aucune
  feature par défaut ne les active ;
- `ed25519-dalek` liste `blake2` et `sha3`, mais seulement en dev-dependencies (pour ses tests).

On applique donc les règles d'étiquetage du corpus (voir `tests/corpus/README.md`) :
features par défaut seulement, code livré seulement.

Limite assumée : on ne lit que le manifeste de la crate. Les features qu'elle active chez ses
dépendances (`sha2/asm`) et ce que ses dépendances utilisent elles-mêmes relèvent du niveau N3.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pqcobs.detection import Detection, Level
from pqcobs.knowledge import KnowledgeBase


class ManifestError(ValueError):
    """Le manifeste est absent ou illisible. Le message nomme le fichier."""


@dataclass(frozen=True)
class Package:
    """Identité d'une crate : de quoi écrire son purl (`pkg:cargo/<name>@<version>`)."""

    name: str
    version: str | None  # inconnue si héritée du workspace (`version.workspace = true`)


def read_package(manifest: Path) -> Package:
    """Nom et version de la crate décrite par `manifest` (section `[package]`)."""
    package = _read_toml(manifest).get("package")
    if not isinstance(package, dict) or not isinstance(package.get("name"), str):
        raise ManifestError(f"{manifest} : pas de section [package] avec un nom")
    version = package.get("version")
    # Une version héritée s'écrit comme une table (`version.workspace = true`), pas une chaîne.
    return Package(package["name"], version if isinstance(version, str) else None)


def read_locked_versions(lockfile: Path, package: str) -> dict[str, str]:
    """Versions exactes des dépendances directes de `package`, d'après `Cargo.lock`.

    `Cargo.lock` liste à plat tout le graphe compilé : une entrée `[[package]]` par crate et
    par version. L'entrée de notre crate cite ses dépendances directes, par leur nom seul quand
    il n'y a qu'une version de la crate dans le graphe, sinon par « nom version ».

    Sans `Cargo.lock`, renvoie un dictionnaire vide : les versions sont inconnues.
    """
    if not lockfile.is_file():
        return {}
    entries = _read_toml(lockfile).get("package", [])

    # nom → versions présentes dans le graphe : pour résoudre une référence par le nom seul.
    versions_by_name: dict[str, list[str]] = {}
    for entry in entries:
        versions_by_name.setdefault(entry["name"], []).append(entry["version"])

    root = next((entry for entry in entries if entry["name"] == package), None)
    if root is None:
        return {}

    locked = {}
    for reference in root.get("dependencies", []):
        # Formes possibles : "rsa", "rsa 0.10.0", "rsa 0.10.0 (registry+https://…)".
        name, *rest = reference.split()
        locked[name] = rest[0] if rest else versions_by_name[name][0]
    return locked


def detect_from_manifest(manifest: Path, kb: KnowledgeBase) -> list[Detection]:
    """Détection N1 : les algorithmes des dépendances connues de la base de connaissances.

    Une détection par couple (algorithme, dépendance), triées par algorithme puis dépendance.

    Confiance = 1 / nombre d'algorithmes que fournit la crate. C'est la probabilité qu'un de
    ses algorithmes, pris au hasard, soit celui utilisé. Le corpus (phase 1) montre que c'est le
    nombre d'algorithmes fournis, plus que la nature `dedicated` / `toolkit` de la crate, qui
    prédit si un algorithme déduit d'une dépendance sert vraiment. Hypothèse à recalibrer quand
    la mesure sur le corpus sera automatisée.
    """
    detections = []
    for dependency in read_dependencies(manifest):
        crate = kb.crates.get(dependency)
        if crate is None:  # crate inconnue de la base : sans crypto connue, rien à dire
            continue
        confidence = round(1 / len(crate.algorithms), 2)
        for algorithm in crate.algorithms:
            detections.append(Detection(algorithm, Level.N1, confidence, dependency))

    return sorted(detections, key=lambda d: (d.algorithm, d.source))


def read_dependencies(manifest: Path) -> list[str]:
    """Noms des crates compilées avec la crate de `manifest` (features par défaut), triés.

    Ce sont des noms de paquets crates.io : un alias (`sha = { package = "sha2" }`) est résolu.
    """
    data = _read_toml(manifest)

    # alias → (nom du paquet, optionnelle ?). L'alias est le nom de la clé dans le manifeste :
    # c'est par lui que le code (`use sha::…`) et les features (`dep:sha`) désignent la crate.
    dependencies: dict[str, tuple[str, bool]] = {}
    for table in _dependency_tables(data):
        for alias, spec in table.items():
            package, optional = _parse_spec(alias, spec)
            if alias in dependencies:
                # Listée deux fois (par ex. générale et propre à une plateforme) : elle est
                # optionnelle seulement si elle l'est partout.
                optional = optional and dependencies[alias][1]
            dependencies[alias] = (package, optional)

    optional_aliases = {alias for alias, (_, optional) in dependencies.items() if optional}
    activated = _activated_optional_dependencies(data.get("features", {}), optional_aliases)

    return sorted(
        {
            package
            for alias, (package, optional) in dependencies.items()
            if not optional or alias in activated
        }
    )


def _read_toml(manifest: Path) -> dict[str, Any]:
    try:
        # tomllib exige un fichier ouvert en binaire : TOML impose l'UTF-8, c'est lui qui décode.
        with manifest.open("rb") as file:
            return tomllib.load(file)
    except FileNotFoundError:
        raise ManifestError(f"{manifest} : fichier introuvable") from None
    except tomllib.TOMLDecodeError as error:
        raise ManifestError(f"{manifest} : TOML invalide ({error})") from None


def _dependency_tables(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Les tables de dépendances livrées : générale et propres à une plateforme.

    Les sections `[target.'cfg(unix)'.dependencies]` sont gardées : la dépendance est compilée
    sur au moins une plateforme. `dev-dependencies` et `build-dependencies` sont ignorées.
    """
    tables = [data.get("dependencies", {})]
    for target in data.get("target", {}).values():
        tables.append(target.get("dependencies", {}))
    return tables


def _parse_spec(alias: str, spec: Any) -> tuple[str, bool]:
    """(nom du paquet, optionnelle ?) d'une entrée de dépendance.

    Une entrée est soit une chaîne de version (`rsa = "0.10"`), soit une table
    (`rsa = { version = "0.10", optional = true, package = "…" }`).
    """
    if isinstance(spec, dict):
        return spec.get("package", alias), bool(spec.get("optional", False))
    return alias, False


def _activated_optional_dependencies(
    features: dict[str, list[str]], optional_aliases: set[str]
) -> set[str]:
    """Alias des dépendances optionnelles activées, en partant de la feature `default`.

    Parcours de graphe : chaque feature active d'autres features ou des dépendances. Une pile
    (les features à visiter) et un ensemble (celles déjà vues, pour ne pas boucler sur un cycle).
    """
    # Feature implicite : une dépendance optionnelle jamais citée sous la forme `dep:x` crée
    # automatiquement une feature `x` qui l'active (comportement de Cargo, pour la compatibilité
    # avec les manifestes écrits avant Rust 1.60 et la syntaxe `dep:`).
    explicit = {
        item.removeprefix("dep:")
        for items in features.values()
        for item in items
        if item.startswith("dep:")
    }
    implicit_features = optional_aliases - explicit

    activated: set[str] = set()
    to_visit = ["default"] if "default" in features else []
    visited: set[str] = set()
    while to_visit:
        feature = to_visit.pop()
        if feature in visited:
            continue
        visited.add(feature)

        if feature in implicit_features:
            activated.add(feature)

        for item in features.get(feature, []):
            if item.startswith("dep:"):  # "dep:x" : active x
                activated.add(item.removeprefix("dep:"))
            elif "/" in item:  # "x/feat" active x ; "x?/feat" (dépendance faible) non
                dependency = item.split("/", 1)[0]
                if not dependency.endswith("?"):
                    activated.add(dependency)
            else:  # une autre feature de la crate
                to_visit.append(item)

    return activated & optional_aliases
