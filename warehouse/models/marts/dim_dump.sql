-- Un dump de crates.io par ligne. C'est l'axe du temps de l'entrepôt : l'historique se lit
-- dump après dump.

select
    dump_date,
    dump_at,
    count(*) as crate_count
from {{ ref('stg_populations') }}
group by dump_date, dump_at
order by dump_date
