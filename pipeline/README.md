# pipeline — phase 2

Orchestration Dagster : téléchargement du dump quotidien de crates.io, sélection des crates à
scanner, appel du détecteur, enrichissement avec les avis RustSec/OSV. Traitement **incrémental** :
seules les nouvelles versions sont réanalysées.
