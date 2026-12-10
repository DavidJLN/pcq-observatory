"""Tests de l'évaluation des prédicats `cfg` de Rust (niveau N2).

`#[cfg(prédicat)]` compile l'élément qui suit seulement si le prédicat est vrai. On évalue le
prédicat pour une installation par défaut de la crate, avec une logique à trois valeurs :
- vrai ou faux quand on sait : `feature = "x"` (d'après les features actives), `test` (faux :
  le code de test n'est pas livré) ;
- **inconnu** (`None`) quand ça dépend de la machine : `unix`, `target_os = "linux"`… Le code
  est alors gardé, comme on garde les dépendances propres à une plateforme : il est compilé
  sur au moins une plateforme.
"""

import pytest

from pqcobs.cfg import evaluate_cfg

FEATURES = {"default", "std"}


@pytest.mark.parametrize(
    ("predicate", "expected"),
    [
        ('feature = "std"', True),
        ('feature = "ssh"', False),
        ("test", False),
        # Drapeaux passés à la main au compilateur (`--cfg docsrs`) : absents d'une
        # installation normale.
        ("docsrs", False),
        ("fuzzing", False),
        # Dépend de la plateforme ou du profil de compilation : inconnu.
        ("unix", None),
        ("windows", None),
        ("debug_assertions", None),
        ('target_os = "linux"', None),
        ('target_arch = "x86_64"', None),
    ],
)
def test_simple_predicates(predicate: str, expected: bool | None) -> None:
    assert evaluate_cfg(predicate, FEATURES) is expected


@pytest.mark.parametrize(
    ("predicate", "expected"),
    [
        ("not(test)", True),
        ("not(unix)", None),
        ('all(feature = "std", not(test))', True),
        ('all(feature = "std", feature = "ssh")', False),
        ('all(feature = "ssh", unix)', False),  # un seul faux suffit
        ('all(feature = "std", unix)', None),
        ('any(feature = "ssh", test)', False),
        ('any(feature = "ssh", feature = "std")', True),
        ('any(feature = "std", unix)', True),  # un seul vrai suffit
        ('any(feature = "ssh", unix)', None),
        ("all()", True),  # conventions de Rust pour les listes vides
        ("any()", False),
        ('all(feature = "std", any(test, not(feature = "ssh")))', True),
    ],
)
def test_combinators(predicate: str, expected: bool | None) -> None:
    assert evaluate_cfg(predicate, FEATURES) is expected


def test_tolerates_spaces_newlines_and_trailing_comma() -> None:
    assert evaluate_cfg('all(\n    feature = "std",\n    not(test),\n)', FEATURES) is True


def test_unreadable_predicate_is_unknown() -> None:
    # Dans le doute, on garde le code : mieux vaut une détection à vérifier qu'un oubli muet.
    assert evaluate_cfg('all(feature = "std"', FEATURES) is None
    assert evaluate_cfg("", FEATURES) is None
