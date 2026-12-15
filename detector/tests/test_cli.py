"""Tests de l'interface en ligne de commande (phases 1 et 4).

`pqcobs scan <dossier>` analyse la crate du dossier et écrit son CBOM en JSON, sur la sortie
standard ou dans un fichier (`-o`). `pqcobs summary <cbom.json>` (phase 4) écrit le résumé
markdown d'un CBOM sur la sortie standard, pour le *job summary* de GitHub Actions.

Les tests appellent `main(argv)` directement, sans lancer de processus : c'est plus rapide, et
`capsys` (fixture de pytest) capture ce que la commande écrit sur la sortie standard et la
sortie d'erreur.

Codes de sortie, selon la convention Unix : 0 succès, 1 échec de l'analyse, 2 commande mal
écrite (c'est le code qu'utilise `argparse`).
"""

import json
from importlib.metadata import entry_points
from pathlib import Path

import pytest

from pqcobs import __version__
from pqcobs.cbom import build_cbom
from pqcobs.cli import main
from pqcobs.knowledge import load_knowledge

FIXTURE = Path(__file__).parent / "fixtures" / "demo-signer"
EXPECTED_CBOM = FIXTURE / "expected.cbom.json"


def test_scan_prints_cbom_on_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(FIXTURE)]) == 0

    out = capsys.readouterr().out
    assert json.loads(out) == build_cbom(FIXTURE, load_knowledge())


def test_output_is_indented_utf8_json_ending_with_newline(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Lisible par un humain et propre dans git : indentation, accents écrits tels quels
    # (« dépendance », pas « d\\u00e9pendance »), et un saut de ligne final, comme tout fichier
    # texte POSIX.
    main(["scan", str(FIXTURE)])

    out = capsys.readouterr().out
    assert out.startswith('{\n  "bomFormat": "CycloneDX"')
    assert "dépendance rsa 0.10.0" in out
    assert out.endswith("}\n")


def test_scan_writes_cbom_to_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    output = tmp_path / "demo.cbom.json"

    assert main(["scan", str(FIXTURE), "-o", str(output)]) == 0

    # Écrit en UTF-8 explicitement : sous Windows, l'encodage par défaut n'est pas l'UTF-8.
    assert json.loads(output.read_text(encoding="utf-8")) == build_cbom(FIXTURE, load_knowledge())
    assert capsys.readouterr().out == ""


def test_directory_without_manifest_fails_with_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Une erreur attendue (mauvais dossier) donne un message court, pas une trace Python.
    assert main(["scan", str(tmp_path)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Cargo.toml" in captured.err
    assert "Traceback" not in captured.err


def test_unwritable_output_fails_with_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "dossier-absent" / "demo.cbom.json"

    assert main(["scan", str(FIXTURE), "-o", str(output)]) == 1

    err = capsys.readouterr().err
    assert "dossier-absent" in err
    assert "Traceback" not in err


def test_summary_prints_markdown_on_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    # Sortie standard seulement, pas d'option `-o` : l'action *ajoute* le résumé au fichier
    # du job summary (`>> "$GITHUB_STEP_SUMMARY"`), que d'autres étapes remplissent aussi.
    # Une option qui écrase le fichier serait un piège.
    from pqcobs.summary import render_summary

    assert main(["summary", str(EXPECTED_CBOM)]) == 0

    out = capsys.readouterr().out
    cbom = json.loads(EXPECTED_CBOM.read_text(encoding="utf-8"))
    assert out == render_summary(cbom)


def test_summary_of_missing_file_fails_with_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "absent.cbom.json"

    assert main(["summary", str(missing)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "absent.cbom.json" in captured.err
    assert "Traceback" not in captured.err


def test_summary_of_invalid_json_fails_with_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.cbom.json"
    broken.write_text("{ pas du JSON", encoding="utf-8")

    assert main(["summary", str(broken)]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "broken.cbom.json" in captured.err
    assert "Traceback" not in captured.err


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    # argparse affiche la version puis termine le programme en levant SystemExit(0).
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"pqcobs {__version__}\n"


def test_missing_command_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])

    assert exit_info.value.code == 2
    assert "usage" in capsys.readouterr().err


def test_pqcobs_command_is_installed() -> None:
    # `pip install` crée la commande `pqcobs` à partir de `[project.scripts]` du pyproject.toml.
    # On vérifie la déclaration installée plutôt que de lancer un processus.
    (script,) = entry_points(group="console_scripts", name="pqcobs")

    assert script.value == "pqcobs.cli:main"
