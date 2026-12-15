"""Tests du résumé markdown d'un CBOM (phase 4, pour la GitHub Action).

Le CBOM est fait pour les machines : quelques centaines de lignes de JSON. Le résumé en tire un
tableau lisible, destiné au *job summary* de GitHub Actions : un fichier markdown dont GitHub
donne le chemin dans la variable `$GITHUB_STEP_SUMMARY`, et qu'il affiche sur la page du run.

Choix de conception, fixés par ces tests :
- **Une ligne par algorithme**, N1 et N2 côte à côte avec leur confiance : le lecteur voit ce
  que chaque niveau a trouvé, sans verdict ni seuil (même cadrage que l'entrepôt).
- **L'identifiant de la base** (`rsa-encryption`) plutôt que le nom affiché, dont certains
  sont en français (« RSA (chiffrement) ») : stable et clair pour tous. Un CBOM d'un autre
  outil n'a pas cet identifiant : on se rabat alors sur le nom.
- **Tri par urgence de la classe**, puis par identifiant : ce qui est cassé dès aujourd'hui
  d'abord.
- **En anglais** : il s'affiche dans la CI de n'importe qui (même exception que PyPI).
- **Aucun chiffre de précision en dur** : il serait vite périmé ; on renvoie à RESULTS.md.
- **Lit le CBOM, pas l'analyse** : on peut résumer un CBOM déjà produit, y compris par une
  version antérieure de pqcobs. La version affichée est donc celle qui a produit le CBOM.

La cible complète est écrite à la main, comme le CBOM cible :
`fixtures/demo-signer/expected.summary.md`. Elle reprend la version de pqcobs inscrite dans
`expected.cbom.json` (pas celle du code installé) : les deux cibles doivent s'accorder entre
elles. Les aligner sur la version publiée n'est qu'une question de lisibilité.
"""

import json
from pathlib import Path
from typing import Any

from pqcobs.summary import render_summary

FIXTURE = Path(__file__).parent / "fixtures" / "demo-signer"


def load_expected_cbom() -> dict[str, Any]:
    return json.loads((FIXTURE / "expected.cbom.json").read_text(encoding="utf-8"))


def foreign_asset(name: str, n1: float | None = None, n2: float | None = None) -> dict[str, Any]:
    """Un composant `cryptographic-asset` minimal, sans nos propriétés `pqcobs:`.

    C'est ce que produirait un autre outil : seulement ce que CycloneDX prévoit.
    """
    methods = []
    if n1 is not None:
        methods.append({"technique": "manifest-analysis", "confidence": n1, "value": "x"})
    if n2 is not None:
        methods.append({"technique": "source-code-analysis", "confidence": n2, "value": "x"})
    return {
        "type": "cryptographic-asset",
        "bom-ref": f"crypto/algorithm/{name}",
        "name": name,
        "evidence": {"identity": [{"field": "name", "confidence": 1.0, "methods": methods}]},
    }


def asset(
    knowledge_id: str,
    classification: str,
    n1: float | None = None,
    n2: float | None = None,
) -> dict[str, Any]:
    """Un composant tel que pqcobs le produit, avec ses propriétés `pqcobs:`.

    Le nom affiché diffère volontairement de l'identifiant : les tests vérifient ainsi que
    c'est bien l'identifiant qui apparaît dans le tableau.
    """
    component = foreign_asset(f"Nom de {knowledge_id}", n1, n2)
    component["properties"] = [
        {"name": "pqcobs:knowledge-id", "value": knowledge_id},
        {"name": "pqcobs:classification", "value": classification},
    ]
    return component


def cbom_with(*components: dict[str, Any]) -> dict[str, Any]:
    """Un CBOM minimal de la crate `demo` 1.0.0, produit par pqcobs 9.9.9."""
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.7",
        "version": 1,
        "metadata": {
            "tools": {
                "components": [{"type": "application", "name": "pqcobs", "version": "9.9.9"}]
            },
            "component": {"type": "library", "name": "demo", "version": "1.0.0"},
        },
        "components": list(components),
    }


def table_rows(summary: str) -> list[str]:
    """Les lignes de données du tableau (sans l'en-tête ni la ligne de séparation)."""
    rows = [line for line in summary.splitlines() if line.startswith("| ")]
    return rows[1:]


def first_column(summary: str) -> list[str]:
    return [row.split(" | ")[0].removeprefix("| ") for row in table_rows(summary)]


def test_demo_signer_matches_expected_summary() -> None:
    expected = (FIXTURE / "expected.summary.md").read_text(encoding="utf-8")

    assert render_summary(load_expected_cbom()) == expected


def test_heading_names_the_crate_and_the_producing_version() -> None:
    summary = render_summary(cbom_with(asset("aes-256", "quantum-safe-symmetric", n1=1.0)))

    assert summary.startswith("## pqcobs — demo 1.0.0\n")
    assert "detected by pqcobs 9.9.9" in summary


def test_rows_show_the_knowledge_id_not_the_display_name() -> None:
    summary = render_summary(cbom_with(asset("rsa-encryption", "quantum-vulnerable", n1=0.5)))

    assert first_column(summary) == ["rsa-encryption"]
    assert "Nom de" not in summary


def test_rows_are_sorted_by_urgency_then_id() -> None:
    summary = render_summary(
        cbom_with(
            asset("aes-256", "quantum-safe-symmetric", n1=1.0),
            asset("ml-kem", "quantum-resistant", n1=1.0),
            asset("x25519-ml-kem-768", "hybrid", n1=1.0),
            asset("aes-128", "quantum-weakened", n1=1.0),
            asset("ed25519", "quantum-vulnerable", n1=1.0),
            asset("ecdsa", "quantum-vulnerable", n1=1.0),
            asset("md5", "classically-broken", n1=1.0),
        )
    )

    assert first_column(summary) == [
        "md5",
        "ecdsa",
        "ed25519",
        "aes-128",
        "x25519-ml-kem-768",
        "ml-kem",
        "aes-256",
    ]


def test_missing_level_is_shown_as_a_dash() -> None:
    summary = render_summary(
        cbom_with(
            asset("sha-256", "quantum-safe-symmetric", n2=1.0),
            asset("sha-1", "classically-broken", n1=0.25),
        )
    )

    assert table_rows(summary) == [
        "| sha-1 | classically-broken | 0.25 | — |",
        "| sha-256 | quantum-safe-symmetric | — | 1.0 |",
    ]


def test_foreign_asset_shows_its_name_as_unknown_and_comes_last() -> None:
    # Un CBOM produit par un autre outil n'a pas nos propriétés `pqcobs:` : on le résume
    # quand même, avec son nom et sans inventer de classe.
    summary = render_summary(
        cbom_with(
            foreign_asset("Foo", n1=1.0),
            asset("aes-256", "quantum-safe-symmetric", n1=1.0),
        )
    )

    assert table_rows(summary)[-1] == "| Foo | unknown | 1.0 | — |"


def test_library_components_are_not_rows() -> None:
    # Les bibliothèques (`type: library`) sont des composants du CBOM, pas des algorithmes.
    cbom = cbom_with(asset("aes-256", "quantum-safe-symmetric", n1=1.0))
    cbom["components"].append({"type": "library", "name": "aes", "purl": "pkg:cargo/aes"})

    assert first_column(render_summary(cbom)) == ["aes-256"]


def test_no_cryptography_says_so_without_a_table() -> None:
    summary = render_summary(cbom_with())

    assert "No cryptographic algorithm detected." in summary
    assert "| Algorithm |" not in summary


def test_summary_ends_with_a_single_newline() -> None:
    # Ajouté à la suite d'autres résumés dans `$GITHUB_STEP_SUMMARY` : il doit finir proprement.
    summary = render_summary(load_expected_cbom())

    assert summary.endswith("\n")
    assert not summary.endswith("\n\n")
