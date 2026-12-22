-- Les grands nombres du rapport, sur une ligne.
--
-- `verified` est un minimum : un algorithme sans constante ni nom reconnaissable a pu échapper
-- à la recherche ciblée. `sample_*` : crates tirées au hasard parmi celles sans détection.
select
    e.dump_date,
    e.census_detector,
    e.detector_version,
    (select count(*) from passes where detector_version = e.detector_version) as population_count,
    (
        select count(*) from passes
        where detector_version = e.census_detector and detection_count > 0
    ) as detected_by_census,
    (
        select count(*) from passes
        where detector_version = e.detector_version and detection_count > 0
    ) as detected_now,
    (select count(*) from verified) as verified,
    (select count(*) from verified where missed) as missed,
    (select count(*) from verified where role = 'provides') as provides,
    (select count(*) from verified where role = 'uses') as uses,
    (select count(*) from verified where role = 'none') as no_crypto,
    -- Bibliothèques C ou assembleur embarquées, hors du champ du détecteur : à part.
    (select count(*) from embedded_c) as embedded_c,
    (select count(*) from undetected_sample) as sample_size,
    (select count(*) from undetected_sample where has_crypto) as sample_with_crypto
from edition as e
