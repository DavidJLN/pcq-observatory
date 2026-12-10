# Corpus étiqueté à la main

C'est la **vérité terrain** du projet. Pour chaque crate du corpus, un humain a lu le code et noté
les algorithmes réellement utilisés. Les détections automatiques (N1, N2…) sont comparées à ces
étiquettes pour calculer **précision** et **rappel** par niveau :

- précision = détections correctes / détections faites (« quand l'outil dit RSA, a-t-il raison ? ») ;
- rappel = détections correctes / algorithmes réellement utilisés (« l'outil rate-t-il des choses ? »).

Le risque principal du projet est le faux positif : la précision est le chiffre à surveiller.

## Un fichier par crate

Nom du fichier : `<crate>-<version>.yaml`, par exemple `jsonwebtoken-10.2.0.yaml`.

```yaml
crate: jsonwebtoken
version: 10.2.0              # version exacte étiquetée (une seule version par crate)
checksum: 3c5…               # SHA-256 de l'archive .crate, tel que publié dans l'index crates.io
category: crypto-user        # voir ci-dessous
labeled_on: 2026-12-09       # date de l'étiquetage

used:                        # algorithmes réellement utilisés (identifiants de algorithms.yaml)
  - algorithm: rsa-signature
    evidence: src/crypto/rust_crypto/rsa.rs:42 — rsa::pkcs1v15::SigningKey

uncertain:                   # facultatif : cas indécidables, exclus du calcul
  - algorithm: sha-512
    reason: "générique sur `D: Digest`, le choix revient à l'appelant"

notes: >                     # facultatif : tout ce qui aidera à relire l'étiquette plus tard
  …
```

### Catégories

Le corpus doit rester équilibré entre quatre catégories :

| Catégorie | Sens | Ce qu'elle teste |
|---|---|---|
| `crypto-library` | implémente elle-même de la cryptographie (`rsa`, `ml-kem`…) | le cas facile |
| `crypto-user` | utilise la cryptographie d'autres crates (TLS, JWT…) | le cas courant |
| `false-positive-trap` | dépend de crates de crypto qu'elle n'utilise pas (ou pas toutes) | la précision |
| `no-crypto` | aucune cryptographie | la précision, cas extrême |

## Règles d'étiquetage

Piège YAML : une valeur qui contient `: ` (deux-points puis espace) doit être entre guillemets.

Ces règles définissent ce que « utiliser un algorithme » veut dire. Elles s'appliquent à toutes les
étiquettes, sans exception : changer une règle impose de relire tout le corpus.

1. **Version figée.** On étiquette une version précise. Le `checksum` garantit que l'outil analysera
   plus tard exactement les mêmes octets que ceux qu'on a lus.
2. **Features par défaut.** Seul compte le code compilé avec les features par défaut de la crate.
   Un algorithme derrière une feature optionnelle n'est pas « utilisé » (on peut le mentionner
   dans `notes`). Le code propre à une plateforme (`#[cfg(unix)]`, dépendance
   `[target.'cfg(…)'.dependencies]`) compte : il est compilé sur au moins une plateforme.
3. **Code livré seulement.** On lit `src/` et le `build.rs` éventuel. Les dossiers `tests/`,
   `examples/` et `benches/` ne comptent pas : ils ne sont pas compilés chez l'utilisateur.
4. **Usage direct.** Un algorithme compte s'il est implémenté par la crate, ou **choisi par son
   code** : appelé, ou nommé comme paramètre d'une API générique (`SigningKey::<Sha256>`,
   `type Kem = hpke::kem::XWing`), même si une autre crate l'implémente. Ne comptent pas :
   - ce qu'une dépendance choisit en interne (niveau N3, transitif) ;
   - ce que l'application fournit à l'exécution (moteur cryptographique installé par
     l'utilisateur, comme le `CryptoProvider` de `jsonwebtoken`).
5. **Vocabulaire de la base de connaissances.** On n'étiquette que des identifiants de
   `algorithms.yaml`. Un algorithme absent du catalogue (Poly1305 seul, RIPEMD-160…) va dans
   `notes`. Le chargeur refuse tout identifiant inconnu.
6. **Une preuve par algorithme.** Chaque entrée de `used` cite un emplacement `fichier:ligne`
   (relatif à la racine de la crate), puis ce qu'on y voit. Quelqu'un d'autre doit pouvoir
   vérifier l'étiquette en ouvrant le fichier.
7. **Dans le doute, `uncertain`.** Un code générique (`D: Digest`), un algorithme choisi à
   l'exécution depuis une configuration… : plutôt que de trancher au hasard, on le range dans
   `uncertain` avec la raison. Ces algorithmes ne comptent ni comme vrais ni comme faux positifs.

## Ajouter une crate au corpus

1. Choisir une crate qui rééquilibre les catégories.
2. Télécharger l'archive de la version choisie, en vérifier le SHA-256, lire le code.
3. Écrire `<crate>-<version>.yaml` en suivant les règles ci-dessus.
4. `pytest detector` doit rester vert : le chargeur valide le format et les références.

## Cas couverts

| Cas | Crate |
|---|---|
| Dépendance à une boîte à outils (`ring`) activée par défaut | `rcgen` |
| Réexport local d'une crate (`pub(crate) use ring::*;`, `use aws_lc_rs as ring_like;`) | `rcgen`, `rustls` |
| Modules en ligne avec leurs propres imports, fichiers partagés par `#[path]` | `rustls` |
| Implémentation TLS : suites, groupes d'échange de clé, signatures, hybrides post-quantiques | `rustls` |
| Implémentation SSH : chiffrements, échanges de clé (dont hybrides ML-KEM), MAC, types de clés | `russh` |
| Code inséré par `include!("…")` sous un `#[cfg]` | `russh` |
| Hachage, DH, échange hybride recodés à la main avec des crates génériques | `russh` |
| Crate générique sur le hachage (`Hkdf<H>`) | `hkdf` |
| Algorithmes derrière des features optionnelles (UUID v3 et v5) | `uuid` |
| Adaptateur autour d'une boîte à outils, sans choix d'algorithme (piège N1) | `tokio-rustls` |
| Fournisseurs de crypto tous optionnels, vérification par trait générique | `rustls-webpki` |
| Traits génériques au vocabulaire cryptographique, sans algorithme | `digest` |
| Un seul algorithme parmi ceux d'une dépendance à plusieurs variantes (`sha2`) | `oauth2` |
| Encodage confondu avec de la crypto | `base64` |
| Famille complète implémentée par une crate (SHA-2) | `sha2` |
| Mode générique paramétré par un chiffrement par bloc (`AesGcm<Aes128, U12>`) | `aes-gcm`, `chacha20poly1305` |
| Algorithme de la base derrière une feature non activée (ECDH de `p256`) | `p256` |
| Algorithme post-quantique et ses fonctions imposées par le standard (SHAKE) | `ml-dsa` |
| Utilisateur de RSA | `cloudfront_sign`, `rcgen`, `ironrdp-pdu` |
| Dépendance renommée (`md5 = { package = "md-5" }`) | `ironrdp-pdu` |
| Bibliothèque dont le nom diffère du paquet (`md-5` → `md5`) | `postgres-protocol`, `ironrdp-pdu` |
| Dépendance propre à une plateforme, module choisi par `cfg_attr(…, path)` | `native-tls` |
| Crypto optionnelle, modules entiers derrière une feature | `jsonwebtoken`, `age`, `cookie` |
| Algorithmes implémentés par la crate elle-même | `ml-kem`, `ed25519-dalek`, `ironrdp-pdu` (RSA, RC4), `postgres-protocol` (PBKDF2) |

## Cas pas encore couverts

- **Code généré à la compilation** (`include!(concat!(env!("OUT_DIR"), …))`, sortie d'un
  `build.rs`) : absent de l'archive de la crate, il échappe à N2.
- **Macros procédurales et `macro_rules!`** qui produisent des chemins vers de la crypto.

## Limites connues révélées par le corpus

- **Crates absentes de la base** (N1 et N2) : `curve25519-dalek` (X25519 dans `russh`),
  `ssh-key` (types de clés ML-DSA), `pkcs5` (PBKDF2 du chiffrement PKCS#8).
- **Deux paquets, un même nom Rust** (N2) : la crate `md5` (utilisée par `russh`) et la
  bibliothèque de `md-5` s'appellent toutes deux `md5` dans le code. La base ne connaît que
  `md-5` ; les symboles de `md5` (`md5::Context`) n'y figurent pas.
- **Base de connaissances sans notion de feature** (N1) : une crate de la base implémente tous
  ses algorithmes aux yeux de N1, même ceux derrière une feature non activée (ECDH de `p256`).

## Vérifications en attente

À reprendre quand le corpus aura grossi (quelques dizaines de crates) :

- **Symboles qui désignent plusieurs algorithmes à la fois** : `ECDSA_P521_SHA512_ASN1_SIGNING`
  (ECDSA **et** SHA-512), `X25519HkdfSha256` (X25519 **et** HKDF). La base ne sait dire que
  « l'un d'eux » : on retient l'algorithme principal, d'où des faux négatifs N2 sur le second
  (SHA-512 dans `rustls`). Envisager une syntaxe « tous ces algorithmes ».
- **Calibration de la confiance N1** (règle 1/n) : les détections à 0,5 sont-elles justes une
  fois sur deux ? Si non, envisager un facteur d'usage (dépendre n'est pas utiliser).
- **Crypto activée par les crates dépendantes (niveau N3)** : une étiquette décrit la crate
  installée avec ses features par défaut. `cookie` est étiquetée sans crypto, mais les
  frameworks web qui en dépendent activent souvent ses features `secure` ou `private`
  (AES-256-GCM, HMAC-SHA-256). Additionner les CBOM des crates prises une à une
  **sous-estimerait** donc la crypto réellement livrée. Le rapport sur l'écosystème (phase 5)
  devra résoudre les features activées par les dépendants avant d'agréger.
