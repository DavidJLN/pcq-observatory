-- Analyse : le bilan des transitions de statut entre deux dumps consécutifs, par niveau
-- (warehouse/README.md, « Premier constat »).
--
--     (cd warehouse && dbt show --select status_transitions_summary)
--
-- Variables : `to_dump_date` (le dump d'arrivée, par défaut le 2026-12-12) et
-- `detector_version`. Les crates entrées et sorties sont nommées : un mouvement de
-- population se vérifie crate par crate.

select
    level,
    change_kind,
    count(*) as crates,
    count(*) filter (where is_version_changed) as with_new_version,
    case
        when change_kind in ('entered', 'exited')
            then string_agg(crate_name, ', ' order by crate_name)
    end as crate_names
from {{ ref('fct_status_transitions') }}
where to_dump_date = date '{{ var("to_dump_date", "2026-12-12") }}'
    and detector_version = '{{ var("detector_version", "0.0.1-d42b62b2de08") }}'
group by level, change_kind
order by level, change_kind
