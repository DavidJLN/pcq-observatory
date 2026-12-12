-- Une version du détecteur par ligne : celles qui ont produit des scans, et celles qui ont
-- seulement exporté leur base (juste après un changement, avant les premiers scans).
--
-- L'identité d'un détecteur est `<version de pqcobs>-<empreinte>` (pipeline, scan.py) :
-- l'empreinte change dès que le code ou la base change, même sans nouvelle version publiée.

with detectors as (
    select detector_version from {{ ref('stg_scans') }}
    union
    select detector_version from {{ ref('stg_algorithms') }}
),

scans as (
    select detector_version, count(*) as scan_count
    from {{ ref('stg_scans') }}
    group by detector_version
)

select
    d.detector_version,
    -- L'empreinte suit le *dernier* tiret : une version de pré-publication (0.1.0-rc1) en
    -- contient déjà un. `.*` est gourmand : il avale tout jusqu'au dernier tiret.
    regexp_extract(d.detector_version, '^(.*)-([^-]+)$', 1) as pqcobs_version,
    regexp_extract(d.detector_version, '^(.*)-([^-]+)$', 2) as fingerprint,
    coalesce(s.scan_count, 0) as scan_count
from detectors as d
left join scans as s using (detector_version)
order by d.detector_version
