-- Une crate par ligne : toute crate entrée au moins une fois dans la population.
-- Une crate qui en sort reste là : ses scans passés doivent toujours se relier à elle.

select
    crate_name,
    min(dump_date) as first_seen_dump_date,
    max(dump_date) as last_seen_dump_date,
    count(*) as dump_count
from {{ ref('stg_populations') }}
group by crate_name
order by crate_name
