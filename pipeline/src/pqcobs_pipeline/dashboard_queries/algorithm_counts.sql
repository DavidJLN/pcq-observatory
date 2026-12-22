-- Nombre de crates où chaque algorithme est détecté au dernier passage, pour chaque niveau
-- (tableau de bord, page « Algorithmes »).
--
-- Un seul passage, contrairement à status_counts.sql : c'est le seul que la page affiche, et
-- toute la base de connaissances y figure (~70 algorithmes par niveau). Tout garder ferait
-- grossir un fichier commité et téléchargé par chaque visiteur, dump après dump.
--
-- Règles reprises de l'entrepôt (warehouse/README.md) et de status_counts.sql :
-- - N1 et N2 restent séparés : une ligne par niveau ;
-- - on compte des crates, pas des détections : une crate qui désigne RSA à dix endroits de
--   son code compte pour une ;
-- - une détection ne compte que pour la version retenue par le dump (fct_population) : une
--   version n'hérite pas du scan d'une autre ;
-- - chaque algorithme de la base du détecteur figure à chaque niveau, avec 0 s'il n'est pas
--   détecté : l'absence d'un algorithme post-quantique est un constat ;
-- - aucun seuil de confiance (le cadrage exclut tout seuil non calibré) : la précision du
--   niveau, affichée à côté, dit ce que vaut une détection.

with latest_pass as (
    -- Même choix que la page (`selectLatestPass`, dashboard/src/data/latestPass.ts) : le dump
    -- le plus récent, puis le détecteur qui en a scanné le plus de crates (un détecteur neuf,
    -- au scan partiel, ne remplace pas des chiffres complets), puis la plus grande version.
    -- dashboard/src/data/published.test.ts vérifie que les deux choix s'accordent.
    select dump_date, detector_version
    from fct_crate_status
    group by all
    order by
        dump_date desc,
        count(*) filter (where status <> 'not-scanned') desc,
        detector_version desc
    limit 1
),

passes as (
    -- Les niveaux de ce passage.
    select distinct dump_date, detector_version, level
    from fct_crate_status
    inner join latest_pass using (dump_date, detector_version)
),

population as (
    select dump_date, detector_version, count(*) as population_count
    from fct_population
    group by all
),

detected as (
    -- Une ligne par (dump, détecteur, niveau, algorithme, crate) : le `distinct` ramène les
    -- détections multiples d'une crate à une seule.
    select distinct p.dump_date, d.detector_version, d.level, d.algorithm_id, d.crate_name
    from fct_detections as d
    inner join fct_population as p
        on p.detector_version = d.detector_version
        and p.crate_name = d.crate_name
        and p.crate_version = d.crate_version
),

counts as (
    select dump_date, detector_version, level, algorithm_id, count(*) as crate_count
    from detected
    group by all
)

select
    p.dump_date,
    p.detector_version,
    p.level,
    a.algorithm_id,
    a.algorithm_name,
    a.family,
    a.primitive,
    a.classification,
    coalesce(c.crate_count, 0) as crate_count,
    pop.population_count
from passes as p
-- La base de connaissances du détecteur de ce passage (dim_algorithm garde celle de chaque
-- détecteur) : un passage se lit avec la classification de son propre détecteur.
inner join dim_algorithm as a
    on a.detector_version = p.detector_version
inner join population as pop
    on pop.dump_date = p.dump_date
    and pop.detector_version = p.detector_version
left join counts as c
    on c.dump_date = p.dump_date
    and c.detector_version = p.detector_version
    and c.level = p.level
    and c.algorithm_id = a.algorithm_id
order by p.dump_date, p.detector_version, p.level, crate_count desc, a.algorithm_id
