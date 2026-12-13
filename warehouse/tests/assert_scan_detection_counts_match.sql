-- Test singulier : chaque scan annonce autant de détections que son fichier en contient.
--
-- Un test singulier est une requête écrite pour un cas précis (ici, entre deux sources) :
-- elle renvoie les lignes fautives, et passe si elle n'en renvoie aucune. Un écart voudrait
-- dire un fichier tronqué ou mélangé : les chiffres de l'entrepôt seraient faux en silence.

-- Dagster (dagster-dbt) rattache ce test, qui lit plusieurs modèles, à celui qu'il
-- protège : il s'affiche comme un contrôle (asset check) de stg_detections.
{{ config(meta={'dagster': {'ref': {'name': 'stg_detections'}}}) }}

with counted as (
    select detector_version, crate_name, crate_version, count(*) as detection_rows
    from {{ ref('stg_detections') }}
    group by all
)

select
    s.detector_version,
    s.crate_name,
    s.crate_version,
    s.detection_count,
    coalesce(c.detection_rows, 0) as detection_rows
from {{ ref('stg_scans') }} as s
left join counted as c using (detector_version, crate_name, crate_version)
where s.detection_count <> coalesce(c.detection_rows, 0)

union all

-- Et l'inverse : pas de détections sans scan réussi (un dossier écrit à moitié).
select c.detector_version, c.crate_name, c.crate_version, null, c.detection_rows
from counted as c
anti join {{ ref('stg_scans') }} as s using (detector_version, crate_name, crate_version)
