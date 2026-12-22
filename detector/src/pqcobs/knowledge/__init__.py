"""Base de connaissances : quels algorithmes chaque crate implémente, et leur classification.

Les données vivent dans deux fichiers YAML, à côté de ce module :
- `algorithms.yaml` : catalogue des algorithmes. Chacun est classé **une seule fois**.
- `crates.yaml`     : crates → identifiants d'algorithmes du catalogue.

Ce découpage évite de dupliquer les classifications : `ring`, `openssl` et `rsa` citent tous
`rsa-signature`, mais sa classification n'est écrite qu'à un endroit. C'est le principe d'une
table de dimension référencée par une clé étrangère.

Le chargeur valide tout dès la lecture (vocabulaires, champs obligatoires, unicité,
références). Une base incohérente doit échouer bruyamment ici, plutôt que de fausser en silence
les statistiques calculées en aval.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

# --- Vocabulaires contrôlés ------------------------------------------------------------------
# `StrEnum` (Python ≥ 3.11) : chaque membre est aussi une chaîne, donc
# `Classification("quantum-vulnerable")` convertit la valeur lue dans le YAML, et un membre se
# compare ou s'écrit directement comme du texte (utile pour la sortie CBOM).


class Classification(StrEnum):
    """Classification post-quantique d'un algorithme (voir CLAUDE.md)."""

    QUANTUM_VULNERABLE = "quantum-vulnerable"  # cassé par l'algorithme de Shor
    QUANTUM_RESISTANT = "quantum-resistant"  # post-quantique (ML-KEM, ML-DSA…)
    QUANTUM_WEAKENED = "quantum-weakened"  # marge réduite par Grover (AES-128…)
    QUANTUM_SAFE_SYMMETRIC = "quantum-safe-symmetric"  # marge suffisante (AES-256…)
    HYBRID = "hybrid"  # classique + post-quantique (X25519MLKEM768…)
    # Cassé dès aujourd'hui, sans ordinateur quantique (MD5, SHA-1…). Prime sur les autres
    # classes : c'est l'information la plus urgente pour un rapport.
    CLASSICALLY_BROKEN = "classically-broken"


class Primitive(StrEnum):
    """Type de primitive cryptographique.

    Reprend tel quel le vocabulaire `algorithmProperties.primitive` de CycloneDX 1.7, pour que
    la sortie CBOM n'ait aucune traduction à faire. Seule `key-wrap` (nouvelle en 1.7) manque :
    on l'ajoutera quand une crate de la base en aura besoin.
    """

    DRBG = "drbg"  # générateur d'aléa déterministe
    MAC = "mac"  # code d'authentification de message (HMAC…)
    BLOCK_CIPHER = "block-cipher"
    STREAM_CIPHER = "stream-cipher"
    SIGNATURE = "signature"
    HASH = "hash"
    PKE = "pke"  # chiffrement à clé publique (RSA-OAEP…)
    XOF = "xof"  # fonction à sortie extensible (SHAKE…)
    KDF = "kdf"  # dérivation de clé (HKDF, PBKDF2…)
    KEY_AGREE = "key-agree"  # accord de clé (ECDH, X25519…)
    KEM = "kem"  # encapsulation de clé (ML-KEM…)
    AE = "ae"  # chiffrement authentifié (AES-GCM, ChaCha20-Poly1305…)
    COMBINER = "combiner"
    OTHER = "other"
    UNKNOWN = "unknown"


class CrateKind(StrEnum):
    """Nature d'une crate. C'est un fait, pas une confiance.

    Le détecteur N1 en déduira sa confiance : dépendre d'une crate `dedicated` dit presque
    sûrement quel algorithme est utilisé, dépendre d'un `toolkit` beaucoup moins.
    """

    DEDICATED = "dedicated"  # un algorithme ou une famille (rsa, p256, ml-kem…)
    TOOLKIT = "toolkit"  # une boîte à outils généraliste (ring, openssl, aws-lc-rs…)


# --- Modèles ---------------------------------------------------------------------------------
# `frozen=True` rend les instances immuables : une analyse ne peut pas modifier la base de
# connaissances par accident. Les instances deviennent aussi hachables (utilisables dans un set).


@dataclass(frozen=True)
class Algorithm:
    """Une variante d'algorithme. On découpe tant que la classification ou la primitive change."""

    id: str
    name: str
    family: str  # regroupe les variantes : AES-128-GCM et AES-256-GCM → « AES »
    primitive: Primitive
    classification: Classification
    standard: str | None = None  # référence normative facultative (« FIPS 203 »…)
    # Hybrides seulement : les échanges de clé combinés (`x25519`, `ml-kem`), sans la fonction
    # qui combine les secrets. Deux hybrides de constructions différentes (TLS, SSH) restent
    # deux algorithmes, mais leurs composantes permettent de les regrouper.
    components: tuple[str, ...] = ()


@dataclass(frozen=True)
class Symbol:
    """Un chemin du code d'une crate et les algorithmes qu'il désigne (détection N2).

    `pattern` est relatif à la racine de la crate (`pkcs1v15::SigningKey` pour la crate `rsa`)
    et peut contenir le joker `*` (`signature::ECDSA_*`). Il couvre aussi tout ce qui est
    rangé dessous : `pkcs1v15` couvre `pkcs1v15::SigningKey`.
    """

    pattern: str
    algorithms: tuple[str, ...]
    # Plusieurs algorithmes : tous à la fois (`HMAC_SHA256` : HMAC et SHA-256), ou l'un d'eux
    # sans savoir lequel (`RsaPrivateKey` : signer ou déchiffrer) ?
    together: bool = False


@dataclass(frozen=True)
class Crate:
    """Une crate et les algorithmes qu'elle implémente (identifiants du catalogue)."""

    name: str
    kind: CrateKind
    algorithms: tuple[str, ...]
    # Tuple plutôt que dictionnaire : un dictionnaire n'est pas hachable, ce qui casserait
    # l'immuabilité de `frozen=True`. L'ordre du fichier est conservé.
    symbols: tuple[Symbol, ...] = ()
    # Nom de la bibliothèque quand le paquet en déclare un autre (`[lib] name`) : le paquet
    # `md-5` s'importe sous le nom `md5`. `None` : nom par défaut (voir `rust_name`).
    lib: str | None = None
    # Algorithmes que la crate ne compile qu'avec une de ses features : paires (algorithme,
    # feature), dans l'ordre du fichier (`p256` : ECDH exige la feature `ecdh`). Un algorithme
    # absent est toujours compilé. Paires plutôt que dictionnaire, pour la même raison que
    # `symbols`.
    features: tuple[tuple[str, str], ...] = ()

    def feature_of(self, algorithm: str) -> str | None:
        """La feature de la crate qui compile `algorithm`, ou `None` s'il est toujours compilé."""
        return dict(self.features).get(algorithm)

    @property
    def rust_name(self) -> str:
        """Le nom sous lequel le code Rust importe la crate (`use md5::Md5`).

        Par défaut, le nom du paquet avec des soulignés à la place des tirets : un identifiant
        Rust ne peut pas contenir de tiret (`aes-gcm` → `aes_gcm`).
        """
        return self.lib or self.name.replace("-", "_")


@dataclass(frozen=True)
class KnowledgeBase:
    """La base de connaissances chargée et validée."""

    algorithms: dict[str, Algorithm]  # indexés par `id`
    crates: dict[str, Crate]  # indexées par `name`


class KnowledgeError(ValueError):
    """La base de connaissances est invalide. Le message désigne l'entrée fautive."""


# --- Chargement ------------------------------------------------------------------------------


# Les fichiers YAML sont rangés à côté de ce module : hatchling les embarque dans le paquet
# (il inclut tous les fichiers du dossier du paquet, pas seulement le code Python).
PACKAGED_KNOWLEDGE_DIR = Path(__file__).parent


def load_knowledge(directory: Path = PACKAGED_KNOWLEDGE_DIR) -> KnowledgeBase:
    """Charge et valide la base de connaissances contenue dans `directory`.

    Sans argument, charge la base livrée avec le paquet.
    """
    algorithms: dict[str, Algorithm] = {}
    for entry in _read_entries(directory / "algorithms.yaml"):
        algorithm = _parse_algorithm(entry)
        if algorithm.id in algorithms:
            raise KnowledgeError(f"algorithme en double : {algorithm.id!r}")
        algorithms[algorithm.id] = algorithm
    # Après le chargement complet : une composante peut être définie plus bas dans le fichier.
    for algorithm in algorithms.values():
        _check_components(algorithm, algorithms)

    crates: dict[str, Crate] = {}
    for entry in _read_entries(directory / "crates.yaml"):
        crate = _parse_crate(entry)
        if crate.name in crates:
            raise KnowledgeError(f"crate en double : {crate.name!r}")
        # Intégrité référentielle : chaque algorithme cité doit exister dans le catalogue.
        for algorithm_id in crate.algorithms:
            if algorithm_id not in algorithms:
                raise KnowledgeError(
                    f"crate {crate.name!r} : algorithme inconnu {algorithm_id!r} "
                    "(absent de algorithms.yaml)"
                )
        crates[crate.name] = crate

    return KnowledgeBase(algorithms=algorithms, crates=crates)


def _read_entries(path: Path) -> list[dict[str, Any]]:
    """Lit un fichier YAML qui doit contenir une liste d'entrées (dictionnaires)."""
    # `safe_load` et jamais `load` : `yaml.load` sait construire des objets Python arbitraires
    # décrits dans le fichier, ce qui permet d'exécuter du code. `safe_load` se limite aux
    # types de base (listes, dictionnaires, chaînes, nombres…).
    with path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, list) or not all(isinstance(entry, dict) for entry in data):
        raise KnowledgeError(f"{path.name} : le fichier doit être une liste d'entrées")
    return data


def _parse_algorithm(entry: dict[str, Any]) -> Algorithm:
    algorithm_id = _require_str(entry, "id", context="algorithme")
    context = f"algorithme {algorithm_id!r}"
    return Algorithm(
        id=algorithm_id,
        name=_require_str(entry, "name", context=context),
        family=_require_str(entry, "family", context=context),
        primitive=_parse_enum(Primitive, entry, "primitive", context=context),
        classification=_parse_enum(Classification, entry, "classification", context=context),
        standard=_optional_str(entry, "standard", context=context),
        components=_parse_components(entry.get("components"), context=context),
    )


def _parse_components(raw: Any, *, context: str) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise KnowledgeError(f"{context} : `components` doit être une liste d'identifiants")
    return tuple(raw)


def _check_components(algorithm: Algorithm, algorithms: dict[str, Algorithm]) -> None:
    """Un hybride combine au moins un algorithme classique et un algorithme post-quantique.

    C'est sa définition : si ses composantes ne mêlent pas les deux, sa classification est
    fausse. À l'inverse, seuls les hybrides ont des composantes.
    """
    context = f"algorithme {algorithm.id!r}"
    if algorithm.classification is not Classification.HYBRID:
        if algorithm.components:
            raise KnowledgeError(f"{context} : les `components` sont réservées aux hybrides")
        return
    if len(algorithm.components) < 2:
        raise KnowledgeError(f"{context} : un hybride déclare au moins deux composantes")
    for component in algorithm.components:
        if component not in algorithms:
            raise KnowledgeError(
                f"{context} : composante inconnue {component!r} (absente de algorithms.yaml)"
            )
    classes = {algorithms[component].classification for component in algorithm.components}
    for required in (Classification.QUANTUM_RESISTANT, Classification.QUANTUM_VULNERABLE):
        if required not in classes:
            raise KnowledgeError(f"{context} : aucune composante {required.value}")


def _parse_crate(entry: dict[str, Any]) -> Crate:
    name = _require_str(entry, "name", context="crate")
    context = f"crate {name!r}"

    algorithm_ids = _parse_id_list(entry.get("algorithms"), context=f"{context}, `algorithms`")
    return Crate(
        name=name,
        kind=_parse_enum(CrateKind, entry, "kind", context=context),
        algorithms=algorithm_ids,
        symbols=_parse_symbols(entry.get("symbols", {}), algorithm_ids, context=context),
        lib=_optional_str(entry, "lib", context=context),
        features=_parse_features(entry.get("features", {}), algorithm_ids, context=context),
    )


def _parse_features(
    raw: Any, crate_algorithms: tuple[str, ...], *, context: str
) -> tuple[tuple[str, str], ...]:
    """algorithme → feature, chaque algorithme devant être fourni par la crate."""
    if not isinstance(raw, dict) or not all(
        isinstance(feature, str) and feature for feature in raw.values()
    ):
        raise KnowledgeError(f"{context} : `features` doit associer des algorithmes à une feature")
    for algorithm_id in raw:
        if algorithm_id not in crate_algorithms:
            raise KnowledgeError(
                f"{context}, `features` : algorithme {algorithm_id!r} absent des `algorithms` "
                "de la crate"
            )
    return tuple((str(algorithm_id), feature) for algorithm_id, feature in raw.items())


def _parse_symbols(
    raw: Any, crate_algorithms: tuple[str, ...], *, context: str
) -> tuple[Symbol, ...]:
    if not isinstance(raw, dict):
        raise KnowledgeError(f"{context} : `symbols` doit associer des chemins à des algorithmes")

    symbols = []
    for pattern, raw_ids in raw.items():
        symbol_context = f"{context}, symbole {pattern!r}"
        # Une liste veut dire « l'un de ces algorithmes », `{all: […]}` « tous à la fois ».
        together = isinstance(raw_ids, dict) and set(raw_ids) == {"all"}
        algorithm_ids = _parse_id_list(
            raw_ids["all"] if together else raw_ids, context=symbol_context
        )
        # Un symbole ne désigne qu'un algorithme que sa crate fournit : N2 affine N1 sans le
        # contredire. Comme `algorithms` est lui-même vérifié contre le catalogue, cette règle
        # garantit aussi que le symbole ne cite que des algorithmes existants.
        for algorithm_id in algorithm_ids:
            if algorithm_id not in crate_algorithms:
                raise KnowledgeError(
                    f"{symbol_context} : algorithme {algorithm_id!r} absent des `algorithms` "
                    "de la crate"
                )
        symbols.append(Symbol(str(pattern), algorithm_ids, together))
    return tuple(symbols)


def _parse_id_list(raw: Any, *, context: str) -> tuple[str, ...]:
    """Une liste non vide d'identifiants d'algorithmes."""
    if not isinstance(raw, list) or not raw:
        raise KnowledgeError(f"{context} : il faut une liste non vide d'algorithmes")
    if not all(isinstance(algorithm_id, str) for algorithm_id in raw):
        raise KnowledgeError(f"{context} : la liste ne doit contenir que des identifiants")
    return tuple(raw)


def _require_str(entry: dict[str, Any], field: str, *, context: str) -> str:
    # On vérifie le type, pas seulement la présence : YAML convertit certaines valeurs non
    # entre guillemets (`standard: 203` devient un entier, `name: no` un booléen).
    value = entry.get(field)
    if not isinstance(value, str) or not value:
        raise KnowledgeError(f"{context} : champ `{field}` manquant ou non textuel")
    return value


def _optional_str(entry: dict[str, Any], field: str, *, context: str) -> str | None:
    if field not in entry:
        return None
    return _require_str(entry, field, context=context)


def _parse_enum[E: StrEnum](enum: type[E], entry: dict[str, Any], field: str, *, context: str) -> E:
    # Syntaxe `[E: StrEnum]` (Python ≥ 3.12) : fonction générique. Elle renvoie un membre du
    # type d'enum qu'on lui passe, et le vérificateur de types le sait.
    value = _require_str(entry, field, context=context)
    try:
        return enum(value)
    except ValueError:
        allowed = ", ".join(member.value for member in enum)
        raise KnowledgeError(
            f"{context} : `{field}` invalide {value!r} (valeurs permises : {allowed})"
        ) from None
