# Schémas officiels CycloneDX 1.7

Copies **non modifiées** des schémas JSON de la spécification CycloneDX, figées au tag `1.7` du
dépôt <https://github.com/CycloneDX/specification> (dossier `schema/`, licence Apache-2.0).

| Fichier | Rôle |
|---|---|
| `bom-1.7.schema.json` | schéma principal d'un BOM |
| `cryptography-defs.schema.json` | registre des familles d'algorithmes (`algorithmFamily`), courbes… |
| `spdx.schema.json`, `jsf-0.82.schema.json` | référencés par le schéma principal (licences, signatures) |

Pourquoi des copies locales : les tests ne doivent pas dépendre du réseau, et figer la version
garantit qu'un changement en amont ne casse pas la CI sans qu'on l'ait décidé.

Pour mettre à jour : retélécharger les quatre fichiers depuis le nouveau tag, puis relancer les tests.
