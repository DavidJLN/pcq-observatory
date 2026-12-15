"""Interface en ligne de commande : `pqcobs scan <dossier>`, `pqcobs summary <cbom.json>`.

La commande `pqcobs` est créée par `pip install`, à partir de `[project.scripts]` dans
`pyproject.toml` : pip écrit un petit lanceur qui appelle `main()` et transmet son code de
retour au système (`sys.exit(main())`).

On utilise `argparse`, de la bibliothèque standard : il suffit pour quelques options, et on
évite une dépendance de plus (click, typer…) pour un outil qui sera aussi installé dans une
GitHub Action.
"""

import argparse
import json
import sys
from pathlib import Path

from pqcobs import __version__
from pqcobs.cbom import build_cbom
from pqcobs.knowledge import load_knowledge
from pqcobs.manifest import ManifestError
from pqcobs.summary import render_summary


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée. `argv` sans le nom du programme ; `None` : les arguments du processus.

    Renvoie le code de sortie : 0 succès, 1 échec. Une commande mal écrite est traitée par
    argparse, qui affiche l'usage et termine avec le code 2.
    """
    args = _parser().parse_args(argv)
    if args.command == "summary":
        return _summary(args.cbom)
    return _scan(args)


def _summary(path: Path) -> int:
    """`pqcobs summary` : écrit le résumé markdown du CBOM `path` sur la sortie standard.

    Pas d'option `-o` : la GitHub Action *ajoute* le résumé au fichier du job summary
    (`>> "$GITHUB_STEP_SUMMARY"`), que d'autres étapes remplissent aussi.
    """
    try:
        cbom = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        print(f"pqcobs : {path} : lecture impossible ({error.strerror})", file=sys.stderr)
        return 1
    except json.JSONDecodeError as error:
        print(f"pqcobs : {path} : JSON invalide ({error})", file=sys.stderr)
        return 1

    _write_stdout(render_summary(cbom))
    return 0


def _write_stdout(text: str) -> None:
    # Sous Windows, la console n'est pas forcément en UTF-8 : sans cela, écrire « é » ou « — »
    # pourrait échouer. JSON et markdown s'écrivent ici en UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(text)


def _scan(args: argparse.Namespace) -> int:
    """`pqcobs scan` : analyse la crate et écrit son CBOM."""
    try:
        cbom = build_cbom(args.path, load_knowledge())
    except ManifestError as error:
        # Erreur attendue (mauvais dossier, manifeste invalide) : un message court sur la
        # sortie d'erreur, pas une trace Python. La sortie standard reste réservée au CBOM,
        # pour qu'une redirection (`pqcobs scan . > cbom.json`) ne capture jamais d'erreur.
        print(f"pqcobs : {error}", file=sys.stderr)
        return 1

    # `ensure_ascii=False` : les accents sont écrits tels quels, pas en `é`.
    text = json.dumps(cbom, indent=2, ensure_ascii=False) + "\n"
    if args.output is None:
        _write_stdout(text)
    else:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as error:
            print(
                f"pqcobs : {args.output} : écriture impossible ({error.strerror})", file=sys.stderr
            )
            return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pqcobs",
        description="Inventaire de la cryptographie d'un projet et de sa préparation "
        "post-quantique, au format CBOM (CycloneDX 1.7).",
    )
    parser.add_argument("--version", action="version", version=f"pqcobs {__version__}")
    # Sous-commandes, comme `git commit` : d'autres viendront (comparer deux CBOM…).
    commands = parser.add_subparsers(dest="command", required=True, metavar="commande")

    scan = commands.add_parser("scan", help="analyse une crate Rust et produit son CBOM")
    scan.add_argument("path", type=Path, help="dossier de la crate (celui de son Cargo.toml)")
    scan.add_argument(
        "-o",
        "--output",
        type=Path,
        help="fichier où écrire le CBOM (par défaut : la sortie standard)",
    )

    summary = commands.add_parser(
        "summary", help="écrit le résumé markdown d'un CBOM (sur la sortie standard)"
    )
    summary.add_argument("cbom", type=Path, help="fichier CBOM (JSON) produit par `pqcobs scan`")
    return parser
