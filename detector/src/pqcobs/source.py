"""Niveau N2 : analyse du code source Rust avec tree-sitter.

tree-sitter est un analyseur syntaxique : il transforme le texte en arbre, un nœud par
construction du langage (déclaration `use`, chemin, groupe `{…}`…). Contrairement à une
expression régulière, il ne se laisse pas piéger par un `use` en commentaire ou dans une chaîne,
et il sait déplier les groupes imbriqués. Il tolère aussi les erreurs de syntaxe : une partie
illisible du fichier ne fait pas perdre le reste.

Étape 1 : extraire les chemins importés par `use`, avec leur ligne.
Étape 2 : relier ces chemins aux algorithmes, via les `symbols` de la base de connaissances.

Limites connues, traitées plus tard :
- un `use` sous `#[cfg(test)]` ou `#[cfg(feature = "…")]` est extrait comme les autres, même
  s'il n'est pas compilé par défaut ;
- seuls les `use` sont lus : un chemin écrit en entier dans le code
  (`ring::signature::Ed25519KeyPair::generate_pkcs8(…)`) ou un module importé puis utilisé
  (`use ring::signature;` puis `signature::ECDSA_…`) échappe encore à la détection ;
- une dépendance renommée dans Cargo.toml (`package = "…"`) n'est pas reconnue sous son alias.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import tree_sitter_rust
from tree_sitter import Language, Node, Parser

from pqcobs.detection import Detection, Level
from pqcobs.knowledge import Crate, KnowledgeBase, Symbol

# La grammaire Rust, compilée en C et livrée par le paquet `tree-sitter-rust`. Chargée une
# seule fois, au premier import du module.
_RUST = Language(tree_sitter_rust.language())


@dataclass(frozen=True)
class UsePath:
    """Un élément importé par `use`, avec son chemin complet."""

    path: str  # `rsa::pkcs1v15::SigningKey` : préfixes dépliés, alias ignoré
    line: int  # ligne (à partir de 1) où l'élément est écrit


def extract_uses(source: bytes) -> list[UsePath]:
    """Les chemins importés par les déclarations `use` de `source`, dans l'ordre du fichier."""
    # tree-sitter travaille sur des octets (UTF-8), pas sur des chaînes Python.
    tree = Parser(_RUST).parse(source)
    paths: list[UsePath] = []
    for declaration in _find_all(tree.root_node, "use_declaration"):
        argument = declaration.child_by_field_name("argument")
        if argument is not None:
            paths.extend(_expand(argument, prefix=""))
    return paths


def _find_all(node: Node, node_type: str) -> list[Node]:
    """Tous les nœuds de type `node_type` sous `node`, dans l'ordre du texte.

    Les `use` peuvent apparaître partout : en tête de fichier, dans un `mod`, dans une fonction.
    """
    found = []
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type == node_type:
            found.append(current)
        # Enfants empilés à l'envers : le premier enfant est dépilé en premier.
        stack.extend(reversed(current.children))
    return found


def _expand(node: Node, prefix: str) -> list[UsePath]:
    """Déplie un argument de `use` en chemins complets, récursivement.

    Formes possibles d'un argument (noms des nœuds de la grammaire tree-sitter-rust) :
    - `identifier`, `scoped_identifier`… : un chemin simple, `sha2::Sha256` ;
    - `use_as_clause`    : `Sha256 as H`, on garde le chemin et on ignore l'alias ;
    - `use_wildcard`     : `digest::*` ;
    - `scoped_use_list`  : `rsa::{…}`, un préfixe suivi d'un groupe ;
    - `use_list`         : le groupe `{…}` lui-même, dont chaque élément est un argument ;
    - `self` dans un groupe : désigne le préfixe lui-même (`use rsa::{self}` importe `rsa`).
    """
    match node.type:
        case "use_as_clause":
            path = node.child_by_field_name("path")
            return _expand(path, prefix) if path is not None else []
        case "scoped_use_list":
            path = node.child_by_field_name("path")
            group = node.child_by_field_name("list")
            inner = _join(prefix, _text(path)) if path is not None else prefix
            return _expand(group, inner) if group is not None else []
        case "use_list":
            return [path for child in node.named_children for path in _expand(child, prefix)]
        case "self":
            return [UsePath(prefix, _line(node))]
        case _:  # chemin simple ou joker : son texte suffit
            return [UsePath(_join(prefix, _text(node)), _line(node))]


def _text(node: Node) -> str:
    """Texte d'un chemin, normalisé : sans espaces ni `::` initial (`::sha2` → `sha2`)."""
    raw = node.text.decode("utf-8") if node.text is not None else ""
    return "".join(raw.split()).removeprefix("::")


def _join(prefix: str, path: str) -> str:
    return f"{prefix}::{path}" if prefix else path


def _line(node: Node) -> int:
    # tree-sitter compte les lignes à partir de 0 ; les éditeurs et le CBOM, à partir de 1.
    return node.start_point.row + 1


# --- Étape 2 : des chemins aux algorithmes ---------------------------------------------------


def detect_from_source(root: Path, kb: KnowledgeBase) -> list[Detection]:
    """Détection N2 sur une crate entière : son code livré, `src/**/*.rs` et `build.rs`.

    Comme pour l'étiquetage du corpus, `tests/`, `examples/` et `benches/` sont ignorés : ils
    ne sont pas compilés chez l'utilisateur de la crate.
    """
    files = sorted((root / "src").rglob("*.rs"))
    if (root / "build.rs").is_file():
        files.append(root / "build.rs")

    detections = []
    for file in files:
        # `as_posix()` : séparateur `/` même sous Windows, pour un CBOM identique partout.
        location = file.relative_to(root).as_posix()
        detections.extend(detect_from_uses(extract_uses(file.read_bytes()), kb, location))
    return sorted(detections, key=_sort_key)


def detect_from_uses(
    uses: Iterable[UsePath], kb: KnowledgeBase, location: str | None = None
) -> list[Detection]:
    """Détection N2 : les algorithmes désignés par les chemins importés.

    `location` est le fichier d'où viennent les `uses`, recopié dans chaque détection.
    Une détection par couple (algorithme, chemin), triées par algorithme puis chemin. Un chemin
    qui ne correspond à aucun symbole connu ne produit rien : un trait générique comme
    `sha2::Digest` ou un joker `rsa::*` ne dit pas quel algorithme est utilisé.

    Confiance = 1 / nombre d'algorithmes désignés par le symbole, comme pour N1 : un symbole
    précis (`Aes256Gcm`) vaut 1, un symbole ambigu (`RsaPrivateKey` : signer ou déchiffrer)
    vaut 0,5.
    """
    # Dans le code Rust, une crate s'appelle par son nom Cargo, tirets remplacés par des
    # soulignés : un identifiant Rust ne peut pas contenir de tiret (`aes-gcm` → `aes_gcm`).
    crates_by_rust_name = {name.replace("-", "_"): crate for name, crate in kb.crates.items()}

    detections = []
    for use in uses:
        root, _, relative = use.path.partition("::")
        crate = crates_by_rust_name.get(root)
        if crate is None or not relative:
            continue
        symbol = _matching_symbol(crate, relative)
        if symbol is None:
            continue
        confidence = round(1 / len(symbol.algorithms), 2)
        for algorithm in symbol.algorithms:
            detections.append(
                Detection(algorithm, Level.N2, confidence, use.path, location, use.line)
            )

    return sorted(detections, key=_sort_key)


def _sort_key(detection: Detection) -> tuple[str, str, str, int]:
    """Algorithme, puis chemin, puis emplacement : un ordre stable pour des sorties stables."""
    return (detection.algorithm, detection.source, detection.location or "", detection.line or 0)


def _matching_symbol(crate: Crate, relative_path: str) -> Symbol | None:
    """Le premier symbole de la crate (ordre du fichier) qui couvre `relative_path`."""
    segments = relative_path.split("::")
    for symbol in crate.symbols:
        pattern = symbol.pattern.split("::")
        # Comparaison segment par segment : le motif couvre le chemin s'il en est un début.
        # Ainsi `pss` couvre `pss::SigningKey` mais pas `pssx`, et le joker `*` d'un motif
        # ne déborde jamais sur le segment suivant. `fnmatchcase` respecte la casse, comme Rust.
        if len(pattern) <= len(segments) and all(
            fnmatchcase(segment, part) for segment, part in zip(segments, pattern, strict=False)
        ):
            return symbol
    return None
