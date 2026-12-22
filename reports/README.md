# reports — phase 5

Rapports publiés, un fichier par édition et par langue, avec la méthodologie et les chiffres de
précision/rappel du détecteur. Le français fait référence.

| Édition | Versions |
|---|---|
| Décembre 2026 | [français](2026-12-etat-crates-io.md) · [anglais](2026-12-etat-crates-io-english.md) · [allemand](2026-12-etat-crates-io-deutsch.md) |

## D'où viennent les chiffres

Chaque édition a ses chiffres dans `data/<édition>/`, produits par les requêtes versionnées de
`pipeline/src/pqcobs_pipeline/report_queries/`. Elles croisent l'entrepôt avec les fiches
vérifiées à la main de `detector/tests/corpus/` :

| Fichier | Contenu |
|---|---|
| `overview.json` | les grands nombres : population, crates détectées, vérifiées, ratées, échantillon |
| `roles.json` | par rôle (fournit, utilise), les crates qui touchent chaque classe d'algorithmes |
| `crates.json` | les crates vérifiées une par une, avec leurs algorithmes |
| `algorithms.json` | par algorithme du catalogue, les crates qui le fournissent ou l'utilisent |

Pour les refaire, depuis la racine du dépôt, une fois l'entrepôt construit :

```sh
python -m pqcobs_pipeline.report_export 2026-12
```

Une édition est figée sur un dump et deux détecteurs, inscrits dans `EDITIONS`
(`report_export.py`) : un rescan ne change pas un rapport publié. L'export s'arrête si une crate
détectée n'a pas de fiche. Si une fiche est corrigée, il faut le relancer : un test compare les
chiffres commités aux fiches.

La précision et le rappel ne sont pas recopiés ici : voir `detector/tests/corpus/RESULTS.md`, dont
les mesures faites avant correction de la base, les seules à citer comme mesures honnêtes.
