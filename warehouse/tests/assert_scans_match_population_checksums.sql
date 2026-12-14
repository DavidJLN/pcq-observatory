-- Test singulier : un scan porte la somme de contrôle que crates.io publie pour sa version.
--
-- fct_population rattache un scan à une crate par son nom et sa version. Sur crates.io, une
-- version publiée ne change plus : une somme différente voudrait dire que l'archive analysée
-- n'est pas celle qui est comptée (cache de sources corrompu, registre différent), et le
-- résultat ne vaudrait rien pour cette crate.
--
-- Les deux côtés ont des origines distinctes : la population lit le checksum dans le dump de
-- crates.io, le scan note le SHA-256 calculé sur l'archive au téléchargement
-- (pqcobs.fetch.verified_checksum). Sans cela, le test comparerait une valeur recopiée à
-- elle-même et ne pourrait jamais échouer.

-- Dagster (dagster-dbt) rattache ce test, qui lit plusieurs modèles, à celui qu'il
-- protège : il s'affiche comme un contrôle (asset check) de stg_scans.
{{ config(meta={'dagster': {'ref': {'name': 'stg_scans'}}}) }}

select
    s.detector_version,
    s.crate_name,
    s.crate_version,
    s.checksum as scan_checksum,
    p.checksum as population_checksum,
    p.dump_date
from {{ ref('stg_scans') }} as s
join {{ ref('stg_populations') }} as p
    on p.crate_name = s.crate_name
    and p.crate_version = s.crate_version
where p.checksum <> s.checksum
