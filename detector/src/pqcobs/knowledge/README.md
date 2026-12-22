# Base de connaissances

Fichiers YAML qui associent une bibliothèque (crate) aux algorithmes qu'elle implémente, avec leur
classification post-quantique (voir `CLAUDE.md`).

C'est de la donnée, pas du code : elle doit pouvoir être relue et enrichie par des contributeurs
sans toucher au détecteur.

## Fichiers

- `algorithms.yaml` : catalogue des algorithmes. Chacun est classé **une seule fois**.
- `crates.yaml` : crates → identifiants d'algorithmes du catalogue.

```yaml
# algorithms.yaml
- id: rsa-signature          # identifiant unique, cité par crates.yaml
  name: RSA (signature)
  family: RSA                # regroupe les variantes ; registre CycloneDX 1.7 quand il existe
  primitive: signature       # vocabulaire CycloneDX 1.7 : signature, kem, pke, key-agree, ae…
  classification: quantum-vulnerable
  standard: FIPS 186-5       # facultatif

- id: mlkem768x25519-sha256  # un hybride est identifié par sa construction (son standard)
  name: mlkem768x25519-sha256
  family: Hybrid ML-KEM
  primitive: kem
  classification: hybrid
  standard: draft-ietf-sshm-mlkem-hybrid-kex
  components: [ml-kem, x25519]   # hybrides seulement : les échanges de clé combinés

# crates.yaml
- name: rsa
  kind: dedicated            # dedicated (un algorithme ou une famille) ou toolkit
  # lib: md5                 # facultatif : nom de la bibliothèque s'il diffère du paquet
  #                          # (`md-5` déclare `[lib] name = "md5"`) ; par défaut, le nom du
  #                          # paquet avec des soulignés à la place des tirets
  algorithms: [rsa-signature, rsa-encryption]
  # features:                # facultatif : algorithme → feature de la crate sans laquelle
  #   ecdh: ecdh             # il n'est pas compilé (`p256`). N1 ne l'annonce pour la crate
  #                          # elle-même que si cette feature est activée par défaut
  symbols:                   # facultatif : détection N2 dans le code source
    pkcs1v15::SigningKey: [rsa-signature]
    pss: [rsa-signature]     # un module couvre tout ce qui est rangé dessous
    RsaPrivateKey: [rsa-signature, rsa-encryption]   # l'un ou l'autre : confiance 1/2
    # HMAC_SHA256: {all: [hmac, sha-256]}              # les deux à la fois : confiance 1
```

### Symboles (N2)

Chaque clé de `symbols` est un chemin **relatif à la racine de la crate**, comparé segment par
segment aux chemins importés par `use` (crate `aes-gcm` → `aes_gcm::…` dans le code) :

- un motif couvre aussi tout ce qui est rangé dessous (`pss` couvre `pss::SigningKey`) ;
- le joker `*` est permis dans un segment (`signature::ECDSA_*`), sans déborder sur le suivant ;
- le premier motif qui correspond, dans l'ordre du fichier, l'emporte ;
- deux paquets peuvent s'importer sous le même nom (`md5` et `md-5`) : les symboles des deux
  sont consultés, dans l'ordre du fichier ;
- un symbole ne peut citer qu'un algorithme listé dans les `algorithms` de sa crate ;
- on ne met **pas** de symbole sur ce qui ne désigne aucun algorithme précis (traits génériques
  comme `Digest`, module racine d'une boîte à outils) : mieux vaut rater une détection N2 que
  produire un faux positif.

## Règles

- **Découpage** : on sépare les variantes dès que la classification ou la primitive change
  (AES-128 ≠ AES-256, RSA signature ≠ RSA chiffrement). Les paramètres qui ne changent rien à la
  classification (taille de clé RSA, courbe, jeu de paramètres ML-KEM) relèvent de l'analyse N2.
- **Symétrique et hachage, règle unique** : Grover divise grossièrement par deux la sécurité
  d'une recherche exhaustive. Sécurité restante ≥ 128 bits → `quantum-safe-symmetric` (AES-256,
  ChaCha20, SHA-256…), sinon `quantum-weakened` (AES-128, AES-192, SHA-224…). Des cas témoins
  dans `tests/test_knowledge_base.py` protègent cette règle.
- **Hybrides, une entrée par construction** : mêmes composantes ne veut pas dire même
  algorithme. `x25519-mlkem768` (TLS, secrets concaténés), `mlkem768x25519-sha256` (SSH,
  secrets hachés) et `x-wing` (KEM autonome) sont trois entrées, chacune avec son standard.
  Leur champ `components` liste les échanges de clé combinés, dans l'ordre du nom et sans la
  fonction de combinaison, pour pouvoir les regrouper. Un hybride a au moins une composante
  `quantum-resistant` et une `quantum-vulnerable` ; seuls les hybrides ont des composantes.
- **Pas d'algorithme orphelin** : le catalogue se déduit des crates.
- **Fournir, pas seulement utiliser** : une crate entre dans la base si elle propose ses
  algorithmes aux autres. Celle qui en réécrit un pour son propre besoin (`minisign-verify`,
  `windows-core`) n'y entre pas : tout ce qui en dépend serait annoncé à tort.
- **Traçabilité** : chaque crate indique en commentaire la version consultée.

Le chargeur (`load_knowledge()`) refuse toute base incohérente : valeur hors vocabulaire, champ
manquant, doublon, référence vers un algorithme inconnu, hybride dont les composantes ne
mêlent pas classique et post-quantique. Les tests de
`tests/test_knowledge_base.py` vérifient en plus le périmètre attendu.

## Ajouter une crate

1. L'ajouter à `EXPECTED_CRATES` dans `tests/test_knowledge_base.py` (le test devient rouge).
2. Ajouter au catalogue les algorithmes manquants.
3. Ajouter l'entrée dans `crates.yaml`, avec la version consultée en commentaire.
4. `pytest detector` doit repasser au vert.
