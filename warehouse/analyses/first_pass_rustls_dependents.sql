-- Analyse : les crates d'un passage qui dépendent directement de rustls, d'après N1
-- (pipeline/README.md, « Post-quantique » ; constat S2 de l'audit).
--
--     (cd warehouse && dbt show --select first_pass_rustls_dependents --limit 50)
--
-- rustls lui-même n'est pas compté : il implémente ces algorithmes, il n'en dépend pas.
-- Mêmes variables que first_pass_crypto_subpopulation (dump_date, detector_version).

select distinct d.crate_name
from {{ ref('fct_population') }} as p
inner join {{ ref('fct_detections') }} as d
    on d.crate_name = p.crate_name
    and d.crate_version = p.crate_version
    and d.detector_version = p.detector_version
where p.dump_date = date '{{ var("dump_date", "2026-12-11") }}'
    and p.detector_version = '{{ var("detector_version", "0.0.1-d42b62b2de08") }}'
    and d.level = 'N1'
    and d.source_crate = 'rustls'
    and d.crate_name <> 'rustls'
order by d.crate_name
