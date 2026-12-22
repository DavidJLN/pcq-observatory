# action — phase 4

GitHub Action **composite** qui inventorie la cryptographie d'une crate Rust à chaque
exécution d'un workflow :

1. installe [`pqcobs`](https://pypi.org/project/pqcobs/) depuis PyPI, dans un venv dédié ;
2. produit le CBOM de la crate (`pqcobs scan`) ;
3. ajoute son résumé (`pqcobs summary`) au *job summary*, la page du run ;
4. dépose le CBOM comme artefact du run.

## Utilisation

```yaml
jobs:
  cbom:
    runs-on: ubuntu-latest   # Linux, macOS ou Windows
    steps:
      - uses: actions/checkout@v4
      - uses: DavidJLN/pcq-observatory/action@action-v1
        with:
          path: .            # dossier de la crate, celui de son Cargo.toml
```

| Entrée | Défaut | Rôle |
|---|---|---|
| `path` | `.` | dossier de la crate à analyser |
| `pqcobs-version` | `0.3.0` | version de pqcobs installée depuis PyPI |
| `artifact-name` | `cbom` | nom de l'artefact ; unique dans un run (plusieurs crates, matrice) |

| Sortie | Rôle |
|---|---|
| `cbom` | chemin du CBOM (JSON), pour les étapes suivantes |

## Choix de conception

- **Composite plutôt que Docker** : rien à construire ni à publier en plus du paquet PyPI,
  fonctionne sur les trois systèmes des runners GitHub.
- **Sans effet de bord sur le job** : le Python de l'action n'entre pas dans le `PATH`
  (`update-environment: false`), pqcobs vit dans son propre venv, et le CBOM est écrit dans
  le dossier temporaire du runner, pas dans le dépôt.
- **Versions figées** : pqcobs par `pqcobs-version`, ses dépendances (dont tree-sitter et
  la grammaire Rust, qui font partie de l'analyse) par [`constraints.txt`](constraints.txt).
- **Informative, sans verdict** : l'action ne fait jamais échouer le job à cause de ce
  qu'elle trouve (pas d'option `fail-on` en v1). Elle échoue seulement si l'analyse est
  impossible (pas de `Cargo.toml`, manifeste invalide).
- **Entrées passées par variables d'environnement** dans les scripts, jamais interpolées
  directement : protection contre l'injection de script.

## Limites

- **Une crate par appel.** À la racine d'un workspace Cargo *virtuel* (seulement
  `[workspace]`), l'analyse échoue : appeler l'action une fois par membre, avec des
  `artifact-name` distincts. À la racine d'un workspace qui est aussi une crate, seule
  cette crate est analysée, pas les membres.
- Les limites du détecteur lui-même (précision de N1, ce qui échappe à N2) sont décrites dans
  le [README principal](../README.md).

## Versions

L'action est versionnée par des tags `action-vX` (`action-v1`), distincts des tags `vX.Y.Z`
des publications PyPI du détecteur. Elle n'est pas publiée sur la Marketplace.

## Tests

Le job `action` de la CI ([`ci.yml`](../.github/workflows/ci.yml)) l'utilise comme un dépôt
tiers (`uses: ./action`) sous Linux, macOS et Windows : le CBOM de `demo-signer` doit être
identique au CBOM cible, au numéro de version de pqcobs près (le code du dépôt a une version
d'avance entre un changement de version et sa publication sur PyPI), et un dossier sans `Cargo.toml` doit faire échouer l'action.
