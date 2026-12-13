-- Test singulier : chaque détection désigne un algorithme de la base de connaissances de son
-- détecteur, avec la même classification.
--
-- Le scan recopie la classification dans chaque détection ; la dimension des algorithmes la
-- tient de l'export de la base. Si les deux divergent (export d'un autre détecteur, base
-- modifiée sans rescanner), une crate serait comptée dans la mauvaise classe.

-- Dagster (dagster-dbt) rattache ce test, qui lit plusieurs modèles, à celui qu'il
-- protège : il s'affiche comme un contrôle (asset check) de stg_detections.
{{ config(meta={'dagster': {'ref': {'name': 'stg_detections'}}}) }}

select
    d.detector_version,
    d.crate_name,
    d.crate_version,
    d.algorithm_id,
    d.classification as detection_classification,
    a.classification as knowledge_classification
from {{ ref('stg_detections') }} as d
left join {{ ref('stg_algorithms') }} as a using (detector_version, algorithm_id)
where a.algorithm_id is null or a.classification <> d.classification
