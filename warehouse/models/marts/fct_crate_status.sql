-- Le statut post-quantique de chaque crate, par dump, détecteur et niveau de détection.
--
-- Règles (cadrage, warehouse/README.md) :
-- - un statut par niveau, jamais fusionné : N1 (dépendances) dit une *exposition*, N2 (code
--   source) un *usage*, et leurs précisions mesurées diffèrent ;
-- - aucun seuil de confiance : toute détection compte ; la plus forte confiance de chaque
--   classe reste visible, pour savoir sur quoi un statut repose ;
-- - la classe la plus urgente prime (ordre de la seed crate_statuses) ;
-- - les statuts disent ce qui est *détecté*, jamais un verdict (« prête », « sans crypto »).

-- Une ligne par niveau : chaque niveau a son statut, même sans aucune détection.
with levels as (
    {% for level in var('levels') %}
    select '{{ level }}' as level {% if not loop.last %} union all {% endif %}
    {% endfor %}
),

-- Par scan et par niveau : combien de détections, et la plus forte confiance de chaque
-- classe (nulle si la classe n'est pas détectée). Le post-quantique réunit les classes
-- quantum-resistant et hybrid.
classes as (
    select
        detector_version,
        crate_name,
        crate_version,
        level,
        count(*) as detection_count,
        max(confidence) filter (where classification = 'classically-broken')
            as classically_broken_max_confidence,
        max(confidence) filter (where classification = 'quantum-vulnerable')
            as quantum_vulnerable_max_confidence,
        max(confidence) filter (where classification in ('quantum-resistant', 'hybrid'))
            as post_quantum_max_confidence,
        max(confidence) filter (where classification = 'quantum-weakened')
            as quantum_weakened_max_confidence,
        max(confidence) filter (where classification = 'quantum-safe-symmetric')
            as quantum_safe_symmetric_max_confidence
    from {{ ref('fct_detections') }}
    group by all
),

-- Toute la population (dénominateur), croisée avec les niveaux. Les détections se
-- rattachent par détecteur et par version : ni l'ancienne version d'une crate, ni un autre
-- détecteur ne prêtent les leurs.
crate_levels as (
    select
        p.dump_date,
        p.detector_version,
        p.crate_name,
        p.crate_version,
        l.level,
        p.is_scanned,
        case when p.is_scanned then coalesce(c.detection_count, 0) end as detection_count,
        c.classically_broken_max_confidence,
        c.quantum_vulnerable_max_confidence,
        c.post_quantum_max_confidence,
        c.quantum_weakened_max_confidence,
        c.quantum_safe_symmetric_max_confidence
    from {{ ref('fct_population') }} as p
    cross join levels as l
    left join classes as c
        on c.detector_version = p.detector_version
        and c.crate_name = p.crate_name
        and c.crate_version = p.crate_version
        and c.level = l.level
)

select
    dump_date,
    detector_version,
    crate_name,
    crate_version,
    level,
    -- La règle de priorité : le premier cas vrai donne le statut. L'ordre suit urgency_rank
    -- dans la seed crate_statuses.
    case
        -- Pas de scan : aucun constat, à ne pas confondre avec « aucune crypto détectée ».
        when not is_scanned then 'not-scanned'
        when classically_broken_max_confidence is not null then 'classically-broken'
        when quantum_vulnerable_max_confidence is not null
            and post_quantum_max_confidence is null then 'vulnerable-without-pq'
        when quantum_vulnerable_max_confidence is not null then 'vulnerable-with-pq'
        -- Un risque, même modéré (AES-128), prime sur une bonne nouvelle (ML-KEM).
        when quantum_weakened_max_confidence is not null then 'weakened-symmetric'
        when post_quantum_max_confidence is not null then 'pq-without-vulnerable'
        when quantum_safe_symmetric_max_confidence is not null then 'safe-symmetric-only'
        when detection_count = 0 then 'no-crypto-detected'
        -- Pas de `else` : une détection d'une classe que la règle ne connaît pas (ajoutée à
        -- la base sans mettre la règle à jour) ne correspond à aucun cas, et le statut est
        -- nul. Le test not_null fait alors échouer le build, au lieu qu'un `else` la range
        -- en silence dans un statut faux.
    end as status,
    is_scanned,
    detection_count,
    classically_broken_max_confidence,
    quantum_vulnerable_max_confidence,
    post_quantum_max_confidence,
    quantum_weakened_max_confidence,
    quantum_safe_symmetric_max_confidence
from crate_levels
order by dump_date, detector_version, crate_name, level
