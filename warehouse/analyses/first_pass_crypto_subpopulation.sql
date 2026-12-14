-- Analyse : la sous-population « crypto » d'un passage (pipeline/README.md, « Résultats du
-- passage complet »).
--
-- Une analyse dbt est une requête versionnée que `dbt build` ne lance pas : dbt la compile
-- (les `ref()` deviennent des noms de tables), et on l'exécute à la demande :
--
--     (cd warehouse && dbt show --select first_pass_crypto_subpopulation)
--
-- Le passage est désigné par son dump et son détecteur (par défaut, le premier passage) :
--     dbt show --select first_pass_crypto_subpopulation \
--         --vars '{dump_date: "2026-12-18", detector_version: "0.0.1-…"}'

with scanned as (
    select crate_name, crate_version
    from {{ ref('fct_population') }}
    where dump_date = date '{{ var("dump_date", "2026-12-11") }}'
        and detector_version = '{{ var("detector_version", "0.0.1-d42b62b2de08") }}'
        and is_scanned
),

levels as (
    select
        s.crate_name,
        bool_or(d.level = 'N1') as has_n1,
        bool_or(d.level = 'N2') as has_n2
    from scanned as s
    left join {{ ref('fct_detections') }} as d
        on d.crate_name = s.crate_name
        and d.crate_version = s.crate_version
        and d.detector_version = '{{ var("detector_version", "0.0.1-d42b62b2de08") }}'
    group by s.crate_name
)

select
    count(*) as scanned_crates,
    count(*) filter (where has_n1) as crates_with_n1,
    round(100.0 * count(*) filter (where has_n1) / count(*), 2) as pct_with_n1,
    count(*) filter (where has_n2) as crates_with_n2,
    round(100.0 * count(*) filter (where has_n2) / count(*), 2) as pct_with_n2,
    count(*) filter (where has_n2 and not coalesce(has_n1, false)) as crates_with_n2_without_n1
from levels
