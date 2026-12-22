"""Niveau N2 : analyse du code source Rust avec tree-sitter.

tree-sitter est un analyseur syntaxique : il transforme le texte en arbre, un nœud par
construction du langage (déclaration `use`, chemin, groupe `{…}`…). Contrairement à une
expression régulière, il ne se laisse pas piéger par un `use` en commentaire ou dans une chaîne,
et il sait déplier les groupes imbriqués. Il tolère aussi les erreurs de syntaxe : une partie
illisible du fichier ne fait pas perdre le reste.

Étape 1 : extraire les chemins importés par `use` et ceux écrits directement dans le code
  (`md5::Md5::new()`, `hmac::Hmac<sha2::Sha512>`), avec leur ligne, en sautant le code
  désactivé par `#[cfg(…)]` (code de test, features non activées par défaut).
Étape 2 : relier ces chemins aux algorithmes, via les `symbols` de la base de connaissances.
Étape 3 : sur une crate entière, ne lire que les fichiers que le compilateur atteint en suivant
  les déclarations `mod x;` actives depuis les racines (`src/lib.rs`…).

Limites connues, traitées plus tard :
- les noms importés par un joker et utilisés seuls (`use ring::signature::*;` puis
  `ED25519`) échappent encore à la détection ;
- un joker réexporté (`use ring::*;`) est supposé fournir tout nom cherché dans son module,
  même un nom défini localement : approximation, sans effet tant que ce nom n'est pas un
  symbole de la base ;
- les noms importés par `use` ou déclarés par `mod` valent pour tout le fichier, sans tenir
  compte de la portée (bloc, fonction) : approximation ;
- dans les arguments d'une macro (`vec![…]`), on lit les chemins qualifiés, mais ni les `use`
  groupés, ni ce que la macro ajoute elle-même ;
- les modules produits par une macro ou un `include!` ne sont pas suivis.
"""

import re
from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import tree_sitter_rust
from tree_sitter import Language, Node, Parser

from pqcobs.cfg import evaluate_cfg
from pqcobs.detection import Detection, Level
from pqcobs.knowledge import Crate, KnowledgeBase, Symbol
from pqcobs.manifest import read_enabled_features, read_renamed_dependencies, read_target_paths

# La grammaire Rust, compilée en C et livrée par le paquet `tree-sitter-rust`. Chargée une
# seule fois, au premier import du module.
_RUST = Language(tree_sitter_rust.language())


@dataclass(frozen=True)
class UsePath:
    """Un élément importé par `use`, avec son chemin complet."""

    path: str  # `rsa::pkcs1v15::SigningKey` : préfixes dépliés, alias ignoré
    line: int  # ligne (à partir de 1) où l'élément est écrit


def extract_uses(source: bytes, features: Set[str] = frozenset()) -> list[UsePath]:
    """Les chemins importés par les déclarations `use` de `source`, dans l'ordre du fichier.

    Le code sûrement désactivé avec les `features` actives est sauté (voir `_active_children`).
    """
    # tree-sitter travaille sur des octets (UTF-8), pas sur des chaînes Python.
    return [use for use, _ in _scan(source, features).uses]


def extract_code_paths(source: bytes, features: Set[str] = frozenset()) -> list[UsePath]:
    """Les chemins qualifiés écrits dans le code, hors `use` : `md5::Md5::new()`, types…

    On garde le chemin le plus long (`md5::Md5::new`, pas aussi `md5::Md5`), sans ses
    paramètres génériques (`::<Sha256>`). Quand la racine du chemin est un nom importé par un
    `use` du fichier, elle est remplacée par le chemin de l'import (`use openssl::hash::
    MessageDigest;` puis `MessageDigest::sha256()` → `openssl::hash::MessageDigest::sha256`).
    Un chemin dont la racine est un module déclaré dans le fichier (`mod rsa;`) est écarté :
    il désigne un élément local, pas une crate.
    """
    return [path for path, _, _ in _scan(source, features).code_paths]


@dataclass(frozen=True)
class _ModuleDeclaration:
    """Une déclaration `mod nom;` (sans corps) : son code est dans un autre fichier."""

    name: str
    inline: tuple[str, ...]  # modules en ligne (`mod a { … }`) qui l'entourent, du plus externe
    # Chemins donnés par `#[path = "…"]` ou `#[cfg_attr(prédicat, path = "…")]`, qui remplacent
    # l'emplacement par convention. Plusieurs chemins : un par plateforme possible.
    paths: tuple[str, ...] = ()
    # L'emplacement par convention reste-t-il possible ? Non si un `path` s'applique sûrement.
    conventional: bool = True


# Suite des modules en ligne (`mod shim { … }`) qui entourent un élément dans son fichier.
Scope = tuple[str, ...]


@dataclass(frozen=True)
class _FileScan:
    """Ce qu'une seule analyse d'un fichier fournit.

    Un fichier peut contenir des modules en ligne (`mod shim { … }`) : chacun a ses propres
    imports. Une portée (`Scope`) est la suite des modules en ligne qui entourent un élément,
    `()` pour le module du fichier lui-même.
    """

    uses: list[tuple[UsePath, Scope]]
    # Chemins du code, dans l'ordre du fichier, avec l'import qui a complété leur racine
    # (`None` si le chemin est écrit en entier) et leur portée.
    code_paths: list[tuple[UsePath, str | None, Scope]]
    modules: list[_ModuleDeclaration]
    # Ce que chaque portée importe, donc ce que son module rend accessible à travers lui (un
    # « réexport ») : noms importés → chemin, et cibles des jokers (`use ring::*;` → `ring`).
    imported: dict[Scope, dict[str, str]]
    globs: dict[Scope, list[str]]
    # Fichiers insérés par `include!("…")` au niveau du module, relatifs au fichier analysé.
    includes: list[str]


_PATH_NODES = {"scoped_identifier", "scoped_type_identifier"}


def _scan(source: bytes, features: Set[str]) -> _FileScan:
    """Les `use`, les chemins du code et les déclarations de modules actifs d'un fichier."""
    # tree-sitter travaille sur des octets (UTF-8), pas sur des chaînes Python.
    tree = Parser(_RUST).parse(source)
    raw_uses: list[tuple[UsePath, Scope]] = []
    modules: list[_ModuleDeclaration] = []
    raw_paths: list[tuple[str, int, Scope]] = []  # chemins du code : texte, ligne, portée
    raw_imported: dict[Scope, dict[str, str]] = {}  # nom introduit par un `use` → chemin
    declared: dict[Scope, set[str]] = {}  # modules déclarés (`mod x;`, `mod x { … }`)
    includes: list[str] = []
    for node in _find_active(
        tree.root_node, {"use_declaration", "mod_item", "macro_invocation", *_PATH_NODES}, features
    ):
        scope = _scope(node)
        if node.type == "macro_invocation":
            included = _included_file(node)
            if included is not None:
                includes.append(included)
            raw_paths += [(path, line, scope) for path, line in _macro_paths(node, features)]
        elif node.type == "use_declaration":
            argument = node.child_by_field_name("argument")
            if argument is not None:
                raw_uses += [(use, scope) for use in _expand(argument, prefix="")]
                raw_imported.setdefault(scope, {}).update(_imported_names(argument, prefix=""))
        elif node.type == "mod_item":
            name = node.child_by_field_name("name")
            if name is not None:
                declared.setdefault(scope, set()).add(_text(name))
            if node.child_by_field_name("body") is None:  # `mod x;` et non `mod x { … }`
                modules.append(_module_declaration(node, features))
        elif _is_outermost_code_path(node):
            raw_paths.append((_strip_generics(_text(node)), _line(node), scope))

    def local(path: str, scope: Scope, excluded: str = "") -> str:
        """Rend explicite la racine d'un chemin quand elle est un nom de la portée (Rust 2018).

        Un module déclaré dans la portée est marqué `self::` (relatif au module courant, pas
        une crate) ; un nom importé est remplacé par son chemin (`use ring as ring_like;` puis
        `use ring_like::rand;`). `excluded` évite qu'un import se remplace par lui-même.
        """
        names = raw_imported.get(scope, {})
        for _ in range(8):  # borne les imports qui se citent en boucle
            root, _, rest = path.partition("::")
            if root in declared.get(scope, set()):
                return _join("self", path)
            target = names.get(root) if root != excluded else None
            if target is None:
                return path
            path = _join(target, rest)
        return path

    imported = {
        scope: {name: local(target, scope, excluded=name) for name, target in names.items()}
        for scope, names in raw_imported.items()
    }
    uses = [(UsePath(local(use.path, scope), use.line), scope) for use, scope in raw_uses]
    globs: dict[Scope, list[str]] = {}
    for use, scope in uses:
        if use.path.endswith("::*"):
            globs.setdefault(scope, []).append(use.path.removesuffix("::*"))

    code_paths: list[tuple[UsePath, str | None, Scope]] = []
    for path, line, scope in raw_paths:
        root, _, rest = path.partition("::")
        if not root.isidentifier():
            continue
        origin = imported.get(scope, {}).get(root)
        path = _join(origin, rest) if origin is not None else local(path, scope)
        code_paths.append((UsePath(path, line), origin, scope))
    return _FileScan(uses, code_paths, modules, imported, globs, includes)


# Macros dont les arguments ne sont pas du code de la crate : `quote!` et ses variantes
# fabriquent du code destiné à une autre crate, `stringify!` en fait un texte.
_QUOTING_MACROS = {"quote", "quote_spanned", "parse_quote", "parse_quote_spanned", "stringify"}

_PATH_TOKENS = {"identifier", "self", "super", "crate"}


def _macro_paths(invocation: Node, features: Set[str]) -> list[tuple[str, int]]:
    """Les chemins qualifiés écrits dans les arguments d'un appel de macro, avec leur ligne.

    Le compilateur transmet ces arguments à la macro comme une suite de jetons, et tree-sitter
    fait de même : pas de nœud pour un chemin, seulement `sha1`, `::`, `Sha1`. On recolle donc
    les jetons. Ce que la macro en fait reste inconnu, mais un chemin complet comme
    `sha1::Sha1` n'a guère d'autre raison d'y être que d'être utilisé.
    """
    macro = invocation.child_by_field_name("macro")
    if macro is None or _text(macro).rsplit("::", 1)[-1] in _QUOTING_MACROS:
        return []
    trees = [child for child in invocation.children if child.type == "token_tree"]
    return [found for tree in trees for found in _token_paths(tree, features)]


def _token_paths(tree: Node, features: Set[str]) -> list[tuple[str, int]]:
    """Les chemins d'une suite de jetons, groupes imbriqués compris."""
    tokens = [token for token in tree.children if token.type not in _COMMENTS]
    kinds = [token.type for token in tokens]
    found = []
    position = 0
    while position < len(tokens):
        token = tokens[position]
        if token.type == "#" and kinds[position + 1 : position + 2] == ["token_tree"]:
            position += 2
            if _is_inactive_cfg(tokens[position - 1], features):
                # La condition porte sur l'élément qui suit, jusqu'à son `;`, sa `,` ou son bloc.
                while position < len(tokens) and not _ends_item(tokens[position]):
                    position += 1
                position += 1
        elif token.type == "token_tree":
            quoted = kinds[max(position - 2, 0) : position] == ["identifier", "!"] and (
                _text(tokens[position - 2]) in _QUOTING_MACROS
            )
            if not quoted:
                found += _token_paths(token, features)
            position += 1
        elif token.type in _PATH_TOKENS:
            segments = [_text(token)]
            position += 1
            while kinds[position : position + 2] == ["::", "identifier"]:
                segments.append(_text(tokens[position + 1]))
                position += 2
            if len(segments) > 1:  # un nom seul (`Sha1`) peut être n'importe quoi
                found.append(("::".join(segments), _line(token)))
            # Paramètres génériques puis suite du chemin (`E::<T>::new`) : la suite commence
            # par `::`, donc par un jeton qui n'ouvre pas de chemin ; seul son premier nom
            # serait relu, et un nom seul est ignoré.
        else:
            position += 1
    return found


def _is_inactive_cfg(attribute: Node, features: Set[str]) -> bool:
    """Vrai pour le groupe `[cfg(prédicat)]` d'un attribut dont le prédicat est faux."""
    children = attribute.named_children
    if len(children) != 2 or _text(children[0]) != "cfg" or children[1].text is None:
        return False
    return evaluate_cfg(children[1].text.decode("utf-8").strip()[1:-1], features) is False


def _ends_item(token: Node) -> bool:
    return token.type in {";", ","} or (
        token.type == "token_tree" and token.children[0].type == "{"
    )


def _included_file(node: Node) -> str | None:
    """Le fichier qu'insère `include!("chemin")` au niveau d'un module, sinon `None`.

    `include!` colle le texte d'un fichier à sa place, à la compilation. On ne suit que la
    forme simple, une chaîne littérale, et seulement là où elle insère des éléments (en tête
    de fichier ou dans un module en ligne) : `include!(concat!(env!("OUT_DIR"), …))` désigne
    du code généré à la compilation, absent de l'archive de la crate.
    """
    macro = node.child_by_field_name("macro")
    statement = node.parent
    if (
        macro is None
        or _text(macro) != "include"
        or statement is None
        or statement.type != "expression_statement"
        or statement.parent is None
        or statement.parent.type not in {"source_file", "declaration_list"}
    ):
        return None
    arguments = [child for child in node.named_children if child.type == "token_tree"]
    if len(arguments) != 1:
        return None
    literals = arguments[0].named_children
    if len(literals) != 1 or literals[0].type != "string_literal":
        return None
    content = [c for c in literals[0].named_children if c.type == "string_content"]
    return _text(content[0]) if len(content) == 1 else None


def _scope(node: Node) -> Scope:
    """Les modules en ligne qui entourent `node`, du plus extérieur au plus intérieur."""
    names = []
    parent = node.parent
    while parent is not None:
        if parent.type == "mod_item":
            name = parent.child_by_field_name("name")
            if name is not None:
                names.append(_text(name))
        parent = parent.parent
    return tuple(reversed(names))


def _is_outermost_code_path(node: Node) -> bool:
    """Vrai pour un chemin du code qui n'est ni dans un `use`, ni le préfixe d'un plus long."""
    parent = node.parent
    # Un préfixe générique (`SigningKey::<Sha256>` dans `SigningKey::<Sha256>::new`) est
    # enveloppé dans un nœud `generic_type` : on le traverse pour trouver le chemin englobant.
    prefix, container = node, parent
    if container is not None and container.type == "generic_type":
        prefix, container = container, container.parent
    if container is not None and container.type in _PATH_NODES:
        if container.child_by_field_name("path") == prefix:
            return False  # `md5::Md5` dans `md5::Md5::new` : on garde le plus long
    ancestor = parent
    while ancestor is not None:
        if ancestor.type == "use_declaration":
            return False  # déjà relevé par `extract_uses`
        ancestor = ancestor.parent
    return True


def _imported_names(node: Node, prefix: str) -> dict[str, str]:
    """Noms qu'un argument de `use` introduit dans le fichier → chemin complet importé.

    Même parcours que `_expand`, mais on garde le nom local : le dernier segment, ou l'alias
    (`use ring::signature as sig;` introduit `sig`). Les jokers n'introduisent aucun nom
    connu, `as _` non plus. Un import d'une crate entière (`use sha2;`) ne change rien : le nom
    désigne déjà la crate.
    """
    match node.type:
        case "use_as_clause":
            path = node.child_by_field_name("path")
            alias = node.child_by_field_name("alias")
            if path is None or alias is None or _text(alias) == "_":
                return {}
            return {_text(alias): _join(prefix, _text(path))}
        case "scoped_use_list":
            path = node.child_by_field_name("path")
            group = node.child_by_field_name("list")
            inner = _join(prefix, _text(path)) if path is not None else prefix
            return _imported_names(group, inner) if group is not None else {}
        case "use_list":
            names: dict[str, str] = {}
            for child in node.named_children:
                names |= _imported_names(child, prefix)
            return names
        case "use_wildcard":
            return {}
        case _:  # chemin simple, ou `self` dans un groupe (il désigne le préfixe)
            full = prefix if node.type == "self" else _join(prefix, _text(node))
            name = full.rsplit("::", 1)[-1]
            return {name: full} if "::" in full else {}


def _strip_generics(path: str) -> str:
    """Retire les paramètres génériques : `SigningKey::<Sha256>::new` → `SigningKey::new`."""
    result = []
    depth = 0
    for char in path:
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
        elif depth == 0:
            result.append(char)
    # Un `::<…>` retiré laisse `::` en double ou en fin de chemin.
    return "::".join(part for part in "".join(result).split("::") if part)


def _module_declaration(node: Node, features: Set[str]) -> _ModuleDeclaration:
    name_node = node.child_by_field_name("name")
    name = _text(name_node) if name_node is not None else ""

    inline = []
    ancestor = node.parent
    while ancestor is not None:
        if ancestor.type == "mod_item" and (ancestor_name := ancestor.child_by_field_name("name")):
            inline.append(_text(ancestor_name))
        ancestor = ancestor.parent

    # Les attributs sont les frères qui précèdent la déclaration (voir `_active_children`).
    unconditional: str | None = None
    conditional: list[tuple[bool | None, str]] = []  # (valeur du prédicat, chemin)
    sibling = node.prev_sibling
    while sibling is not None and sibling.type in _ATTRIBUTES_AND_COMMENTS:
        attribute = next((c for c in sibling.named_children if c.type == "attribute"), None)
        if attribute is not None:
            name_of_attribute = _attribute_name(attribute)
            value = attribute.child_by_field_name("value")
            arguments = attribute.child_by_field_name("arguments")
            if name_of_attribute == "path" and value is not None and value.text is not None:
                unconditional = value.text.decode("utf-8").strip('"')
            elif name_of_attribute == "cfg_attr" and arguments is not None:
                conditional.extend(_conditional_path(arguments, features))
        sibling = sibling.prev_sibling

    inline_path = tuple(reversed(inline))
    if unconditional is not None:
        return _ModuleDeclaration(name, inline_path, (unconditional,), conventional=False)
    # Ordre du fichier (on a lu les attributs à l'envers).
    paths = tuple(path for _, path in reversed(conditional))
    # Si aucun prédicat n'est sûrement vrai, une plateforme peut n'en satisfaire aucun : elle
    # compile alors le module à l'emplacement par convention.
    conventional = not any(predicate is True for predicate, _ in conditional)
    return _ModuleDeclaration(name, inline_path, paths, conventional)


_PATH_ARGUMENT = re.compile(r'^path\s*=\s*"(.*)"$', re.DOTALL)


def _conditional_path(arguments: Node, features: Set[str]) -> list[tuple[bool | None, str]]:
    """`(prédicat, path = "…")` d'un `cfg_attr` : [(valeur, chemin)], vide si sûrement faux.

    `cfg_attr(prédicat, attribut, …)` applique les attributs si le prédicat est vrai.
    """
    raw = arguments.text.decode("utf-8").strip()[1:-1] if arguments.text is not None else ""
    predicate, *attributes = _split_top_level(raw)
    value = evaluate_cfg(predicate, features)
    if value is False:
        return []
    found = []
    for attribute in attributes:
        match = _PATH_ARGUMENT.match(attribute.strip())
        if match:
            found.append((value, match.group(1)))
    return found


def _split_top_level(text: str) -> list[str]:
    """Découpe aux virgules qui ne sont ni entre parenthèses ni dans une chaîne."""
    parts, depth, in_string, start = [], 0, False, 0
    for index, char in enumerate(text):
        if char == '"' and (index == 0 or text[index - 1] != "\\"):
            in_string = not in_string
        elif not in_string and char == "(":
            depth += 1
        elif not in_string and char == ")":
            depth -= 1
        elif not in_string and depth == 0 and char == ",":
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return parts


def _find_active(node: Node, node_types: Set[str], features: Set[str]) -> list[Node]:
    """Les nœuds actifs de type `node_types` sous `node`, dans l'ordre du texte.

    Les `use` et les `mod` peuvent apparaître partout : en tête de fichier, dans un module en
    ligne, dans une fonction.
    """
    found = []
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type in node_types:
            found.append(current)
        # Enfants empilés à l'envers : le premier enfant est dépilé en premier. On descend
        # aussi dans un nœud trouvé : un `mod x { … }` contient d'autres `use` et `mod`.
        stack.extend(reversed(_active_children(current, features)))
    return found


def _active_children(node: Node, features: Set[str]) -> list[Node]:
    """Les enfants de `node` qui sont compilés avec les `features` actives.

    Dans l'arbre de tree-sitter, un attribut extérieur `#[…]` n'est pas un enfant de l'élément
    qu'il décore : c'est un frère placé juste avant (`attribute_item`). On accumule donc les
    attributs rencontrés et on les applique à l'élément suivant. Un attribut intérieur `#![…]`
    (`inner_attribute_item`) s'applique, lui, à tout ce qui le contient.
    """
    children = node.children
    if any(
        child.type == "inner_attribute_item" and not _attribute_allows(child, features)
        for child in children
    ):
        return []

    active = []
    pending: list[Node] = []  # attributs en attente de leur élément
    for child in children:
        if child.type == "attribute_item":
            pending.append(child)
        elif child.type in _COMMENTS:
            continue  # un commentaire entre l'attribut et l'élément ne change rien
        else:
            if child.type in _HOLDS_OWN_ATTRIBUTES:
                pending += [c for c in child.children if c.type == "attribute_item"]
            if all(_attribute_allows(attribute, features) for attribute in pending):
                active.append(child)
            pending = []
    return active


# Éléments dont tree-sitter range les attributs extérieurs *dans* l'élément, comme enfants,
# et non comme frères précédents : `#[cfg(…)] Motif => corps` (bras de `match`) et
# `S { #[cfg(…)] champ: valeur }`. Sans ce cas, la condition ne retirerait que le motif ou le
# nom du champ, et le corps serait lu comme s'il était compilé (faux positifs de ssh-key).
_HOLDS_OWN_ATTRIBUTES = {"match_arm", "field_initializer"}

_COMMENTS = {"line_comment", "block_comment"}
_ATTRIBUTES_AND_COMMENTS = _COMMENTS | {"attribute_item"}


def _attribute_name(attribute: Node) -> str:
    return _text(attribute.named_children[0]) if attribute.named_children else ""


# Attributs de cadres de test qui ne se terminent pas par `test` : chacun se déplie en
# `#[test]` (ou l'équivalent wasm), donc en une fonction compilée seulement pour les tests.
_TEST_FRAMEWORK_ATTRIBUTES = {"rstest", "test_case", "wasm_bindgen_test"}


def _is_test_attribute(name: str) -> bool:
    """Vrai si l'attribut `name` réserve son élément aux tests.

    `#[test]`, et les variantes des cadres de test asynchrones qui se déplient en `#[test]` :
    `#[tokio::test]`, `#[async_std::test]`, `#[test_log::test]`… On les reconnaît à leur
    dernier segment, exactement `test` : `#[my_crate::test_helper]` ne compte pas. Leurs
    arguments (`flavor = "multi_thread"`) ne changent rien.
    """
    return name.rsplit("::", 1)[-1] == "test" or name in _TEST_FRAMEWORK_ATTRIBUTES


def _attribute_allows(item: Node, features: Set[str]) -> bool:
    """Faux si l'attribut désactive sûrement son élément dans une installation par défaut."""
    attribute = next((c for c in item.named_children if c.type == "attribute"), None)
    if attribute is None:
        return True
    name = _attribute_name(attribute)
    arguments = attribute.child_by_field_name("arguments")
    if _is_test_attribute(name):
        return False  # fonction compilée seulement pour les tests
    if name == "cfg" and arguments is not None and arguments.text is not None:
        # `arguments` est le groupe `(…)` entier : on retire les parenthèses extérieures.
        predicate = arguments.text.decode("utf-8").strip()[1:-1]
        return evaluate_cfg(predicate, features) is not False
    return True  # autres attributs (`allow`, `derive`, `cfg_attr`…) : sans effet ici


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
    """Détection N2 sur une crate entière : le code que compile une installation par défaut.

    On procède comme le compilateur, en deux passes :
    1. on part des fichiers racines (`_crate_roots`) et on suit les déclarations `mod x;`
       et les `include!("…")` actifs avec les features par défaut, en notant le chemin de
       module de chaque fichier (`crate::ring_like`) et ce qu'il importe. Un fichier
       qu'aucun module actif ne déclare n'est pas lu : code de test, exemples, modules
       réservés à une feature optionnelle ;
    2. on rend chaque chemin absolu, on le résout à travers les réexports de la crate
       (`crate::ring_like::signature::…` → `ring::signature::…`), puis on cherche ses symboles.

    Chaque racine (bibliothèque, programme, script de construction) est une crate à part :
    `crate::` y désigne sa propre racine.
    """
    manifest = root / "Cargo.toml"
    has_manifest = manifest.is_file()
    features = read_enabled_features(manifest) if has_manifest else set()
    renamed = read_renamed_dependencies(manifest) if has_manifest else {}
    root = root.resolve()
    roots = _crate_roots(root)

    def designated(path: str) -> set[str]:
        return {d.algorithm for d in detect_from_uses([UsePath(path, 0)], kb, None, renamed)}

    detections = []
    seen: set[Path] = set()
    for crate_root in roots:
        files = _module_tree(crate_root, root, set(roots), features, seen)
        exports = _exports(files)
        for file, module, scan in files:
            # `as_posix()` : séparateur `/` même sous Windows, pour un CBOM identique partout.
            location = file.relative_to(root).as_posix()
            paths = [
                UsePath(resolved, use.line)
                for use, scope in scan.uses
                for resolved in _resolve(_absolute(use.path, _in(module, scope)), exports)
            ]
            for path, origin, scope in scan.code_paths:
                current = _in(module, scope)
                # Un chemin complété par un import ne compte que s'il en dit plus que l'import
                # lui-même : `Sha256::new()` n'est qu'un doublon de `use sha2::Sha256;`, déjà
                # détecté, mais `hmac::HMAC_SHA256` ajoute SHA-256 à `use ring::hmac;`.
                known: set[str] = set()
                if origin is not None:
                    for imported in _resolve(_absolute(origin, current), exports):
                        known |= designated(imported)
                paths += [
                    UsePath(resolved, path.line)
                    for resolved in _resolve(_absolute(path.path, current), exports)
                    if not known or designated(resolved) - known
                ]
            detections.extend(detect_from_uses(paths, kb, location, renamed))

    return sorted(detections, key=_sort_key)


def _module_tree(
    crate_root: Path, root: Path, roots: set[Path], features: Set[str], seen: set[Path]
) -> list[tuple[Path, str, _FileScan]]:
    """Première passe : (fichier, chemin de module, analyse) de chaque fichier compilé.

    `seen` est partagé entre les racines : un fichier n'est lu qu'une fois.
    """
    files = []
    # (fichier à lire, son module, fichier « hôte ») : l'hôte situe les `mod x;` du fichier.
    # C'est le fichier lui-même, sauf pour un texte inséré par `include!`, qui se comporte
    # comme s'il était écrit dans le fichier qui l'inclut.
    to_visit = [(crate_root, "crate", crate_root)]
    while to_visit:
        file, module, host = to_visit.pop()
        file = file.resolve()
        # Déjà lu (un `#[path]` peut boucler), ou hors de la crate (`#[path = "../…"]`).
        if file in seen or not file.is_relative_to(root) or not file.is_file():
            continue
        seen.add(file)

        scan = _scan(file.read_bytes(), features)
        files.append((file, module, scan))

        host = host.resolve()
        owns_directory = host in roots or host.name == "mod.rs"
        for declaration in scan.modules:
            child = "::".join([module, *declaration.inline, declaration.name])
            to_visit += [(f, child, f) for f in _module_files(host, owns_directory, declaration)]
        to_visit += [(file.parent / included, module, host) for included in scan.includes]
    return files


@dataclass
class _Exports:
    """Ce qu'un module rend accessible à travers lui : noms importés et jokers, absolus."""

    named: dict[str, str]
    globs: list[str]


def _exports(files: list[tuple[Path, str, _FileScan]]) -> dict[str, _Exports]:
    """Réexports de chaque module de la crate (modules en ligne compris), par chemin de module.

    Approximation : tout import compte, quelle que soit sa visibilité (`pub`, `pub(crate)`
    ou privé, visible des sous-modules).
    """
    exports: dict[str, _Exports] = {}
    for _, module, scan in files:
        for scope, names in scan.imported.items():
            current = _in(module, scope)
            entry = exports.setdefault(current, _Exports({}, []))
            for name, target in names.items():
                entry.named[name] = _absolute(target, current)
        for scope, targets in scan.globs.items():
            current = _in(module, scope)
            entry = exports.setdefault(current, _Exports({}, []))
            entry.globs += [_absolute(target, current) for target in targets]
    return exports


def _in(module: str, scope: Scope) -> str:
    """Chemin du module en ligne `scope` du fichier dont le module est `module`."""
    return "::".join([module, *scope])


def _absolute(path: str, module: str) -> str:
    """Chemin absolu : `self::` et `super::` résolus par rapport à `module` (`crate::a::b`).

    Un chemin qui commence par une crate externe (`ring::…`) ou par `crate::` est déjà absolu.
    """
    segments = path.split("::")
    if segments[0] == "self":
        return "::".join([module, *segments[1:]])
    if segments[0] == "super":
        current = module
        while segments and segments[0] == "super":
            current = current.rsplit("::", 1)[0] if "::" in current else current
            segments = segments[1:]
        return "::".join([current, *segments])
    return path


def _resolve(path: str, exports: dict[str, _Exports]) -> list[str]:
    """Les chemins externes que désigne `path`, à travers les réexports de la crate.

    On cherche le plus long préfixe qui est un module de la crate, puis le segment suivant
    dans ses réexports : nommé (`pub use rsa::pss as sig;`) ou par joker (`use ring::*;`,
    qui peut en donner plusieurs). Un chemin local sans réexport reste tel quel : il ne
    correspond alors à aucun symbole de la base.

    C'est un parcours de graphe : chaque chemin mène à zéro, un ou plusieurs chemins
    suivants. Les jokers se répondent souvent (`pub use a::*;` à la racine, `use super::*;`
    dans `a`) : sans mémoire des chemins déjà visités, chaque joker rouvre toutes les
    branches et le calcul explose.

    Deux garde-fous bornent le reste, car N2 ne connaît pas les éléments locaux (enums,
    structs) qui, en Rust, masquent les jokers : un joker peut alors s'appliquer en boucle
    et allonger le chemin à chaque tour (`…::EitherOrBoth::EitherOrBoth::…`, cas
    d'itertools). Une vraie chaîne de réexports n'allonge un chemin que de quelques
    segments : au-delà de `_MAX_GROWTH`, on abandonne la branche ; au-delà de
    `_MAX_VISITED` chemins, on abandonne la résolution. Ce qui est abandonné reste un chemin
    local, qui ne désigne aucun algorithme : au pire un faux négatif, jamais un faux positif.
    """
    limit = len(path.split("::")) + _MAX_GROWTH
    found: list[str] = []
    seen = {path}
    pending = [path]
    while pending and len(seen) <= _MAX_VISITED:
        current = pending.pop()
        following = _follow(current, exports)
        if following is None:
            found.append(current)
            continue
        # Les cycles (`a` réexporte `b` qui réexporte `a`) s'arrêtent sur un chemin déjà vu.
        new = [p for p in dict.fromkeys(following) if p not in seen and len(p.split("::")) <= limit]
        seen.update(new)
        pending.extend(reversed(new))  # pile : on garde l'ordre des réexports
    return found or [path]


# Garde-fous de `_resolve` : allongement maximal d'un chemin (en segments) et nombre maximal
# de chemins visités. Largement au-dessus de ce que demandent les crates du corpus.
_MAX_GROWTH = 8
_MAX_VISITED = 1_000


def _follow(path: str, exports: dict[str, _Exports]) -> list[str] | None:
    """Les chemins que désigne `path` un réexport plus loin, ou `None` s'il s'arrête là.

    Un chemin s'arrête quand il est externe (`ring::…`) ou qu'aucun réexport ne s'applique.
    """
    segments = path.split("::")
    if segments[0] != "crate":
        return None
    for end in range(len(segments) - 1, 0, -1):
        prefix = "::".join(segments[:end])
        entry = exports.get(prefix)
        if entry is None:
            continue
        name, rest = segments[end], segments[end + 1 :]
        if name in entry.named:
            return ["::".join([entry.named[name], *rest])]
        # Un joker dont la cible est dans le module (`use self::EvalResult::*;`) révèle un
        # élément local, `EvalResult`. En Rust, un élément local masque les jokers : on ne
        # cherche pas ce nom à travers eux. Sinon, le joker s'appliquerait à sa propre cible et
        # le chemin s'allongerait sans fin (`…::EvalResult::EvalResult::…`).
        local = f"{prefix}::{name}"
        if any(glob == local or glob.startswith(f"{local}::") for glob in entry.globs):
            return None
        globs = ["::".join([glob, *segments[end:]]) for glob in entry.globs]
        return globs or None
    return None


def _crate_roots(root: Path) -> list[Path]:
    """Les fichiers racines existants : chemins déclarés dans le manifeste et conventions.

    Simplification : les conventions s'ajoutent toujours aux chemins déclarés, même quand le
    manifeste les désactive (`autobins = false`). `tests/`, `examples/` et `benches/` ne sont
    jamais des racines : ils ne sont pas compilés chez l'utilisateur de la crate. Le script de
    construction (`build.rs`) non plus : il s'exécute à la compilation, sur la machine de qui
    compile, et n'est pas livré dans le programme.
    """
    manifest = root / "Cargo.toml"
    declared = [root / path for path in read_target_paths(manifest)] if manifest.is_file() else []
    conventional = [root / "src" / "lib.rs", root / "src" / "main.rs"]
    conventional += sorted((root / "src" / "bin").glob("*.rs"))
    conventional += sorted((root / "src" / "bin").glob("*/main.rs"))

    roots: list[Path] = []
    for path in declared + conventional:
        resolved = path.resolve()
        if resolved.is_file() and resolved not in roots:
            roots.append(resolved)
    return roots


def _module_files(file: Path, owns_directory: bool, module: _ModuleDeclaration) -> list[Path]:
    """Les fichiers existants qui peuvent contenir le module déclaré par `mod nom;` dans `file`.

    Règle de Rust 2018 : les sous-modules d'une racine ou d'un `mod.rs` sont dans le même
    dossier (`src/lib.rs` → `src/nom.rs`) ; ceux d'un autre fichier, dans un dossier à son nom
    (`src/keys.rs` → `src/keys/nom.rs`). Dans les deux cas, `nom/mod.rs` est l'autre forme
    permise. Un module en ligne (`mod a { mod b; }`) ajoute son nom au chemin.

    `#[path = "…"]` remplace tout cela par un chemin relatif au dossier du fichier ; avec
    `#[cfg_attr(…, path = "…")]`, il peut y avoir un chemin par plateforme.
    Approximation : à l'intérieur d'un module en ligne, on y ajoute le chemin de ce module.
    """
    candidates = [file.parent.joinpath(*module.inline, path) for path in module.paths]
    if module.conventional:
        directory = file.parent if owns_directory else file.parent / file.stem
        directory = directory.joinpath(*module.inline)
        for conventional in (directory / f"{module.name}.rs", directory / module.name / "mod.rs"):
            if conventional.is_file():
                candidates.append(conventional)
                break
    return [candidate for candidate in candidates if candidate.is_file()]


def detect_from_uses(
    uses: Iterable[UsePath],
    kb: KnowledgeBase,
    location: str | None = None,
    renamed: Mapping[str, str] | None = None,
) -> list[Detection]:
    """Détection N2 : les algorithmes désignés par les chemins importés.

    `location` est le fichier d'où viennent les `uses`, recopié dans chaque détection.
    `renamed` donne les dépendances renommées de la crate (alias → paquet), que le code
    importe sous leur alias (voir `manifest.read_renamed_dependencies`).
    Une détection par couple (algorithme, chemin), triées par algorithme puis chemin. Un chemin
    qui ne correspond à aucun symbole connu ne produit rien : un trait générique comme
    `sha2::Digest` ou un joker `rsa::*` ne dit pas quel algorithme est utilisé.

    Confiance = 1 / nombre d'algorithmes désignés par le symbole, comme pour N1 : un symbole
    précis (`Aes256Gcm`) vaut 1, un symbole ambigu (`RsaPrivateKey` : signer ou déchiffrer)
    vaut 0,5. Un symbole qui nomme plusieurs algorithmes à la fois (`HMAC_SHA256`) vaut 1 pour
    chacun.
    """
    # Dans le code Rust, une crate s'appelle par le nom de sa bibliothèque (`Crate.rust_name`).
    # Deux paquets peuvent partager ce nom (`md5` et `md-5` s'importent `md5`) : on garde les
    # deux, et le premier dont un symbole couvre le chemin l'emporte.
    crates_by_rust_name: dict[str, list[Crate]] = {}
    for crate in kb.crates.values():
        crates_by_rust_name.setdefault(crate.rust_name, []).append(crate)
    for alias, package in (renamed or {}).items():
        if package in kb.crates:
            # Comme pour un nom de paquet, un tiret de l'alias devient un souligné dans le code.
            crates_by_rust_name[alias.replace("-", "_")] = [kb.crates[package]]

    detections = []
    for use in uses:
        root, _, relative = use.path.partition("::")
        if not relative:
            continue
        candidates = (_matching_symbol(c, relative) for c in crates_by_rust_name.get(root, []))
        symbol = next((found for found in candidates if found is not None), None)
        if symbol is None:
            continue
        confidence = 1.0 if symbol.together else round(1 / len(symbol.algorithms), 2)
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
