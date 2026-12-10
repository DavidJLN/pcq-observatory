# pqc-observatory

> Observatoire de la préparation post-quantique de l'écosystème open source.

**Statut : en construction (phase 1 : le détecteur).**

La migration vers la cryptographie post-quantique commence par un **inventaire** : savoir quels
algorithmes sont utilisés, où, et lesquels seront cassés par un ordinateur quantique (RSA, ECDSA,
ECDH…). Ce projet automatise cet inventaire pour l'écosystème Rust (crates.io), en produisant pour
chaque projet un **CBOM** (Cryptographic Bill of Materials) au format standard CycloneDX, puis en
agrégeant les résultats pour suivre l'évolution de l'écosystème dans le temps.

## Contexte

### La menace quantique

La cryptographie à clé publique actuelle repose sur deux problèmes mathématiques difficiles :
factoriser de grands nombres (RSA) et calculer des logarithmes discrets (Diffie-Hellman, courbes
elliptiques : ECDSA, ECDH, Ed25519, X25519). Un ordinateur quantique suffisamment grand les
résoudrait en temps raisonnable grâce à l'**algorithme de Shor** (1994) : ces algorithmes seront
alors cassés, quelle que soit la taille de clé.

La cryptographie symétrique (AES, ChaCha20) et les fonctions de hachage (SHA-2, SHA-3) sont
moins touchées : l'**algorithme de Grover** ne fait que diviser grossièrement par deux leur
sécurité. AES-256 garde ainsi une marge confortable, AES-128 devient juste.

Un tel ordinateur n'existe pas encore, mais la menace est déjà concrète : un attaquant peut
**enregistrer aujourd'hui** des échanges chiffrés pour les **déchiffrer plus tard** (*harvest
now, decrypt later*). Toute donnée qui doit rester confidentielle plusieurs années est donc
exposée dès maintenant.

### La réponse : de nouveaux standards et une migration

Le NIST (l'organisme américain de normalisation) a publié en août 2024 les premiers standards
post-quantiques, fondés sur des problèmes que l'ordinateur quantique ne sait pas résoudre
efficacement :

- **ML-KEM** (FIPS 203, ex-Kyber) : échange de clé ;
- **ML-DSA** (FIPS 204, ex-Dilithium) et **SLH-DSA** (FIPS 205, ex-SPHINCS+) : signature.

HQC a été retenu en 2025 comme second mécanisme d'échange de clé, de conception différente.
Les autorités (NIST, ANSSI en France, Union européenne) fixent des calendriers de migration à
l'horizon 2030-2035 et recommandent souvent, pendant la transition, des schémas **hybrides**
qui combinent un algorithme classique et un algorithme post-quantique (X25519MLKEM768 dans
TLS, par exemple).

### Le problème : on ne migre que ce qu'on connaît

Toute migration commence par un **inventaire cryptographique** : quels algorithmes sont
utilisés, où, avec quels paramètres. Le format **CBOM** (*Cryptographic Bill of Materials*),
ajouté à CycloneDX en 2024, standardise cet inventaire. Mais le dresser à la main est long, et
la cryptographie se cache souvent dans les dépendances.

### Ce que fait ce projet

pqc-observatory automatise cet inventaire pour l'écosystème Rust, choisi parce que
crates.io publie ses métadonnées et son graphe de dépendances, et parce que Rust est très
utilisé pour l'infrastructure et la cryptographie. Pour chaque crate, le détecteur produit un
CBOM ; agrégés, ces CBOM répondent à la question : **quelle part de l'écosystème est prête
pour le post-quantique, et comment cela évolue-t-il ?**

Le risque principal d'un tel outil est le **faux positif** : annoncer de la cryptographie là où
il n'y en a pas fausse toutes les statistiques. D'où un principe : chaque détection porte son
niveau et une confiance, et la précision est mesurée et publiée sur un corpus étiqueté à la
main.

## Avancement

| Phase | Contenu | État |
|---|---|---|
| 0 | Cadrage : base de connaissances, schéma CBOM, corpus de test | terminé |
| 1 | Détecteur N1 + N2 + sortie CBOM + CLI | **en cours** |
| 2 | Pipeline : scan de ~2 000 crates de crates.io | à faire |
| 3 | Entrepôt de données et historique | à faire |
| 4 | Tableau de bord, GitHub Action, publication PyPI | à faire |
| 5 | Premier rapport « État de crates.io » | à faire |

Ce que le détecteur sait déjà faire :

- **base de connaissances** : 37 crates, 71 algorithmes, chacun classé (`quantum-vulnerable`,
  `quantum-resistant`, `quantum-weakened`, `quantum-safe-symmetric`, `hybrid`,
  `classically-broken`) ;
- **N1, manifeste** : lit `Cargo.toml` (features par défaut, dépendances optionnelles,
  renommées, propres à une plateforme) et `Cargo.lock` (versions exactes), et en déduit les
  algorithmes possibles ; une crate présente dans la base (`ml-kem`…) implémente les siens ;
- **N2, code source** : analyse le code Rust avec tree-sitter (`use` et chemins écrits
  directement, comme `md5::Md5::new()`) et relie les symboles aux algorithmes, avec fichier
  et ligne. Comme le compilateur, il ne lit que le code d'une installation par défaut
  (modules atteints depuis `src/lib.rs`, code de test et features optionnelles `#[cfg(…)]`
  exclus, `include!("…")` suivi) et résout les chemins à travers les imports et les
  réexports de la crate (`use crate::backend::signature;` quand `backend` réexporte
  `ring`) ;
- **CBOM** : assemble les détections en un document CycloneDX 1.7 valide et reproductible
  (même code analysé, même document, octet pour octet) ;
- **CLI** : `pqcobs scan <dossier>` écrit le CBOM d'une crate ;
- **mesure de la précision** : sur un corpus de crates étiquetées à la main, avec les chiffres
  publiés dans [`detector/tests/corpus/RESULTS.md`](detector/tests/corpus/RESULTS.md).

Mesure actuelle sur le corpus (51 crates) : précision 0,36 et rappel 0,97 pour N1,
précision 0,93 et rappel 0,73 pour N2, avec leurs intervalles de confiance dans
[`RESULTS.md`](detector/tests/corpus/RESULTS.md). Ces chiffres sont optimistes : le
détecteur a été corrigé à partir d'une partie de ces crates. Pour une estimation honnête,
des lots sont tirés au hasard et mesurés **avant** toute correction : parmi les 2 000 crates
les plus téléchargées (10 crates sur 10 sans faux positif), et parmi celles qui dépendent
d'une crate de la base (N2 : précision 0,57, rappel 0,80, sur 10 crates).

Reste à faire en phase 1 : l'agrandissement du corpus.
Les algorithmes recodés à la main, sans bibliothèque, échappent par nature à N1 et N2.

## Composants

| Dossier | Rôle |
|---|---|
| `detector/` | Bibliothèque + CLI Python : analyse un projet, produit son CBOM |
| `pipeline/` | Ingestion et scan continu de crates.io (Dagster) |
| `warehouse/` | Modélisation des résultats (dbt + DuckDB) |
| `dashboard/` | Tableau de bord public (site statique) |
| `action/` | GitHub Action : le CBOM de votre dépôt à chaque push |
| `reports/` | Rapports publiés |

## Démarrage rapide

Python 3.12 ou plus récent est requis.

macOS (zsh) : le Python livré avec le système est trop ancien, on installe 3.12 avec Homebrew.

```zsh
brew install python@3.12
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./detector[dev]"
pytest detector
```

Windows (PowerShell) :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e "./detector[dev]"
pytest detector
```

## Produire un CBOM

Une fois le paquet installé (voir ci-dessus), la commande `pqcobs` analyse le dossier d'une
crate, celui qui contient son `Cargo.toml` :

```sh
pqcobs scan detector/tests/fixtures/demo-signer                 # CBOM sur la sortie standard
pqcobs scan chemin/vers/ma-crate -o ma-crate.cbom.json          # CBOM dans un fichier
pqcobs --help
```

Chaque algorithme trouvé y apparaît avec sa classification post-quantique, la façon dont il a
été détecté (dépendance, code source) et une confiance entre 0 et 1.

## Lexique

### Cryptographie

| Terme | Définition |
|---|---|
| **AEAD** | *Authenticated Encryption with Associated Data* : chiffrement qui garantit aussi l'intégrité (AES-GCM, ChaCha20-Poly1305). |
| **Algorithme de Grover** | Algorithme quantique de recherche : divise grossièrement par deux la sécurité de la cryptographie symétrique et du hachage. |
| **Algorithme de Shor** | Algorithme quantique qui factorise et calcule des logarithmes discrets efficacement : il casse RSA, DH et les courbes elliptiques. |
| **Asymétrique (à clé publique)** | Cryptographie à paire de clés publique/privée : signature, échange de clé, chiffrement (RSA, ECDSA, ML-KEM…). |
| **Échange de clé / KEM** | Mécanisme par lequel deux parties obtiennent un secret commun (ECDH, X25519, ML-KEM). Un KEM (*Key Encapsulation Mechanism*) en est la forme standardisée post-quantique. |
| **FIPS 203 / 204 / 205** | Standards post-quantiques du NIST (août 2024) : ML-KEM, ML-DSA, SLH-DSA. |
| **Hachage** | Fonction qui produit une empreinte de taille fixe (SHA-256, SHA-3). |
| **Harvest now, decrypt later** | Enregistrer aujourd'hui des données chiffrées pour les déchiffrer quand un ordinateur quantique existera. |
| **Hybride** | Combinaison d'un algorithme classique et d'un post-quantique (X25519MLKEM768) : sûr tant que l'un des deux tient. |
| **KDF** | *Key Derivation Function* : dérive des clés d'un secret ou d'un mot de passe (HKDF, PBKDF2, scrypt, Argon2). |
| **MAC** | *Message Authentication Code* : prouve l'intégrité et l'origine d'un message avec une clé partagée (HMAC, CMAC). |
| **Post-quantique (PQC)** | Cryptographie classique, exécutée sur des ordinateurs ordinaires, mais résistante aux attaques quantiques connues. |
| **Signature** | Preuve, vérifiable avec la clé publique, qu'un message vient du détenteur de la clé privée (RSA, ECDSA, Ed25519, ML-DSA). |
| **Symétrique** | Cryptographie à clé secrète partagée : chiffrement (AES, ChaCha20) et MAC. |

### Inventaire et formats

| Terme | Définition |
|---|---|
| **CBOM** | *Cryptographic Bill of Materials* : inventaire des algorithmes, clés et protocoles cryptographiques d'un logiciel. |
| **CycloneDX** | Standard OWASP de nomenclatures logicielles (SBOM) ; il décrit aussi les actifs cryptographiques (CBOM) depuis la version 1.6. |
| **purl** | *Package URL* : identifiant normalisé d'un paquet (`pkg:cargo/rsa@0.9.8`). |
| **SBOM** | *Software Bill of Materials* : liste des composants (dépendances) d'un logiciel. |

### Rust

| Terme | Définition |
|---|---|
| **Cargo.lock** | Fichier qui fige la version exacte de chaque dépendance. |
| **Cargo.toml** | Manifeste d'une crate : nom, version, dépendances, features. |
| **`#[cfg(…)]`** | Attribut de compilation conditionnelle : le code n'est compilé que si la condition (feature, plateforme, test…) est vraie. |
| **Crate** | Paquet Rust (bibliothèque ou programme). |
| **crates.io** | Registre public des crates Rust. |
| **Feature** | Option de compilation d'une crate, qui active du code ou des dépendances optionnelles. |
| **Réexport** | `pub use autre_crate::…;` : un module rend accessible sous son propre nom un élément venu d'ailleurs. |
| **`use`** | Déclaration qui importe un élément (`use rsa::pss::SigningKey;`). |

### Détection et mesure

| Terme | Définition |
|---|---|
| **Base de connaissances** | Fichiers YAML qui relient crates et symboles aux algorithmes, et classent chaque algorithme. |
| **Confiance** | Nombre entre 0 et 1 attaché à une détection : 1 si un seul algorithme est possible, 1/n s'il y en a n. |
| **Corpus étiqueté** | Crates dont les algorithmes réellement utilisés ont été relevés à la main, pour mesurer le détecteur. |
| **Faux négatif** | Algorithme utilisé mais non détecté. |
| **Faux positif** | Algorithme détecté mais non utilisé. |
| **N1 / N2 / N3** | Niveaux de détection : manifeste (dépendances), code source, propagation transitive par le graphe de dépendances. |
| **Précision** | Part des détections qui sont justes : VP / (VP + FP). |
| **Rappel** | Part des algorithmes utilisés qui sont détectés : VP / (VP + FN). |
| **Toolkit** | Bibliothèque qui fournit de nombreux algorithmes (`ring`, `openssl`) : en dépendre en dit peu sur ceux qui servent. |
| **tree-sitter** | Analyseur syntaxique qui transforme le code source en arbre, interrogeable sans compiler. |

## Licence

À définir (MIT ou Apache-2.0, comme l'écosystème Rust).
