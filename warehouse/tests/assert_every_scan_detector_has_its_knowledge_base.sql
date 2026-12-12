-- Test singulier : tout détecteur qui a produit des scans a aussi exporté sa base de
-- connaissances.
--
-- Sans elle, les scans d'un nouveau détecteur n'auraient pas de classification dans la
-- dimension des algorithmes. Remède : matérialiser l'asset `knowledge_base` dans Dagster
-- (il fait aussi partie du rafraîchissement hebdomadaire).

select distinct s.detector_version
from {{ ref('stg_scans') }} as s
anti join {{ ref('stg_algorithms') }} as a using (detector_version)
