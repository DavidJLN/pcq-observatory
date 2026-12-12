-- Population de chaque dump de crates.io : une ligne par crate et par dump.
-- Couche staging : on renomme et on type, sans règle métier.

select
    -- Le dump est horodaté en UTC à la nanoseconde ; DuckDB garde la microseconde, ce qui
    -- suffit pour distinguer deux dumps (publiés à un jour d'intervalle).
    dump::timestamptz as dump_at,
    -- Le jour est pris en UTC explicitement : un `timestamptz` converti en `date` utilise le
    -- fuseau de la session (celui de la machine), et un dump de 23 h 30 UTC tomberait au
    -- lendemain à Paris. Le jour UTC est aussi celui du nom de l'instantané (pipeline).
    (dump::timestamptz at time zone 'UTC')::date as dump_date,
    rank,
    crate as crate_name,
    version as crate_version,
    checksum,
    recent_downloads
from {{ source('pipeline', 'populations') }}
