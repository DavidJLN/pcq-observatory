"""Sortie CBOM : les détections d'une crate, au format CycloneDX 1.7.

Un CBOM (Cryptographic Bill of Materials) est un inventaire de la cryptographie d'un logiciel.
CycloneDX, standard de l'OWASP pour les inventaires logiciels (SBOM), l'intègre depuis sa
version 1.6 : un algorithme y est un composant de type `cryptographic-asset`. Produire un
format standard plutôt qu'un JSON maison permet aux outils existants (Dependency-Track,
validateurs…) de lire nos résultats, et à nos résultats d'être comparés aux leurs.

Le document est un simple dictionnaire Python, prêt pour `json.dumps`. Le schéma visé est
fixé par le CBOM cible écrit à la main : `tests/fixtures/demo-signer/expected.cbom.json`.

Choix de conception :
- **Reproductible** : ni horodatage ni numéro de série aléatoire (`serialNumber`), et tout est
  trié. Deux analyses du même code donnent le même texte, comparable par un simple diff.
- **Une méthode par niveau** : pour chaque algorithme, `evidence.identity.methods` garde la
  meilleure détection N1 (`manifest-analysis`) et la meilleure N2 (`source-code-analysis`).
  Le détail n'est pas perdu : `dependencies.provides` dit quelles bibliothèques fournissent
  l'algorithme, `evidence.occurrences` liste chaque symbole du code avec fichier et ligne.
- **Seules les dépendances connues de la base** sont des composants : c'est un inventaire de
  la cryptographie, pas de toutes les dépendances (ce serait un SBOM).
"""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pqcobs import __version__
from pqcobs.detection import Detection, Level
from pqcobs.knowledge import Algorithm, KnowledgeBase
from pqcobs.manifest import (
    Package,
    detect_from_manifest,
    read_dependencies,
    read_locked_versions,
    read_package,
)
from pqcobs.source import detect_from_source

# Familles de la base de connaissances absentes du registre `algorithmFamily` de CycloneDX 1.7.
# Le schéma n'accepte dans ce champ que les valeurs du registre : pour ces familles, on ne
# l'émet pas (l'identifiant et le nom de l'algorithme restent dans le CBOM).
# `tests/test_knowledge_base.py` vérifie que cette liste est exacte, dans les deux sens.
FAMILIES_OUTSIDE_REGISTRY = frozenset(
    {
        "RSA",  # le registre découpe par schéma (RSASSA-PSS, RSAES-OAEP…) : ça relève de N2
        "Schnorr",
        "NTRU Prime",
        "CROSS",
        "MAYO",
        "UOV",
        "Hybrid ML-KEM",
        # Absentes de la 1.7 publiée, mais déjà présentes sur la branche `master` de la
        # spécification (décembre 2026) : on reprend leur orthographe pour les adopter telles
        # quelles à la prochaine version.
        "Argon2",
        "BIKE",
        "Classic-McEliece",
        "Falcon",
        "FrodoKEM",
        "HQC",
        "scrypt",
    }
)

# Préfixe de nos propriétés : CycloneDX recommande un espace de noms par outil, pour éviter les
# collisions quand plusieurs outils enrichissent le même document.
PROPERTY_PREFIX = "pqcobs:"

# Vocabulaire CycloneDX des techniques de détection, une par niveau.
_TECHNIQUES = {
    Level.N1: "manifest-analysis",
    Level.N2: "source-code-analysis",
}


@dataclass(frozen=True)
class Analysis:
    """Ce que l'analyse d'une crate a lu et trouvé : de quoi assembler son CBOM."""

    package: Package
    # Les dépendances connues de la base, avec leur version verrouillée (ou `None`).
    libraries: dict[str, str | None]
    detections: list[Detection]  # N1 puis N2


def analyze(root: Path, kb: KnowledgeBase) -> Analysis:
    """Analyse la crate du dossier `root` : N1 (manifeste) puis N2 (code source)."""
    package = read_package(root / "Cargo.toml")
    versions = read_locked_versions(root / "Cargo.lock", package.name)
    libraries = {
        name: versions.get(name)
        for name in read_dependencies(root / "Cargo.toml")
        if name in kb.crates
    }
    detections = detect_from_manifest(root / "Cargo.toml", kb) + detect_from_source(root, kb)
    return Analysis(package, libraries, detections)


def build_cbom(root: Path, kb: KnowledgeBase) -> dict[str, Any]:
    """Analyse la crate du dossier `root` (N1 puis N2) et renvoie son CBOM."""
    analysis = analyze(root, kb)
    return render_cbom(analysis.package, analysis.libraries, analysis.detections, kb)


def render_cbom(
    package: Package,
    libraries: dict[str, str | None],
    detections: list[Detection],
    kb: KnowledgeBase,
) -> dict[str, Any]:
    """Assemble le CBOM à partir de résultats déjà calculés (sans lire de fichier).

    `libraries` : les dépendances connues de la base, avec leur version verrouillée (ou `None`).
    """
    by_algorithm: dict[str, list[Detection]] = defaultdict(list)
    for detection in detections:
        by_algorithm[detection.algorithm].append(detection)

    root_ref = _purl(package.name, package.version)
    library_names = sorted(libraries)

    components = [_library(name, libraries[name]) for name in library_names]
    components += [
        _crypto_asset(kb.algorithms[algorithm_id], by_algorithm[algorithm_id], libraries, package)
        for algorithm_id in sorted(by_algorithm)
    ]

    root_dependency: dict[str, Any] = {"ref": root_ref}
    if library_names:
        root_dependency["dependsOn"] = [_purl(name, libraries[name]) for name in library_names]
    # Algorithmes que la crate analysée implémente elle-même (voir `detect_from_manifest`).
    implemented = sorted(
        {
            _asset_ref(d.algorithm)
            for d in detections
            if d.level is Level.N1 and d.source == package.name
        }
    )
    if implemented:
        root_dependency["provides"] = implemented
    dependencies = [root_dependency] + [
        {
            "ref": _purl(name, libraries[name]),
            "provides": sorted(_asset_ref(a) for a in kb.crates[name].algorithms),
        }
        for name in library_names
    ]

    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.7",
        # Version *de ce document* : elle s'incrémente quand on modifie un BOM déjà publié.
        # Chaque analyse produit un document neuf, donc toujours 1.
        "version": 1,
        "metadata": {
            # La version de l'outil dit quel détecteur (et quelle base) a produit le CBOM :
            # indispensable pour comparer deux analyses dans le temps.
            "tools": {
                "components": [{"type": "application", "name": "pqcobs", "version": __version__}]
            },
            "component": _library(package.name, package.version),
        },
        "components": components,
        "dependencies": dependencies,
    }


def _purl(name: str, version: str | None) -> str:
    """Package URL : identifiant standard d'un paquet, indépendant de l'outil qui le cite.

    `pkg:cargo/rsa@0.10.0`. Sans version connue, `pkg:cargo/rsa` reste un purl valide. Le
    purl sert aussi de `bom-ref`, la clé qui relie les composants entre eux dans le document.
    """
    return f"pkg:cargo/{name}@{version}" if version else f"pkg:cargo/{name}"


def _asset_ref(algorithm_id: str) -> str:
    return f"crypto/algorithm/{algorithm_id}"


def _library(name: str, version: str | None) -> dict[str, Any]:
    purl = _purl(name, version)
    component: dict[str, Any] = {"type": "library", "bom-ref": purl, "name": name}
    if version:
        component["version"] = version
    component["purl"] = purl
    return component


def _crypto_asset(
    algorithm: Algorithm,
    detections: list[Detection],
    libraries: dict[str, str | None],
    package: Package,
) -> dict[str, Any]:
    algorithm_properties: dict[str, Any] = {"primitive": str(algorithm.primitive)}
    if algorithm.family not in FAMILIES_OUTSIDE_REGISTRY:
        algorithm_properties["algorithmFamily"] = algorithm.family

    methods = [
        _method(level, [d for d in detections if d.level is level], libraries, package)
        for level in _TECHNIQUES
        if any(d.level is level for d in detections)
    ]
    evidence: dict[str, Any] = {
        "identity": [
            {
                "field": "name",
                # La confiance globale est celle de la meilleure méthode : une preuve forte
                # dans le code suffit, même si la dépendance seule était peu concluante.
                "confidence": max(method["confidence"] for method in methods),
                "methods": methods,
            }
        ]
    }

    occurrences = sorted(
        {(d.location, d.line, d.source) for d in detections if d.location is not None},
        key=lambda o: (o[0], o[1] or 0, o[2]),
    )
    if occurrences:
        evidence["occurrences"] = [
            {"location": location, "line": line, "symbol": symbol}
            for location, line, symbol in occurrences
        ]

    return {
        "type": "cryptographic-asset",
        "bom-ref": _asset_ref(algorithm.id),
        "name": algorithm.name,
        "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": algorithm_properties},
        "evidence": evidence,
        "properties": [
            {"name": f"{PROPERTY_PREFIX}knowledge-id", "value": algorithm.id},
            {"name": f"{PROPERTY_PREFIX}classification", "value": str(algorithm.classification)},
        ],
    }


def _method(
    level: Level, detections: list[Detection], libraries: dict[str, str | None], package: Package
) -> dict[str, Any]:
    """La méthode d'un niveau : sa meilleure détection (à égalité, la première par source)."""
    best = min(detections, key=lambda d: (-d.confidence, d.source))
    if level is Level.N1 and best.source == package.name:
        # La crate analysée implémente l'algorithme (elle figure dans la base).
        value = " ".join(filter(None, ["implémenté par la crate", package.name, package.version]))
    elif level is Level.N1:
        version = libraries.get(best.source)
        value = f"dépendance {best.source} {version}" if version else f"dépendance {best.source}"
    else:
        value = best.source
    return {"technique": _TECHNIQUES[level], "confidence": best.confidence, "value": value}
