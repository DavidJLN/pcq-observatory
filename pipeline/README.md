# pipeline — phase 2

Orchestration Dagster du scan de crates.io : téléchargement du dump quotidien, sélection des
2 000 crates les plus téléchargées, appel du détecteur sur chacune. Traitement
**incrémental** : le scan est partitionné par crate (`nom@version`), et une partition n'est
refaite que si la version de la crate ou le détecteur (code ou base de connaissances) change.

Arborescence, fichiers produits et lancement : voir le [README général](../README.md)
(sections « Organisation du dépôt » et « Lancer le pipeline »).

L'enrichissement avec les avis de sécurité RustSec/OSV est reporté : il ne mesure pas la
préparation post-quantique, et sera repris si un rapport en a besoin (avis touchant la crypto
elle-même, par exemple).
