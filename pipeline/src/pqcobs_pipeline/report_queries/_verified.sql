-- Vues communes aux requêtes du rapport.

-- La population de l'édition, vue par ses deux détecteurs (une ligne par crate et détecteur).
create view passes as
select
    p.detector_version,
    p.crate_name as crate,
    p.crate_version as version,
    p.rank,
    p.recent_downloads,
    p.is_scanned,
    p.detection_count
from fct_population as p
inner join edition as e
    on p.dump_date = e.dump_date
    and p.detector_version in (e.census_detector, e.detector_version);

-- Les crates sur lesquelles porte le rapport : celles que le détecteur du recensement avait
-- signalées, et celles qu'il avait ratées (fiches `missed`). La jointure sur la version exacte
-- écarte les fiches faites pour un autre dump.
--
-- Le rôle vient de la fiche, pas du détecteur :
-- - `none` : aucun algorithme constaté, quelle que soit la catégorie (une bibliothèque dont
--   tout est derrière une feature optionnelle ne fournit rien par défaut) ;
-- - `provides` : la crate est une bibliothèque de cryptographie ;
-- - `uses` : toutes les autres.
create view verified as
select
    p.crate,
    p.version,
    p.rank,
    p.recent_downloads,
    l.missed is not null as missed,
    case
        when not exists (
            select 1
            from label_algorithms as a
            where a.crate = l.crate and a.version = l.version and not a.is_uncertain
        ) then 'none'
        when l.category = 'crypto-library' then 'provides'
        else 'uses'
    end as role
from labels as l
inner join passes as p using (crate, version)
inner join edition as e
    on p.detector_version = e.census_detector
where p.detection_count > 0 or l.missed = e.dump_date;

-- Leurs algorithmes, avec la classification de la base du détecteur actuel. `left join` : un
-- algorithme inconnu ressort avec une classification nulle, et l'export s'arrête.
create view verified_algorithms as
select v.crate, v.version, v.role, a.algorithm_id, a.is_uncertain, d.classification
from verified as v
inner join label_algorithms as a using (crate, version)
cross join edition as e
left join dim_algorithm as d
    on d.detector_version = e.detector_version
    and d.algorithm_id = a.algorithm_id;
