"""Validation contre le schéma officiel CycloneDX 1.7, sans accès réseau.

Partagé par les tests du CBOM cible (`test_expected_cbom.py`) et de sa production
(`test_cbom.py`). Le schéma est copié dans `tests/schemas/cyclonedx-1.7/`.
"""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator
from referencing import Registry, Resource

SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "schemas" / "cyclonedx-1.7"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def cyclonedx_validator() -> Draft7Validator:
    """Validateur du schéma CycloneDX 1.7.

    Le schéma principal référence trois autres fichiers par une URL relative
    (`"$ref": "spdx.schema.json"`). Un `Registry` associe chaque URL (le `$id` du fichier) à sa
    copie locale : `jsonschema` résout alors les références sans rien télécharger.
    """
    resources = []
    for path in SCHEMAS_DIR.glob("*.schema.json"):
        schema = load_json(path)
        resources.append((schema["$id"], Resource.from_contents(schema)))
    registry: Registry = Registry().with_resources(resources)

    bom_schema = load_json(SCHEMAS_DIR / "bom-1.7.schema.json")
    return Draft7Validator(bom_schema, registry=registry)


def registry_families() -> set[str]:
    """Le registre officiel des familles d'algorithmes (`algorithmFamily`)."""
    defs = load_json(SCHEMAS_DIR / "cryptography-defs.schema.json")
    return set(defs["definitions"]["algorithmFamiliesEnum"]["enum"])
