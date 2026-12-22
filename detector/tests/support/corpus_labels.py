"""Chargeur des étiquettes du corpus : la vérité terrain qui sert à mesurer le détecteur.

Format et règles d'étiquetage : voir `corpus/README.md`.

Ce module vit dans `tests/support/` et non dans le paquet `pqcobs` : il sert à mesurer le
détecteur, pas à l'utiliser, et les étiquettes qu'il lit ne sont pas livrées sur PyPI.
`tests/support/` regroupe cet outillage de mesure, à part des fichiers de tests. Il est déclaré
dans `pyproject.toml` (`pythonpath` de pytest), d'où le simple `from corpus_labels import …`.

Comme pour la base de connaissances, tout est validé dès la lecture : une étiquette fausse
fausserait la précision publiée, sans que personne ne s'en aperçoive.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from pqcobs.knowledge import KnowledgeBase

CORPUS_DIR = Path(__file__).parent.parent / "corpus"  # tests/corpus/

# Version exacte au sens de SemVer (https://semver.org) : MAJEUR.MINEUR.CORRECTIF, suivi
# éventuellement d'une pré-version (`-rc.1`) et de métadonnées de construction (`+build`).
# Les exigences de version Cargo (`^1.2`, `1.2.*`, `1.2`) sont refusées : elles désignent
# plusieurs versions.
_VERSION = re.compile(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?")
# SHA-256 de l'archive `.crate`, tel que l'index crates.io le publie (champ `cksum`).
_CHECKSUM = re.compile(r"[0-9a-f]{64}")
# Une preuve commence par `chemin:ligne` (règle 6), par exemple `src/lib.rs:12 — …`.
_EVIDENCE = re.compile(r"\S+:\d+\b.*")

_REQUIRED_FIELDS = {"crate", "version", "checksum", "category", "labeled_on", "used"}
_OPTIONAL_FIELDS = {"uncertain", "notes", "batch", "census", "missed"}
# Nom d'un lot : minuscules, chiffres et tirets (`random-2026-12-10`).
_BATCH = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class Category(StrEnum):
    """Rôle d'une crate dans le corpus, pour le garder équilibré (voir `corpus/README.md`)."""

    CRYPTO_LIBRARY = "crypto-library"  # implémente de la cryptographie
    CRYPTO_USER = "crypto-user"  # utilise la cryptographie d'autres crates
    FALSE_POSITIVE_TRAP = "false-positive-trap"  # dépend de crypto qu'elle n'utilise pas (toute)
    NO_CRYPTO = "no-crypto"  # aucune cryptographie


class Group(StrEnum):
    """Ensemble auquel appartient une étiquette. Les groupes sont mesurés séparément."""

    CORPUS = "corpus"  # choisie à la main ou tirée au hasard
    CENSUS = "census"  # choisie parce que le détecteur y a vu de la crypto
    MISSED = "missed"  # choisie parce que le détecteur n'y a rien vu, à tort


@dataclass(frozen=True)
class Usage:
    """Un algorithme réellement utilisé, avec l'emplacement qui le prouve."""

    algorithm: str  # identifiant de algorithms.yaml
    evidence: str  # `chemin:ligne — ce qu'on y voit`


@dataclass(frozen=True)
class Uncertain:
    """Un algorithme indécidable, exclu du calcul de précision et de rappel."""

    algorithm: str
    reason: str


@dataclass(frozen=True)
class Label:
    """L'étiquette d'une crate : ce qu'un humain a constaté en lisant son code."""

    crate: str
    version: str
    checksum: str
    category: Category
    labeled_on: date
    used: tuple[Usage, ...]
    uncertain: tuple[Uncertain, ...] = ()
    notes: str | None = None
    # Lot de première rencontre (voir `corpus/README.md`) ; `None` pour une crate choisie à la
    # main, sur laquelle le détecteur a pu être réglé.
    batch: str | None = None
    # Date du recensement dont la crate fait partie : elle a été choisie parce que le détecteur
    # y a vu de la crypto. Mesurée à part du corpus. `None` pour une crate du corpus.
    census: date | None = None
    # Date du dump où le détecteur n'a rien vu dans cette crate, alors qu'une recherche ciblée
    # y a trouvé de la crypto. Mesurée à part elle aussi.
    missed: date | None = None

    @property
    def group(self) -> Group:
        """Le groupe de mesure, déduit de `census` et `missed` (qui s'excluent)."""
        if self.census is not None:
            return Group.CENSUS
        return Group.CORPUS if self.missed is None else Group.MISSED

    @property
    def used_ids(self) -> frozenset[str]:
        """Les algorithmes vrais, sous la forme qu'attend le calcul de précision."""
        return frozenset(usage.algorithm for usage in self.used)


class CorpusError(ValueError):
    """Une étiquette est invalide. Le message commence par le nom du fichier fautif."""


def load_corpus(directory: Path, kb: KnowledgeBase) -> list[Label]:
    """Charge et valide toutes les étiquettes `*.yaml` de `directory`, triées par crate.

    Tous les groupes sont compris (corpus, recensement, crates ratées). Mesurés séparément,
    ils admettent chacun une version par crate ; une crate présente dans plusieurs groupes
    sort d'abord pour le corpus.
    """
    labels: dict[tuple[str, int], Label] = {}
    order = list(Group)
    for path in sorted(directory.glob("*.yaml")):
        label = _load_label(path, kb)
        key = (label.crate, order.index(label.group))
        if key in labels:
            raise CorpusError(
                f"{path.name} : la crate {label.crate!r} est déjà étiquetée "
                f"(version {labels[key].version}) ; une seule version par crate"
            )
        labels[key] = label

    return [labels[key] for key in sorted(labels)]


def _load_label(path: Path, kb: KnowledgeBase) -> Label:
    # Toutes les erreurs de validation sont préfixées par le nom du fichier, ici, à un seul
    # endroit : les fonctions de lecture n'ont pas à le connaître.
    try:
        return _parse_label(path, kb)
    except CorpusError as error:
        raise CorpusError(f"{path.name} : {error}") from None


def _parse_label(path: Path, kb: KnowledgeBase) -> Label:
    try:
        with path.open(encoding="utf-8") as file:
            entry = yaml.safe_load(file)  # `safe_load` : voir pqcobs.knowledge
    except yaml.YAMLError as error:
        # L'erreur de PyYAML indique la ligne fautive ; on la garde dans le message.
        raise CorpusError(f"YAML invalide : {error}") from None
    if not isinstance(entry, dict):
        raise CorpusError("le fichier doit décrire une seule étiquette (un dictionnaire)")

    unknown = sorted(set(entry) - _REQUIRED_FIELDS - _OPTIONAL_FIELDS)
    if unknown:
        raise CorpusError(f"champs inconnus : {', '.join(unknown)}")
    missing = sorted(_REQUIRED_FIELDS - set(entry))
    if missing:
        raise CorpusError(f"champs manquants : {', '.join(missing)}")

    crate = _require_str(entry, "crate")
    version = _require_str(entry, "version")
    if not _VERSION.fullmatch(version):
        raise CorpusError(f"`version` {version!r} n'est pas une version exacte (ex. 1.2.3)")
    # Vérifié après la version, pour que l'erreur désigne la vraie cause.
    expected_name = f"{crate}-{version}.yaml"
    if path.name != expected_name:
        raise CorpusError(f"le fichier devrait s'appeler {expected_name}")

    checksum = _require_str(entry, "checksum")
    if not _CHECKSUM.fullmatch(checksum):
        raise CorpusError("`checksum` doit être un SHA-256 (64 caractères hexadécimaux minuscules)")

    # YAML convertit lui-même `2026-12-09` en `datetime.date` ; toute autre écriture reste une
    # chaîne, qu'on refuse. (`datetime` hérite de `date`, mais une heure n'a pas de sens ici.)
    labeled_on = entry["labeled_on"]
    if not isinstance(labeled_on, date):
        raise CorpusError("`labeled_on` doit être une date AAAA-MM-JJ")

    try:
        category = Category(_require_str(entry, "category"))
    except ValueError:
        allowed = ", ".join(member.value for member in Category)
        raise CorpusError(f"`category` invalide (valeurs permises : {allowed})") from None

    used = tuple(
        Usage(algorithm, _require_str(item, "evidence"))
        for item, algorithm in _algorithm_items(entry, "used", kb)
    )
    for usage in used:
        if not _EVIDENCE.fullmatch(usage.evidence):
            raise CorpusError(
                f"`evidence` de {usage.algorithm!r} doit commencer par `fichier:ligne`"
            )

    uncertain = tuple(
        Uncertain(algorithm, _require_str(item, "reason"))
        for item, algorithm in _algorithm_items(entry, "uncertain", kb)
    )

    both = {usage.algorithm for usage in used} & {item.algorithm for item in uncertain}
    if both:
        raise CorpusError(f"à la fois `used` et `uncertain` : {', '.join(sorted(both))}")
    if category is Category.NO_CRYPTO and (used or uncertain):
        raise CorpusError("une crate `no-crypto` ne peut pas citer d'algorithme")

    notes = entry.get("notes")
    if notes is not None:
        notes = _require_str(entry, "notes")

    batch = entry.get("batch")
    if batch is not None and (not isinstance(batch, str) or not _BATCH.fullmatch(batch)):
        raise CorpusError("`batch` doit être en minuscules, chiffres et tirets (random-2026-12-10)")

    census = _optional_date(entry, "census")
    missed = _optional_date(entry, "missed")
    origins = {"batch": batch, "census": census, "missed": missed}
    given = [f"`{field}`" for field, value in origins.items() if value is not None]
    if len(given) > 1:
        raise CorpusError(f"{' et '.join(given)} s'excluent : une seule origine par étiquette")

    return Label(
        crate=crate,
        version=version,
        checksum=checksum,
        category=category,
        labeled_on=labeled_on,
        used=used,
        uncertain=uncertain,
        notes=notes,
        batch=batch,
        census=census,
        missed=missed,
    )


def _optional_date(entry: dict[str, Any], field: str) -> date | None:
    value = entry.get(field)
    # `datetime` hérite de `date` : une date avec une heure serait acceptée sans ce refus.
    if value is not None and (not isinstance(value, date) or isinstance(value, datetime)):
        raise CorpusError(f"`{field}` doit être une date AAAA-MM-JJ")
    return value


def _algorithm_items(
    entry: dict[str, Any], field: str, kb: KnowledgeBase
) -> list[tuple[dict[str, Any], str]]:
    """Lit une liste `[{algorithm: …, …}]` : vérifie références et doublons.

    Renvoie chaque élément avec son identifiant d'algorithme validé ; l'appelant lit le reste.
    """
    items = entry.get(field) or []  # `uncertain` absent ou vide : liste vide
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise CorpusError(f"`{field}` doit être une liste d'entrées")

    result: list[tuple[dict[str, Any], str]] = []
    seen: set[str] = set()
    for item in items:
        algorithm = _require_str(item, "algorithm")
        if algorithm not in kb.algorithms:
            raise CorpusError(f"`{field}` : algorithme inconnu {algorithm!r} (absent du catalogue)")
        if algorithm in seen:
            raise CorpusError(f"`{field}` : algorithme en double {algorithm!r}")
        seen.add(algorithm)
        result.append((item, algorithm))
    return result


def _require_str(entry: dict[str, Any], field: str) -> str:
    value = entry.get(field)
    if not isinstance(value, str) or not value.strip():
        raise CorpusError(f"champ `{field}` manquant ou non textuel")
    return value.strip()
