-- Test singulier : tout détecteur qui a produit des scans a aussi exporté sa base de
-- connaissances.
--
-- Sans elle, les scans d'un nouveau détecteur n'auraient pas de classification dans la
-- dimension des algorithmes. Remède : matérialiser l'asset `knowledge_base` dans Dagster
-- (il fait aussi partie du rafraîchissement hebdomadaire).

-- Dagster (dagster-dbt) rattache ce test, qui lit plusieurs modèles, à celui qu'il
-- protège : il s'affiche comme un contrôle (asset check) de stg_algorithms.
{{ config(meta={'dagster': {'ref': {'name': 'stg_algorithms'}}}) }}

select distinct s.detector_version
from {{ ref('stg_scans') }} as s
anti join {{ ref('stg_algorithms') }} as a using (detector_version)
