-- Une détection par ligne, avec le détecteur qui l'a produite.
-- Couche staging : on renomme et on extrait le détecteur du chemin, sans filtrer : même une
-- détection de faible confiance reste là (le cadrage exclut tout seuil non calibré).

select
    -- Le détecteur n'est écrit que dans le chemin : …/<détecteur>/<crate>@<version>/<fichier>.
    -- On prend le dossier grand-parent, séparé par `/` ou par `\` (chemins Windows), sans
    -- dépendre du nom ni de l'emplacement du dossier de données.
    regexp_extract(filename, '([^/\\]+)[/\\][^/\\]+[/\\][^/\\]+$', 1) as detector_version,
    crate as crate_name,
    version as crate_version,
    algorithm as algorithm_id,
    classification,
    level,
    confidence,
    source as source_crate,
    location,
    line
from {{ source('pipeline', 'detections') }}
