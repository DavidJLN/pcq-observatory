-- Une détection par ligne, avec la classification de la base de son propre détecteur.
--
-- Aucun filtrage : toutes les détections restent, quelle que soit leur confiance (le cadrage
-- exclut tout seuil non calibré). La classification vient de dim_algorithm, jointe sur le
-- détecteur : si la base a reclassé un algorithme, les anciens scans gardent l'ancienne
-- classification. Jointure *externe* : une détection dont l'algorithme manque à la base
-- garde une classification nulle, que les tests signalent, au lieu d'être perdue.

select
    -- Identifiant stable : empreinte MD5 des colonnes qui font l'unicité d'une détection,
    -- sérialisées en JSON. Le JSON écrit `null` pour une valeur nulle, et nomme chaque champ :
    -- deux détections différentes ne peuvent pas donner le même texte (ce que permettrait une
    -- simple concaténation, où une valeur nulle disparaît). MD5 sert ici d'identifiant, pas
    -- de protection : aucune propriété cryptographique n'est attendue.
    md5(to_json(struct_pack(
        d.detector_version,
        d.crate_name,
        d.crate_version,
        d.algorithm_id,
        d.level,
        d.source_crate,
        d.location,
        d.line
    ))) as detection_id,
    d.detector_version,
    d.crate_name,
    d.crate_version,
    d.algorithm_id,
    a.classification,
    d.level,
    d.confidence,
    d.source_crate,
    d.location,
    d.line
from {{ ref('stg_detections') }} as d
left join {{ ref('dim_algorithm') }} as a
    on a.detector_version = d.detector_version
    and a.algorithm_id = d.algorithm_id
order by d.detector_version, d.crate_name, d.crate_version, d.algorithm_id, d.level
