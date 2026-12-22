-- Pour chaque algorithme du catalogue, combien de crates vérifiées le fournissent et combien
-- l'utilisent. Ceux qu'on ne trouve nulle part restent, avec 0 : l'absence d'un algorithme
-- post-quantique est un constat.
select
    d.algorithm_id,
    d.algorithm_name,
    d.family,
    d.classification,
    count(a.crate) filter (where a.role = 'provides') as provided_by,
    count(a.crate) filter (where a.role = 'uses') as used_by
from dim_algorithm as d
inner join edition as e using (detector_version)
left join verified_algorithms as a
    on a.algorithm_id = d.algorithm_id
    and not a.is_uncertain
group by all
order by d.classification, used_by desc, provided_by desc, d.algorithm_id
