-- Le dénominateur : chaque crate de chaque dump, pour chaque détecteur, scannée ou non.
--
-- Grain : (dump, détecteur, crate). Le produit cartésien population × détecteurs est voulu :
-- une part (« x % des crates du dump ») se calcule à détecteur constant, et les crates non
-- scannées par ce détecteur restent au dénominateur, visibles, au lieu de disparaître.
-- Un scan se rattache à une crate par sa version : une nouvelle version publiée n'hérite pas
-- du scan de la précédente.

select
    p.dump_date,
    d.detector_version,
    p.crate_name,
    p.crate_version,
    p.rank,
    p.recent_downloads,
    s.crate_name is not null as is_scanned,
    s.detection_count
from {{ ref('stg_populations') }} as p
cross join {{ ref('dim_detector') }} as d
left join {{ ref('stg_scans') }} as s
    on s.detector_version = d.detector_version
    and s.crate_name = p.crate_name
    and s.crate_version = p.crate_version
order by p.dump_date, d.detector_version, p.rank
