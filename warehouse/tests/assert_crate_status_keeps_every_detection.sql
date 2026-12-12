-- Test singulier : les détections réparties par niveau dans fct_crate_status redonnent le
-- total du scan dans fct_population. Rien n'est perdu (un niveau oublié dans la variable
-- `levels`, une jointure trop stricte) ni compté deux fois.

with by_status as (
    select dump_date, detector_version, crate_name, sum(detection_count) as detections
    from {{ ref('fct_crate_status') }}
    where is_scanned
    group by all
)

select
    p.dump_date,
    p.detector_version,
    p.crate_name,
    p.detection_count as scan_detections,
    s.detections as status_detections
from {{ ref('fct_population') }} as p
left join by_status as s using (dump_date, detector_version, crate_name)
where p.is_scanned and p.detection_count is distinct from s.detections
