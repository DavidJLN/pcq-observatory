-- Nombre de crates par statut, pour chaque dump, détecteur et niveau (tableau de bord,
-- « État du dernier passage » et évolution).
--
-- Règles reprises de l'entrepôt (warehouse/README.md) :
-- - N1 et N2 restent séparés : une ligne par niveau, jamais de total des deux ;
-- - le dénominateur est toute la population du dump, crates non scannées comprises
--   (`not-scanned` est un statut parmi les autres, pas une ligne retirée) ;
-- - chaque statut du catalogue (seed crate_statuses) figure à chaque niveau, avec 0 s'il
--   n'est pas observé : les graphiques gardent les mêmes catégories d'un dump à l'autre.

with passes as (
    -- Les combinaisons (dump, détecteur, niveau) présentes dans l'entrepôt.
    select distinct dump_date, detector_version, level
    from fct_crate_status
),

counts as (
    select dump_date, detector_version, level, status, count(*) as crate_count
    from fct_crate_status
    group by all
)

select
    p.dump_date,
    p.detector_version,
    p.level,
    s.status,
    s.urgency_rank,
    s.label,
    coalesce(c.crate_count, 0) as crate_count,
    -- Somme sur la fenêtre (dump, détecteur, niveau) : la taille de la population. Le cast
    -- ramène la somme (entier 128 bits dans DuckDB) à un entier ordinaire.
    cast(
        sum(coalesce(c.crate_count, 0))
            over (partition by p.dump_date, p.detector_version, p.level)
        as bigint
    ) as population_count
from passes as p
cross join crate_statuses as s
left join counts as c
    on c.dump_date = p.dump_date
    and c.detector_version = p.detector_version
    and c.level = p.level
    and c.status = s.status
-- `not-scanned` n'a pas de rang d'urgence : `nulls last` le range après les autres.
order by p.dump_date, p.detector_version, p.level, s.urgency_rank nulls last, s.status
