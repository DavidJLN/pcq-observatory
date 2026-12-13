-- L'historique : la transition du statut de chaque crate d'un dump au suivant.
--
-- Grain : (paire de dumps consécutifs, détecteur, crate, niveau). Règles (cadrage,
-- warehouse/README.md, « Historique ») :
-- - à détecteur constant : on ne compare un statut qu'à celui du même détecteur, sinon une
--   courbe mêlerait l'évolution de l'écosystème et celle de l'outil ;
-- - un niveau à la fois, comme le statut lui-même (N1 et N2 jamais fusionnés) ;
-- - les mouvements de population (entrée, sortie du top) ne sont pas des changements de
--   statut : une crate qui quitte le top n'a pas « perdu » sa cryptographie ;
-- - sans scan, pas de constat : « not-scanned » ne se compare à rien, ce qui évite de
--   compter comme « progrès » une nouvelle version simplement pas encore scannée.

-- Chaque dump et son suivant immédiat. lead() regarde la ligne suivante dans l'ordre des
-- dates : on ne saute jamais un dump, sinon une crate absente du dump intermédiaire
-- paraîtrait stable. Le dernier dump n'a pas de suivant et ne forme pas de paire.
with dump_pairs as (
    select
        dump_date as from_dump_date,
        lead(dump_date) over (order by dump_date) as to_dump_date
    from {{ ref('dim_dump') }}
    qualify to_dump_date is not null
),

before as (
    select pairs.from_dump_date, pairs.to_dump_date, status.*
    from dump_pairs as pairs
    inner join {{ ref('fct_crate_status') }} as status
        on status.dump_date = pairs.from_dump_date
),

after as (
    select pairs.from_dump_date, pairs.to_dump_date, status.*
    from dump_pairs as pairs
    inner join {{ ref('fct_crate_status') }} as status
        on status.dump_date = pairs.to_dump_date
),

-- Jointure externe complète : une crate présente d'un seul côté (entrée ou sortie du top)
-- garde sa ligne, avec l'autre côté nul. Une jointure interne la ferait disparaître.
-- La clé de jointure porte le détecteur et le niveau : c'est elle qui garantit qu'on ne
-- compare jamais deux détecteurs ni deux niveaux.
joined as (
    select
        coalesce(b.from_dump_date, a.from_dump_date) as from_dump_date,
        coalesce(b.to_dump_date, a.to_dump_date) as to_dump_date,
        coalesce(b.detector_version, a.detector_version) as detector_version,
        coalesce(b.crate_name, a.crate_name) as crate_name,
        coalesce(b.level, a.level) as level,
        b.crate_version as from_crate_version,
        a.crate_version as to_crate_version,
        b.status as from_status,
        a.status as to_status
    from before as b
    full outer join after as a
        on a.from_dump_date = b.from_dump_date
        and a.detector_version = b.detector_version
        and a.crate_name = b.crate_name
        and a.level = b.level
)

select
    from_dump_date,
    to_dump_date,
    detector_version,
    crate_name,
    level,
    from_crate_version,
    to_crate_version,
    from_status,
    to_status,
    -- Le premier cas vrai l'emporte. Les mouvements de population passent avant tout.
    case
        when from_status is null then 'entered'
        when to_status is null then 'exited'
        when 'not-scanned' in (from_status, to_status) then 'not-comparable'
        when from_status = to_status then 'unchanged'
        else 'changed'
    end as change_kind,
    -- Pour une entrée ou une sortie, une des versions est nulle et la comparaison aussi :
    -- « pas de version d'un côté » n'est ni « même version » ni « nouvelle version ».
    from_crate_version <> to_crate_version as is_version_changed
from joined
order by from_dump_date, detector_version, crate_name, level
