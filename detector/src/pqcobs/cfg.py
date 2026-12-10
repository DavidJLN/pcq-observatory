"""Évaluation des prédicats `cfg` de Rust, pour savoir quel code est compilé (niveau N2).

En Rust, `#[cfg(prédicat)]` devant un élément (fonction, `use`, module…) ne le compile que si
le prédicat est vrai. Le prédicat est une petite expression :
- une option simple : `test`, `unix`, `docsrs` ;
- une option clé-valeur : `feature = "std"`, `target_os = "linux"` ;
- une combinaison : `all(…)`, `any(…)`, `not(…)`.

On l'évalue pour une installation **par défaut** de la crate, avec trois valeurs possibles :
`True`, `False` ou `None` (inconnu, quand la réponse dépend de la machine). Le code n'est
écarté que si le prédicat est **sûrement faux** : dans le doute, on le garde, comme on garde
les dépendances propres à une plateforme (`manifest.py`).
"""

import re
from collections.abc import Set

# Options simples qui dépendent de la plateforme ou du profil de compilation : inconnues.
# Les autres options simples (`test`, `docsrs`, `fuzzing`, `loom`…) sont fausses : ce sont des
# drapeaux qu'on passe à la main au compilateur, absents d'une installation normale.
_PLATFORM_OPTIONS = {"unix", "windows", "debug_assertions", "proc_macro", "panic"}

# Découpage en jetons : chaîne entre guillemets, identifiant, ou ponctuation.
_TOKEN = re.compile(r'\s*(?:"((?:[^"\\]|\\.)*)"|([A-Za-z_][A-Za-z0-9_]*)|([(),=]))')


class _ParseError(ValueError):
    pass


def evaluate_cfg(predicate: str, features: Set[str]) -> bool | None:
    """Valeur de `predicate` (le contenu de `cfg(…)`) avec les `features` actives.

    Renvoie `None` si la valeur dépend de la machine, ou si le prédicat est illisible.
    """
    try:
        tokens = _tokenize(predicate)
        parser = _Parser(tokens, features)
        value = parser.predicate()
        if parser.position != len(tokens):
            raise _ParseError("texte en trop après le prédicat")
        return value
    except _ParseError:
        return None


def _tokenize(text: str) -> list[tuple[str, str]]:
    """Liste de (genre, texte) : genre `str` (chaîne), `ident` ou la ponctuation elle-même."""
    tokens = []
    position = 0
    text = text.rstrip()
    while position < len(text):
        match = _TOKEN.match(text, position)
        if match is None:
            raise _ParseError(f"caractère inattendu en position {position}")
        string, ident, punct = match.groups()
        if string is not None:
            tokens.append(("str", string))
        elif ident is not None:
            tokens.append(("ident", ident))
        else:
            tokens.append((punct, punct))
        position = match.end()
    return tokens


class _Parser:
    """Analyse descendante récursive : une méthode par règle de la grammaire.

        prédicat := IDENT
                  | IDENT "=" CHAÎNE
                  | ("all" | "any" | "not") "(" [prédicat ("," prédicat)* [","]] ")"

    Chaque règle consomme ses jetons et renvoie directement la valeur évaluée.
    """

    def __init__(self, tokens: list[tuple[str, str]], features: Set[str]) -> None:
        self.tokens = tokens
        self.position = 0
        self.features = features

    def predicate(self) -> bool | None:
        name = self._expect("ident")
        if self._peek() == "(" and name in ("all", "any", "not"):
            arguments = self._arguments()
            if name == "not":
                if len(arguments) != 1:
                    raise _ParseError("not() attend un seul prédicat")
                return None if arguments[0] is None else not arguments[0]
            return _all(arguments) if name == "all" else _any(arguments)
        if self._peek() == "=":
            self.position += 1
            value = self._expect("str")
            if name == "feature":
                return value in self.features
            return None  # target_os, target_arch, target_pointer_width… : selon la machine
        return None if name in _PLATFORM_OPTIONS else False

    def _arguments(self) -> list[bool | None]:
        self._expect("(")
        arguments = []
        while self._peek() != ")":
            arguments.append(self.predicate())
            if self._peek() == ",":
                self.position += 1
            elif self._peek() != ")":
                raise _ParseError("« , » ou « ) » attendu")
        self._expect(")")
        return arguments

    def _peek(self) -> str | None:
        return self.tokens[self.position][0] if self.position < len(self.tokens) else None

    def _expect(self, kind: str) -> str:
        if self._peek() != kind:
            raise _ParseError(f"{kind} attendu")
        text = self.tokens[self.position][1]
        self.position += 1
        return text


def _all(values: list[bool | None]) -> bool | None:
    """Et logique à trois valeurs : un seul faux suffit ; sinon, un inconnu rend inconnu."""
    if False in values:
        return False
    return None if None in values else True


def _any(values: list[bool | None]) -> bool | None:
    """Ou logique à trois valeurs : un seul vrai suffit ; sinon, un inconnu rend inconnu."""
    if True in values:
        return True
    return None if None in values else False
