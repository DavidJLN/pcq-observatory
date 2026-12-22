-- Pour chaque rôle, le nombre de crates vérifiées qui touchent chaque classe d'algorithmes.
--
-- Une crate compte dans toutes les classes qu'elle touche : les colonnes ne s'additionnent pas.
-- Les algorithmes incertains ne comptent pas. Un hybride compte comme post-quantique.
with classes as (
    select
        role,
        crate,
        bool_or(classification = 'quantum-vulnerable') as vulnerable,
        bool_or(classification in ('quantum-resistant', 'hybrid')) as post_quantum,
        bool_or(classification = 'classically-broken') as broken,
        bool_or(classification = 'quantum-weakened') as weakened
    from verified_algorithms
    where not is_uncertain
    group by all
)

select
    role,
    count(*) as crates,
    count(*) filter (where vulnerable) as quantum_vulnerable,
    count(*) filter (where post_quantum) as post_quantum,
    count(*) filter (where vulnerable and not post_quantum) as vulnerable_without_post_quantum,
    count(*) filter (where broken) as classically_broken,
    count(*) filter (where weakened) as quantum_weakened,
    count(*) filter (where not (vulnerable or post_quantum or broken or weakened))
        as only_safe_symmetric
from classes
group by role
order by role
