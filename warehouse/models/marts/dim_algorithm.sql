-- Un algorithme par ligne et par détecteur, avec sa classification post-quantique.
-- Le grain (détecteur, algorithme) garde l'historique de la base : si une classification
-- change, les scans de l'ancien détecteur gardent l'ancienne (comparabilité à détecteur
-- constant, voir le cadrage).

select
    detector_version,
    algorithm_id,
    algorithm_name,
    family,
    primitive,
    classification,
    standard,
    components
from {{ ref('stg_algorithms') }}
order by detector_version, algorithm_id
