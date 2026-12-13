-- Test singulier : chaque ligne de fct_crate_status d'un dump se retrouve une fois et une
-- seule dans ses transitions, comme côté « avant » (vers le dump suivant) et comme côté
-- « après » (depuis le dump précédent). Rien n'est perdu (une jointure interne ferait
-- disparaître entrées et sorties) ni dupliqué (une clé de jointure incomplète).
-- Le premier dump n'a pas de côté « après », le dernier pas de côté « avant ».

-- Dagster (dagster-dbt) rattache ce test, qui lit plusieurs modèles, à celui qu'il
-- protège : il s'affiche comme un contrôle (asset check) de fct_status_transitions.
{{ config(meta={'dagster': {'ref': {'name': 'fct_status_transitions'}}}) }}

with status_rows as (
    select dump_date, detector_version, level, count(*) as status_count
    from {{ ref('fct_crate_status') }}
    group by all
),

as_before as (
    select from_dump_date as dump_date, detector_version, level, count(*) as n
    from {{ ref('fct_status_transitions') }}
    where from_status is not null
    group by all
),

as_after as (
    select to_dump_date as dump_date, detector_version, level, count(*) as n
    from {{ ref('fct_status_transitions') }}
    where to_status is not null
    group by all
),

bounds as (
    select min(dump_date) as first_dump, max(dump_date) as last_dump
    from {{ ref('dim_dump') }}
)

select s.*, b.n as before_count, a.n as after_count
from status_rows as s
cross join bounds
left join as_before as b using (dump_date, detector_version, level)
left join as_after as a using (dump_date, detector_version, level)
where (s.dump_date < bounds.last_dump and b.n is distinct from s.status_count)
    or (s.dump_date > bounds.first_dump and a.n is distinct from s.status_count)
