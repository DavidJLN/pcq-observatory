-- Les crates vérifiées, une par ligne, dans l'ordre des téléchargements : de quoi refaire à la
-- main tous les autres comptes du rapport.
select
    v.rank,
    v.crate,
    v.version,
    v.recent_downloads,
    v.role,
    v.missed,
    -- Sans algorithme, `list` donne NULL : on veut une liste vide.
    coalesce(
        list(a.algorithm_id order by a.algorithm_id) filter (where not a.is_uncertain), []
    ) as algorithms,
    coalesce(
        list(a.algorithm_id order by a.algorithm_id) filter (where a.is_uncertain), []
    ) as uncertain
from verified as v
left join verified_algorithms as a using (crate, version)
group by v.rank, v.crate, v.version, v.recent_downloads, v.role, v.missed
order by v.rank
