# État de crates.io, décembre 2026

**Français** · [English](2026-12-etat-crates-io-english.md) · [Deutsch](2026-12-etat-crates-io-deutsch.md)

**Où se trouve la cryptographie dans les 2 000 crates Rust les plus téléchargées, et où en est
sa transition post-quantique ?**

Données : dump de crates.io du 22 décembre 2026, 2 000 crates les plus téléchargées sur 90 jours.

## L'essentiel

- **La cryptographie est concentrée.** Sur 2 000 crates, nous en avons trouvé 77 dont le code
  Rust contient de la cryptographie : 40 la fournissent, 37 l'utilisent. Au moins 9 autres
  embarquent une bibliothèque en C ou en assembleur.
- **La transition post-quantique a commencé, surtout à un endroit.** 6 crates sur 77 ont du
  post-quantique. La plus influente est `rustls`, qui propose par défaut un échange de clé
  hybride. Des clients HTTP très répandus, comme `reqwest`, en héritent sans rien choisir.
- **12 crates ont des algorithmes vulnérables au quantique sans aucun post-quantique**, sur les
  17 qui ont des algorithmes vulnérables.
- **Les algorithmes déjà cassés sont plus fréquents que les vulnérables au quantique.** 24 crates
  contiennent MD5, SHA-1, RC4 ou DES, le plus souvent parce qu'un format ou un protocole l'impose.

**Limite principale** : nous regardons ce que chaque crate contient elle-même. Nous ne savons pas
encore dire combien de crates héritent de `rustls` ou de `ring` par leurs dépendances.

## De quoi parle-t-on ?

Un ordinateur quantique assez puissant casserait la cryptographie à clé publique d'aujourd'hui :
RSA, ECDSA, Ed25519, X25519… **« Vulnérable au quantique » ne veut donc pas dire « cassé
aujourd'hui »** : une telle machine n'existe pas encore. Une crate citée dans ce rapport n'a pas
pour autant une faille.

Pourquoi s'en préoccuper maintenant ? Parce que tout n'a pas la même urgence :

- **L'échange de clé d'abord.** Une conversation chiffrée peut être enregistrée aujourd'hui et
  déchiffrée plus tard.
- **Les signatures ensuite.** Pour falsifier une signature, il faut disposer de la machine au
  moment où on la vérifie.

Les remplaçants sont normalisés depuis août 2024 :
[ML-KEM](https://csrc.nist.gov/pubs/fips/203/final) pour l'échange de clé,
[ML-DSA](https://csrc.nist.gov/pubs/fips/204/final) et
[SLH-DSA](https://csrc.nist.gov/pubs/fips/205/final) pour les signatures. On les combine souvent
avec un algorithme classique : on parle d'**hybride**, qui reste sûr tant que l'un des deux tient.

Les algorithmes symétriques et de hachage, comme AES-256 ou SHA-256, gardent une marge suffisante.

## Où se trouve la cryptographie

Notre détecteur a signalé 72 crates. Une recherche ciblée en a ajouté 15 qu'il avait ratées.
Chacune de ces 87 crates a ensuite été vérifiée dans son code source :

| | Crates |
|---|---:|
| **Fournissent** de la cryptographie (`sha2`, `ring`, `aws-lc-rs`…) | 40 |
| **Utilisent** de la cryptographie (`rustls`, `zip`, `redis`…) | 37 |
| N'en contiennent pas elles-mêmes par défaut | 10 |

La dernière ligne compte `reqwest`, `ureq`, `quinn`, `hyper-rustls` et `tokio-rustls`. Leurs
connexions sont bien chiffrées, mais elles délèguent ce travail : aucune ne choisit ses algorithmes.
**Le choix de la cryptographie se fait donc dans très peu de crates**, et c'est là que la
transition se joue.

Il faut y ajouter au moins 9 crates qui embarquent du code C ou assembleur, que notre détecteur ne
lit pas : `openssl-src`, `aws-lc-sys`, `secp256k1-sys`, `blst`, `sha2-asm`, `libgit2-sys`,
`lzma-sys`, `liblzma-sys` et `libfuzzer-sys`.

## Où en est la transition post-quantique

| | Fournissent (40) | Utilisent (37) | Total (77) |
|---|---:|---:|---:|
| Ont des algorithmes vulnérables au quantique | 11 | 6 | 17 |
| dont sans aucun post-quantique | 9 | 3 | 12 |
| Ont du post-quantique | 3 | 3 | 6 |

### Les six crates qui ont du post-quantique

| Crate | Rôle | Ce qu'on y trouve |
|---|---|---|
| `aws-lc-rs` | fournit | ML-KEM, ML-DSA |
| `openssl` | fournit | ML-DSA, avec OpenSSL 3.5 |
| `ml-kem` | fournit | ML-KEM |
| `rustls` | utilise | échange de clé hybride (X25519 et P-256 avec ML-KEM), signatures ML-DSA |
| `hpke` | utilise | ML-KEM, et l'hybride X-Wing |
| `minisign-verify` | utilise | vérification de signatures SLH-DSA |

### L'effet de levier de `rustls`

`rustls` met en œuvre TLS, le protocole derrière HTTPS. Par défaut, il s'appuie sur `aws-lc-rs` et
propose en premier l'échange de clé hybride X25519MLKEM768. Les crates construites dessus en
héritent, mais **tout dépend du moteur cryptographique choisi** :

```mermaid
flowchart LR
    reqwest --> A["rustls<br>avec aws-lc-rs"]
    ureq --> A
    A --> H["hybride X25519MLKEM768<br>proposé en premier"]
    quinn --> R["rustls<br>avec ring"]
    R --> N["pas de post-quantique"]
```

- `reqwest` et `ureq` proposent l'hybride par défaut. Il sert si le serveur l'accepte aussi.
- `quinn`, qui met en œuvre QUIC, choisit `ring` par défaut. `ring` n'a aucun algorithme
  post-quantique.

Une même bibliothèque TLS donne donc deux résultats différents, selon un réglage par défaut que
l'application ne voit pas forcément.

Preuves : dans `rustls` 0.23.49, l'hybride est le premier groupe de `DEFAULT_KX_GROUPS`
(`src/crypto/aws_lc_rs/mod.rs:256`), quelles que soient les options choisies. `reqwest` 0.13.5 et
`ureq` 3.6.0 activent `aws-lc-rs` par défaut, `quinn` 0.11.12 active `rustls-ring`.

### Ce qui reste

Parmi les 12 crates sans aucun post-quantique, 9 sont des bibliothèques : `ring`, `rsa`,
`ed25519-dalek`, `x25519-dalek`, `secp256k1`, `k256`, `p256`, `p384` et `p521`. À part `ring`, qui
est une boîte à outils, chacune met en œuvre un algorithme ou une courbe précise. On n'attend pas
d'elles qu'elles changent : ce sont leurs utilisateurs qui devront ajouter autre chose.

Les 3 autres utilisent des **signatures** :

- `rcgen` crée des certificats. ML-DSA y existe déjà, derrière une option non activée par défaut ;
- `sct` vérifie les preuves de publication des certificats TLS ;
- `google-cloud-auth` signe des jetons en RSA, pour s'authentifier auprès de Google Cloud.

Pour les deux dernières, la crate ne peut pas décider seule : elle suit un format fixé par d'autres.

## L'autre dette : les algorithmes déjà cassés

24 crates sur 77 contiennent un algorithme cassé sans ordinateur quantique : 11 le fournissent et
13 l'utilisent. SHA-1 vient en tête (16 crates), puis MD5 (8). Y trouver SHA-1 ne prouve pourtant
pas une faille. Tout dépend de son rôle, examiné pour chacune des 13 utilisatrices.

**Pour 8 d'entre elles, il ne protège rien.** Il sert d'identifiant, de somme de contrôle ou
d'étape imposée par un protocole :

- `redis` : désigner un script déjà envoyé au serveur ;
- `tungstenite` et `headers` : ouvrir une connexion WebSocket ;
- `windows-core` : calculer l'identifiant d'un type Windows ;
- `aws-config` : nommer un fichier de cache ;
- `aws-smithy-checksums`, `google-cloud-storage` et `symphonia-core` : détecter des erreurs dans
  des données.

**Pour les 5 autres, il joue un rôle de sécurité**, hérité d'un format ou d'un protocole ancien :

- `postgres-protocol` et `sqlx-postgres` : l'ancienne connexion par mot de passe de PostgreSQL,
  en MD5. Les deux gèrent aussi son remplaçant, SCRAM-SHA-256 ;
- `sqlx-mysql` : la connexion `mysql_native_password`, en SHA-1 ;
- `lopdf` : le chiffrement des anciens documents PDF, en RC4 et MD5 ;
- `zip` : le format WinZip AES, avec SHA-1 dans HMAC, un emploi que les collisions connues de
  SHA-1 ne mettent pas en défaut.

Le même obstacle attend le post-quantique : **un algorithme inscrit dans un format ou un protocole
survit longtemps à sa date de péremption**, même quand les bibliothèques ont un remplaçant.

## Méthode

1. **Population** : les 2 000 crates les plus téléchargées sur 90 jours, chacune dans sa version
   par défaut sur crates.io.
2. **Détection** avec notre outil, [pqcobs](../detector/README.md) 0.2.0, qui lit les dépendances
   déclarées puis le code source : 72 crates signalées.
3. **Recherche ciblée** dans les 1 928 autres (constantes connues, noms de types, mots-clés) :
   15 crates Rust de plus, et 9 qui embarquent du C ou de l'assembleur.
4. **Vérification** des 87 crates dans leur code source, selon des
   [règles écrites](../detector/tests/corpus/README.md). Chaque algorithme retenu cite le fichier
   et la ligne qui le prouvent. Les fiches ont été préparées avec un assistant IA, puis validées
   par l'auteur, qui a tranché les cas douteux.

**Les chiffres de ce rapport viennent de cette vérification, pas des détections brutes.**

### Ce que valait l'outil

Voici ses résultats avant toute correction, sur les 57 crates étiquetées pour ce rapport (les 15
autres crates détectées l'étaient déjà). Entre parenthèses, l'intervalle de confiance à 95 %.

| Niveau | Annonces justes (précision) | Algorithmes trouvés (rappel) |
|---|---:|---:|
| Dépendances déclarées | 40 % (26–54 %) | 97 % (93–99 %) |
| Code source | 100 % (96–100 %) | 39 % (21–66 %) |

Lire les dépendances surestime : dépendre d'une bibliothèque ne dit pas ce qu'on en utilise. Lire
le code n'invente presque rien, mais manque ce qu'une crate met elle-même en œuvre. Ce rappel ne
porte que sur des crates où l'outil avait vu quelque chose : il est donc optimiste. Les 15 crates
ratées ont servi à corriger la version 0.3.0, qui en retrouve 12. Toutes les mesures sont dans
[RESULTS.md](../detector/tests/corpus/RESULTS.md).

## Limites

- **Pas de dépendances indirectes.** C'est la limite principale : ces chiffres disent où est la
  cryptographie, pas combien de crates en dépendent.
- **Des minimums.** Nous avons aussi tiré au hasard 60 crates parmi celles sans détection : une
  seule contenait de la cryptographie, `openssl-src`, en C. C'est rassurant, mais trop peu pour
  exclure des oublis : la proportion réelle peut aller de 0,3 % à 9 %.
- **Réglages par défaut seulement.** Un algorithme derrière une option non activée ne compte pas.
  Une application peut faire d'autres choix.
- **Présence n'est pas usage.** Une crate peut contenir un algorithme que votre application
  n'appelle jamais.
- **Un catalogue fini.** L'outil et les fiches portent sur 71 algorithmes. Quelques-uns, comme
  Blowfish ou RIPEMD-160, n'y sont pas.
- **Une photo, pas un film.** Ce premier rapport ne dit rien de l'évolution.

## La suite

Le prochain rapport suivra les dépendances indirectes, pour répondre à la question laissée
ouverte : quelle part de l'écosystème hérite du post-quantique de `rustls`, et quelle part reste
sur `ring` ? D'ici là, le
[tableau de bord](https://davidjln.github.io/pcq-observatory/) montre les détections brutes de
l'outil, qui diffèrent donc des chiffres vérifiés de ce rapport.

## Annexe : les 87 crates vérifiées

Un astérisque signale une crate que l'outil avait ratée. Une ligne sans point ne contient que des
algorithmes symétriques ou de hachage non cassés. Le détail par algorithme est dans
[crates.json](data/2026-12/crates.json), et les preuves dans les
[fiches](../detector/tests/corpus/).

### Fournissent de la cryptographie (40)

| Crate | Version | Vulnérable au quantique | Post-quantique | Déjà cassé |
|---|---|:---:|:---:|:---:|
| `aes` | 0.9.4 |  |  |  |
| `aes-gcm` | 0.11.1 |  |  |  |
| `aes-gcm-siv` | 0.12.1 |  |  |  |
| `argon2` | 0.6.0 |  |  |  |
| `aws-lc-rs` | 1.20.0 | ● | ● | ● |
| `bitcoin_hashes` * | 1.2.0 |  |  | ● |
| `blake2` | 0.11.0 |  |  |  |
| `blake2b_simd` * | 1.0.5 |  |  |  |
| `blake3` | 1.8.9 |  |  |  |
| `chacha20` | 0.10.2 |  |  |  |
| `chacha20poly1305` | 0.11.0 |  |  |  |
| `cmac` * | 0.8.0 |  |  |  |
| `des` * | 0.9.0 |  |  | ● |
| `ed25519-dalek` | 3.0.0 | ● |  |  |
| `hkdf` | 0.13.0 |  |  |  |
| `hmac` | 0.13.0 |  |  |  |
| `k256` | 0.14.0 | ● |  |  |
| `md-5` | 0.11.0 |  |  | ● |
| `md5` * | 0.8.1 |  |  | ● |
| `ml-kem` | 0.3.8 |  | ● |  |
| `nanorand` * | 0.8.0 |  |  |  |
| `openssl` | 0.10.83 | ● | ● | ● |
| `p256` | 0.14.0 | ● |  |  |
| `p384` | 0.14.0 | ● |  |  |
| `p521` | 0.14.1 | ● |  |  |
| `pbkdf2` | 0.13.0 |  |  |  |
| `rand_chacha` * | 0.10.1 |  |  |  |
| `rfc6979` | 0.6.0 |  |  |  |
| `ring` | 0.17.14 | ● |  | ● |
| `rsa` | 0.10.0 | ● |  |  |
| `scrypt` | 0.12.0 |  |  |  |
| `secp256k1` * | 0.33.1 | ● |  |  |
| `sha-1` * | 0.10.1 |  |  | ● |
| `sha1` | 0.11.0 |  |  | ● |
| `sha1-checked` | 0.10.0 |  |  | ● |
| `sha1_smol` * | 1.0.1 |  |  | ● |
| `sha2` | 0.11.3 |  |  |  |
| `sha3` | 0.12.0 |  |  |  |
| `shake` | 0.1.0 |  |  |  |
| `x25519-dalek` | 3.0.0 | ● |  |  |

### Utilisent de la cryptographie (37)

| Crate | Version | Vulnérable au quantique | Post-quantique | Déjà cassé |
|---|---|:---:|:---:|:---:|
| `aws-config` | 1.15.0 |  |  | ● |
| `aws-sdk-s3` | 1.166.0 |  |  |  |
| `aws-sigv4` | 1.7.1 |  |  |  |
| `aws-smithy-checksums` | 0.65.2 |  |  | ● |
| `const-random-macro` * | 0.1.18 |  |  |  |
| `google-cloud-auth` | 1.20.0 | ● |  |  |
| `google-cloud-storage` | 1.23.0 |  |  | ● |
| `headers` | 0.4.2 |  |  | ● |
| `hpke` | 0.15.3 | ● | ● |  |
| `lalrpop` | 0.23.2 |  |  |  |
| `lopdf` | 0.48.0 |  |  | ● |
| `lzma-rust2` | 0.27.0 |  |  |  |
| `minisign-verify` * | 0.3.2 | ● | ● |  |
| `native-tls` | 0.2.18 |  |  |  |
| `oauth2` | 5.0.0 |  |  |  |
| `postgres-protocol` | 0.6.13 |  |  | ● |
| `proptest` | 1.12.0 |  |  |  |
| `quinn-proto` | 0.11.19 |  |  |  |
| `rand` | 0.10.5 |  |  |  |
| `rcgen` | 0.14.12 | ● |  |  |
| `redis` * | 1.8.5 |  |  | ● |
| `rmcp` | 3.16.0 |  |  |  |
| `rust-embed-utils` | 8.14.0 |  |  |  |
| `rustls` | 0.23.49 | ● | ● |  |
| `sct` | 0.7.1 | ● |  |  |
| `sqlx-mysql` | 0.9.1 |  |  | ● |
| `sqlx-postgres` | 0.9.1 |  |  | ● |
| `ssh-key` | 0.7.1 |  |  |  |
| `symphonia-core` * | 0.6.1 |  |  | ● |
| `tauri-codegen` | 2.8.1 |  |  |  |
| `termwiz` | 0.23.3 |  |  |  |
| `tokio-postgres-rustls` | 0.14.0 |  |  |  |
| `tungstenite` | 0.30.0 |  |  | ● |
| `wezterm-blob-leases` | 0.1.1 |  |  |  |
| `windows-core` * | 0.101.0 |  |  | ● |
| `wry` | 0.58.2 |  |  |  |
| `zip` | 9.10.0 |  |  | ● |

### N'en contiennent pas elles-mêmes par défaut (10)

`ecdsa` 0.17.1, `hyper-rustls` 0.27.11, `jsonschema` 0.67.0, `metrics-exporter-prometheus` 0.19.0, `quinn` 0.11.12, `reqwest` 0.13.5, `rustls-platform-verifier` 0.7.1, `sqlx-macros-core` 0.9.1, `tokio-rustls` 0.26.6, `ureq` 3.6.0.

## Refaire les chiffres

Les comptes de crates viennent des fichiers de [`data/2026-12/`](data/2026-12/), produits par des
requêtes versionnées. La commande est décrite dans le [README de ce dossier](README.md).
