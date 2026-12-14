-- Analyse : les crates vues par N1 et pas par N2 dans un passage, et pourquoi
-- (pipeline/README.md, « Ce que le passage dit, et ne dit pas » ; constats S1 et S2 de
-- l'audit, dont les chiffres avaient été comptés à la main).
--
--     (cd warehouse && dbt show --select first_pass_n1_without_n2 --limit 50)
--
-- Une ligne par crate, avec son explication, la première qui s'applique :
-- - `knowledge-base-crate` : la crate figure dans la base et implémente ses algorithmes, ce
--   que N2 ne voit pas (sa détection N1 a pour source la crate elle-même) ;
-- - `depends-on-rustls` : elle dépend de rustls, dont les algorithmes sont négociés à
--   l'exécution ;
-- - `unexplained` : ni l'un ni l'autre, à examiner.
-- Le décompte publié (16, 8, 5) est le nombre de lignes de chaque valeur de `reason`.
-- Mêmes variables que first_pass_crypto_subpopulation (dump_date, detector_version).

with detections as (
    select d.*
    from {{ ref('fct_population') }} as p
    inner join {{ ref('fct_detections') }} as d
        on d.crate_name = p.crate_name
        and d.crate_version = p.crate_version
        and d.detector_version = p.detector_version
    where p.dump_date = date '{{ var("dump_date", "2026-12-11") }}'
        and p.detector_version = '{{ var("detector_version", "0.0.1-d42b62b2de08") }}'
),

by_crate as (
    select
        crate_name,
        bool_or(level = 'N2') as has_n2,
        bool_or(level = 'N1' and source_crate = crate_name) as is_knowledge_base_crate,
        bool_or(level = 'N1' and source_crate = 'rustls') as depends_on_rustls,
        string_agg(distinct source_crate, ', ' order by source_crate)
            filter (where level = 'N1') as n1_sources
    from detections
    group by crate_name
    having bool_or(level = 'N1')
)

select
    crate_name,
    case
        when is_knowledge_base_crate then 'knowledge-base-crate'
        when depends_on_rustls then 'depends-on-rustls'
        else 'unexplained'
    end as reason,
    n1_sources
from by_crate
where not has_n2
order by reason, crate_name
