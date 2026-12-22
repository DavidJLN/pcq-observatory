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
version: 10.2.0              # version exacte étiquetée (une seule par crate, recensement à part)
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

batch: random-2026-12-10     # facultatif : lot tiré au hasard (voir « Lots tirés au hasard »)
census: 2026-12-22           # facultatif, exclut `batch` : crate du recensement (voir « Recensement »)
missed: 2026-12-22           # facultatif, exclut les deux autres : crate ratée (voir « Crates ratées »)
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
3. **Code livré seulement.** On lit `src/`. Les dossiers `tests/`, `examples/` et `benches/`
   ne comptent pas : ils ne sont pas compilés chez l'utilisateur. Le script de construction
   (`build.rs`) non plus : il s'exécute à la compilation, sur la machine de qui compile, et
   n'est pas livré dans le programme. Même règle pour les dépendances : `dev-dependencies`
   et `build-dependencies` ne comptent pas.
4. **Usage direct.** Un algorithme compte s'il est implémenté par la crate, ou **choisi par son
   code** : appelé, ou nommé comme paramètre d'une API générique (`SigningKey::<Sha256>`,
   `type Kem = hpke::kem::XWing`), même si une autre crate l'implémente. Ne comptent pas :
   - ce qu'une dépendance choisit en interne (niveau N3, transitif) ;
   - ce que l'application fournit à l'exécution (moteur cryptographique installé par
     l'utilisateur, comme le `CryptoProvider` de `jsonwebtoken`).
   - les noms seulement **déclarés** : identifiants d'un protocole (énumération des suites
     TLS de `rustls`) ou liaisons vers une bibliothèque C (`extern` de
     `security-framework-sys`). Ils rendent un algorithme disponible sans le choisir : c'est
     l'appelant qui choisit.
5. **Vocabulaire de la base de connaissances.** On n'étiquette que des identifiants de
   `algorithms.yaml`. Un algorithme absent du catalogue (Poly1305 seul, RIPEMD-160…) va dans
   `notes`. Le chargeur refuse tout identifiant inconnu.
6. **Une preuve par algorithme.** Chaque entrée de `used` cite un emplacement `fichier:ligne`
   (relatif à la racine de la crate), puis ce qu'on y voit. Quelqu'un d'autre doit pouvoir
   vérifier l'étiquette en ouvrant le fichier.
7. **Dans le doute, `uncertain`.** Un code générique (`D: Digest`), un algorithme choisi à
   l'exécution depuis une configuration… : plutôt que de trancher au hasard, on le range dans
   `uncertain` avec la raison. Ces algorithmes ne comptent ni comme vrais ni comme faux positifs.
   Même traitement pour un algorithme **compilé mais inatteignable** : son code est livré, mais
   aucune fonction publique ne permet de l'exécuter (MD5 dans `aws-smithy-checksums` : demander
   MD5 y donne un CRC-32). Citer dans la raison ce qui prouve qu'on ne peut pas l'atteindre.

## Ajouter une crate au corpus

Deux façons, complémentaires (le recensement, mesuré à part, a sa propre section) :

- **choisie à la main** (sans `batch`) : pour couvrir un cas difficile précis (pièges,
  protocoles…). Le détecteur est ensuite corrigé à partir de ces crates : leurs chiffres
  sont optimistes ;
- **tirée au hasard** (avec `batch`) : pour estimer honnêtement ce que vaut le détecteur sur
  l'écosystème réel. Procédure ci-dessous.

Dans les deux cas :

1. Télécharger l'archive de la version choisie, en vérifier le SHA-256, lire le code.
2. Écrire `<crate>-<version>.yaml` en suivant les règles ci-dessus, **sans regarder ce que
   détecte l'outil** : ses sorties orienteraient l'étiquette.
3. `pytest detector` doit rester vert : le chargeur valide le format et les références.

## Lots tirés au hasard

1. **Population** : `python detector/tests/support/sample.py fetch` relève les 2 000 crates
   les plus téléchargées ces 90 derniers jours (la cible du scan de la phase 2) dans
   `samples/`. L'instantané est conservé : n'importe qui peut refaire le tirage.
2. **Nom du lot, fixé avant le tirage** : `random-AAAA-MM-JJ`. Il sert de graine.
3. **Tirage** : `python detector/tests/support/sample.py draw random-AAAA-MM-JJ -k 10`. Les
   crates sont triées par empreinte SHA-256 de `lot:crate` ; celles déjà au corpus sont
   écartées. Pas de second tirage pour obtenir un lot plus commode.
4. **Étiquetage à l'aveugle**, avec `batch: random-AAAA-MM-JJ`.
5. **Mesure figée, avant toute correction** :
   `python detector/tests/support/measure.py --first-contact random-AAAA-MM-JJ`. Le résultat
   s'ajoute à `measures/first_contact.yaml` et à la section « Première rencontre » de
   `RESULTS.md`. Un lot ne peut être mesuré qu'une fois.
6. Ensuite seulement, corriger le détecteur si le lot révèle des défauts.

Deux populations, deux lots, deux estimations publiées séparément :

- **`random-…`**, dans les 2 000 crates : la plupart n'ont aucune crypto (premier lot : 0 sur
  10). Mesure surtout la tendance à inventer de la crypto ;
- **`stratified-…`**, dans la sous-population « crypto » (`sample.py stratum`, puis
  `draw … --population samples/crypto-stratum-….txt`) : les crates qui dépendent directement
  d'une crate de la base (116 sur 2 000 au 10/12/2026), y compris par une dépendance
  optionnelle. Définie par le manifeste et l'index de crates.io, donc sans le détecteur.
  Mesure précision et rappel sur la crypto. Limite : une crate qui recode de la crypto sans
  dépendre de la base n'y est pas, d'où un rappel surestimé.

Une étiquette fausse découverte après coup se corrige (la vérité terrain prime), mais la
mesure figée du lot ne change pas : le signaler dans `notes`.

## Recensement

Pour le rapport sur l'état de crates.io, on vérifie à la main **toutes** les crates du top
2 000 où le détecteur voit de la crypto : le rapport s'appuie alors sur des faits lus dans le
code, pas sur une précision extrapolée. Ces étiquettes suivent les mêmes règles, avec
`census: AAAA-MM-JJ` (date du dump crates.io recensé).

Elles sont **mesurées à part**, dans la section « Recensement » de `RESULTS.md`, parce
qu'elles sont choisies d'après les sorties du détecteur et ne sont pas étiquetées à l'aveugle.
Mélangées au corpus, elles en changeraient la précision sans que le détecteur ait changé.

- Une crate déjà au corpus dans la même version n'est pas étiquetée une seconde fois.
- Une crate au corpus dans une **autre** version reçoit une seconde étiquette, avec `census`.

## Crates ratées

Le recensement ne contient que des crates où le détecteur a vu quelque chose. Pour savoir ce
qu'il manque **complètement**, deux recherches ont porté sur les 1 928 crates sans détection du
dump du 2026-12-22 ; leurs listes et leur méthode sont dans `samples/` :

- `undetected-2026-12-22-verified.txt` : 60 crates tirées au hasard, pour estimer la part de
  crates ratées ;
- `undetected-sweep-2026-12-22.txt` : une recherche ciblée dans les 1 928 crates (constantes
  connues, noms, dépendances), pour en trouver le plus possible. C'est un minimum.

Les crates Rust trouvées par la seconde ont une étiquette avec `missed: AAAA-MM-JJ`, selon les
mêmes règles. Elles sont **mesurées à part**, dans la section « Crates ratées » de
`RESULTS.md` : choisies parce que ratées, elles fausseraient le rappel du corpus. Celles qui
n'embarquent que du C ou de l'assembleur sont hors du champ du détecteur (règle 3) : elles
restent dans la liste, sans étiquette.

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
  **sous-estimerait** donc la crypto réellement livrée. Le premier rapport (décembre
  2026) n'agrège donc rien par dépendance : il compte des crates prises une à une. Le prochain,
  qui suivra N3, devra d'abord résoudre les features activées par les dépendants.
