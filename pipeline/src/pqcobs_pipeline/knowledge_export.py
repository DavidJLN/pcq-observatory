"""Export de la base de connaissances du détecteur, pour l'entrepôt (phase 3).

La base de connaissances est écrite en YAML, lisible et commentée pour les humains ; DuckDB ne
lit pas le YAML. On l'exporte donc en JSON Lines, le format de la zone brute (voir `scan.py`) :
une ligne par algorithme du catalogue, avec sa classification. L'entrepôt en tire sa dimension
des algorithmes.

L'export est rangé sous l'empreinte du détecteur (`knowledge/<détecteur>/algorithms.jsonl`),
comme les scans : la base change avec le détecteur, et chaque scan doit se relier à la
classification qui avait cours quand il a tourné.
"""

import json
from pathlib import Path

from pqcobs.knowledge import KnowledgeBase


def write_algorithms(kb: KnowledgeBase, path: Path, *, detector: str) -> None:
    """Écrit le catalogue des algorithmes de `kb` dans `path`, une ligne par algorithme.

    Les lignes sont triées par identifiant : le fichier est reproductible, octet pour octet.
    """
    rows = [
        {
            "detector": detector,
            "id": algorithm.id,
            "name": algorithm.name,
            "family": algorithm.family,
            "primitive": algorithm.primitive.value,
            "classification": algorithm.classification.value,
            "standard": algorithm.standard,
            "components": list(algorithm.components),
        }
        for algorithm in sorted(kb.algorithms.values(), key=lambda a: a.id)
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    # `ensure_ascii=False` : les accents des noms (« RSA (signature) ») restent lisibles.
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
