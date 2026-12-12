-- Un scan réussi par ligne : quelle crate, quelle archive, quel détecteur.
-- Couche staging : on renomme, sans règle métier.

select
    detector as detector_version,
    crate as crate_name,
    version as crate_version,
    checksum,
    detections as detection_count
from {{ source('pipeline', 'scans') }}
