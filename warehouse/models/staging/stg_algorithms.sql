-- Le catalogue des algorithmes de chaque détecteur (base de connaissances exportée).
-- Couche staging : on renomme, sans règle métier.

select
    detector as detector_version,
    id as algorithm_id,
    name as algorithm_name,
    family,
    primitive,
    classification,
    standard,
    components
from {{ source('pipeline', 'algorithms') }}
