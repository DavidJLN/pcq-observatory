"""Résumé markdown d'un CBOM, pour un humain (phase 4).

Le CBOM est fait pour les machines. Ce résumé en tire un tableau lisible : une ligne par
algorithme, avec sa classe et la confiance de chaque niveau de détection. Il est destiné au
*job summary* de GitHub Actions (le markdown qu'une étape écrit dans `$GITHUB_STEP_SUMMARY`
s'affiche sur la page du run), mais il sert partout où on lit du markdown.

On lit le CBOM, pas le résultat de l'analyse : on peut donc résumer un CBOM déjà produit, même
par une autre version de pqcobs ou par un autre outil (on se rabat alors sur ce que CycloneDX
prévoit). Le texte est en anglais : il s'affiche dans la CI de n'importe qui.

Pas de verdict ni de seuil : le résumé montre ce que chaque niveau a trouvé, comme l'entrepôt.
"""

from typing import Any

from pqcobs.cbom import PROPERTY_PREFIX
from pqcobs.knowledge import Classification

# Ordre des lignes : la classe la plus urgente d'abord. `classically-broken` est cassé dès
# aujourd'hui ; `quantum-vulnerable` le sera par un ordinateur quantique (Shor) ;
# `quantum-weakened` garde une marge réduite (Grover). Viennent ensuite les algorithmes prêts.
_URGENCY = [
    Classification.CLASSICALLY_BROKEN,
    Classification.QUANTUM_VULNERABLE,
    Classification.QUANTUM_WEAKENED,
    Classification.HYBRID,
    Classification.QUANTUM_RESISTANT,
    Classification.QUANTUM_SAFE_SYMMETRIC,
]
# Classe d'un algorithme sans propriété `pqcobs:classification` (CBOM d'un autre outil).
UNKNOWN = "unknown"

# Techniques CycloneDX des deux niveaux, dans l'ordre des colonnes (voir cbom.py).
_N1_TECHNIQUE = "manifest-analysis"
_N2_TECHNIQUE = "source-code-analysis"

_MISSING = "—"

RESULTS_URL = (
    "https://github.com/DavidJLN/pcq-observatory/blob/main/detector/tests/corpus/RESULTS.md"
)

_LEGEND = """\
- **N1 (manifest)**: a declared dependency provides the algorithm. It overestimates: \
depending on a crate does not mean using the algorithm.
- **N2 (source code)**: the algorithm's types or functions appear in the code."""


def render_summary(cbom: dict[str, Any]) -> str:
    """Renvoie le résumé markdown du CBOM `cbom` (le document JSON déjà chargé)."""
    metadata = cbom.get("metadata", {})
    subject = metadata.get("component", {})
    heading = " ".join(filter(None, ["## pqcobs —", subject.get("name"), subject.get("version")]))

    rows = sorted(
        (
            _row(component)
            for component in cbom.get("components", [])
            if component.get("type") == "cryptographic-asset"
        ),
        key=lambda row: (_rank(row[1]), row[0]),
    )
    if not rows:
        return f"{heading}\n\nNo cryptographic algorithm detected.\n"

    tool = " ".join(filter(None, ["pqcobs", _tool_version(metadata)]))
    lines = [
        heading,
        "",
        f"Cryptographic algorithms detected by {tool}, "
        "with the confidence (0 to 1) of each detection level:",
        "",
        _LEGEND,
        "",
        "| Algorithm | Classification | N1 (manifest) | N2 (source code) |",
        "|---|---|---|---|",
        *(f"| {' | '.join(row)} |" for row in rows),
        "",
        "The precision of each level is measured on a hand-labelled corpus: "
        f"[results]({RESULTS_URL}).",
    ]
    return "\n".join(lines) + "\n"


def _row(component: dict[str, Any]) -> tuple[str, str, str, str]:
    """(identifiant, classe, confiance N1, confiance N2) d'un algorithme du CBOM."""
    properties = {p["name"]: p["value"] for p in component.get("properties", [])}
    # L'identifiant de la base est stable et en anglais ; le nom affiché ne l'est pas toujours.
    identifier = properties.get(f"{PROPERTY_PREFIX}knowledge-id", component.get("name", "?"))
    classification = properties.get(f"{PROPERTY_PREFIX}classification", UNKNOWN)

    confidences: dict[str, float] = {}
    for identity in component.get("evidence", {}).get("identity", []):
        for method in identity.get("methods", []):
            confidences[method["technique"]] = method["confidence"]

    return (
        identifier,
        classification,
        _confidence(confidences.get(_N1_TECHNIQUE)),
        _confidence(confidences.get(_N2_TECHNIQUE)),
    )


def _confidence(value: float | None) -> str:
    return _MISSING if value is None else str(value)


def _rank(classification: str) -> int:
    """Rang d'urgence d'une classe ; une classe inconnue passe en dernier."""
    for rank, known in enumerate(_URGENCY):
        if classification == known:
            return rank
    return len(_URGENCY)


def _tool_version(metadata: dict[str, Any]) -> str | None:
    """La version de pqcobs qui a produit le CBOM, si elle y figure."""
    for tool in metadata.get("tools", {}).get("components", []):
        if tool.get("name") == "pqcobs":
            return tool.get("version")
    return None
