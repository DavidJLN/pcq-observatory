-- Analyse : ce que N2 voit dans un passage, algorithme par algorithme, en nombre de crates
-- (pipeline/README.md, « Résultats du passage complet »).
--
--     (cd warehouse && dbt show --select first_pass_n2_algorithms --limit 20)
--
-- Mêmes variables que first_pass_crypto_subpopulation (dump_date, detector_version).

select
    d.algorithm_id,
    d.classification,
    count(distinct d.crate_name) as crates
from {{ ref('fct_population') }} as p
inner join {{ ref('fct_detections') }} as d
    on d.crate_name = p.crate_name
    and d.crate_version = p.crate_version
    and d.detector_version = p.detector_version
where p.dump_date = date '{{ var("dump_date", "2026-12-11") }}'
    and p.detector_version = '{{ var("detector_version", "0.0.1-d42b62b2de08") }}'
    and d.level = 'N2'
group by d.algorithm_id, d.classification
order by crates desc, d.algorithm_id
