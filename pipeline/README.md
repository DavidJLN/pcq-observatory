# pipeline — phase 2

Orchestration Dagster : téléchargement du dump quotidien de crates.io, sélection des crates à
scanner (les 2 000 plus téléchargées), appel du détecteur. Traitement **incrémental** : une
crate n'est réanalysée que si sa version, celle du détecteur ou la base de connaissances change.

L'enrichissement avec les avis de sécurité RustSec/OSV est reporté : il ne mesure pas la
préparation post-quantique, et sera repris si un rapport en a besoin (avis touchant la crypto
elle-même, par exemple).
