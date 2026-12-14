"""Mesures figées à la première rencontre de chaque lot (`corpus/measures/`).

Pourquoi : le détecteur est corrigé à partir des crates du corpus. Mesuré ensuite sur ces
mêmes crates, il paraît meilleur qu'il ne l'est sur des crates inconnues, comme une note
d'examen obtenue sur les questions qu'on a révisées. On mesure donc chaque nouveau lot,
tiré au hasard, **avant** toute correction, et on fige le résultat ici. Ces chiffres
estiment honnêtement la performance réelle ; ceux de `RESULTS.md` sur tout le corpus
montrent l'état du détecteur après corrections.

Le fichier `corpus/measures/first_contact.yaml` n'est écrit que par
`measure.py --first-contact <lot>`, qui refuse de remesurer un lot : ne pas le modifier à
la main.
"""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from corpus_labels import CORPUS_DIR
from evaluation import Score, format_ratio

# Hors du dossier des étiquettes : le chargeur du corpus lit tous les `.yaml` de `corpus/`.
FIRST_CONTACT_FILE = CORPUS_DIR / "measures" / "first_contact.yaml"


class FirstContactError(ValueError):
    """Mesure de première rencontre impossible ou invalide."""


@dataclass(frozen=True)
class FirstContact:
    """Les chiffres d'un lot, mesurés avant toute correction du détecteur."""

    batch: str
    measured_on: date
    detector_version: str  # version de pqcobs au moment de la mesure
    crates: tuple[str, ...]
    n1: Score  # totaux du lot pour N1
    n2: Score  # totaux du lot pour N2


def load_first_contacts(path: Path = FIRST_CONTACT_FILE) -> list[FirstContact]:
    """Les lots mesurés, dans l'ordre de leur mesure. Aucun si le fichier n'existe pas."""
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as file:
        entries = yaml.safe_load(file) or []
    return [_parse(entry) for entry in entries]


def record_first_contact(path: Path, contact: FirstContact) -> None:
    """Ajoute la mesure d'un lot. Refuse un lot déjà mesuré : sa mesure est figée."""
    contacts = load_first_contacts(path)
    if any(existing.batch == contact.batch for existing in contacts):
        raise FirstContactError(f"lot {contact.batch!r} déjà mesuré : sa mesure est figée")
    entries = [_serialize(existing) for existing in [*contacts, contact]]
    # `sort_keys=False` : l'ordre des champs reste celui de la dataclass, lisible.
    path.write_text(yaml.safe_dump(entries, sort_keys=False, allow_unicode=True), encoding="utf-8")


def render_first_contacts(contacts: Sequence[FirstContact]) -> str:
    """Tableau Markdown : une ligne par lot, avec les intervalles de confiance."""
    if not contacts:
        return "Aucun lot mesuré pour l'instant.\n"
    lines = [
        "| Lot | Mesuré le | Version | Crates | N1 précision | N1 rappel | N1 sans FP "
        "| N2 précision | N2 rappel | N2 sans FP |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in contacts:
        lines.append(
            f"| {c.batch} | {c.measured_on.isoformat()} | {c.detector_version} "
            f"| {len(c.crates)} | {_cells(c.n1)} | {_cells(c.n2)} |"
        )
    return "\n".join(lines) + "\n"


def _cells(s: Score) -> str:
    precision = format_ratio(s.precision, s.precision_interval())
    recall = format_ratio(s.recall, s.recall_interval())
    return f"{precision} | {recall} | {s.clean_crates}"


def _serialize(contact: FirstContact) -> dict[str, Any]:
    entry = asdict(contact)
    entry["crates"] = list(contact.crates)
    # YAML « sûr » ne sait pas écrire de tuples : le détail par crate passe en listes.
    for level in ("n1", "n2"):
        entry[level]["per_crate"] = [list(counts) for counts in entry[level]["per_crate"]]
    return entry


def _parse(entry: dict[str, Any]) -> FirstContact:
    try:
        return FirstContact(
            batch=entry["batch"],
            measured_on=entry["measured_on"],
            detector_version=entry["detector_version"],
            crates=tuple(entry["crates"]),
            n1=_parse_score(entry["n1"]),
            n2=_parse_score(entry["n2"]),
        )
    except (KeyError, TypeError) as error:
        raise FirstContactError(f"entrée invalide dans first_contact.yaml : {error}") from None


def _parse_score(entry: dict[str, Any]) -> Score:
    # Les lots figés avant qu'on garde le détail par crate n'ont pas de `per_crate`.
    per_crate = tuple(tuple(counts) for counts in entry.get("per_crate", []))
    return Score(**{**entry, "per_crate": per_crate})
