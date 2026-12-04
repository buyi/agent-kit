, exposure_modes AS (
    SELECT os, version, device, game, view_id, min(arm) AS exposure_arm,
           IF(count(*) = 1, min(load_type), 'unknown') AS exposure_mode,
           count(DISTINCT arm) AS arm_count
    FROM events
    WHERE ev = 'p_exp' AND device IS NOT NULL AND game IS NOT NULL AND view_id IS NOT NULL
    GROUP BY 1,2,3,4,5
), successes AS (
    SELECT s.os, s.version,
           IF(e.arm_count > 1 OR e.exposure_arm <> s.arm, 'unknown', s.arm) AS arm,
           coalesce(e.exposure_mode, 'unknown') AS load_type,
           s.seconds, s.start_seconds
    FROM events s LEFT JOIN exposure_modes e
        ON (s.os,s.version,s.device,s.game,s.view_id) = (e.os,e.version,e.device,e.game,e.view_id)
    WHERE s.ev = 'p_exp_ok'
),
samples AS (
    SELECT os,version,arm,load_type,clock,IF(clock='load_time',seconds,start_seconds) AS sec
    FROM successes CROSS JOIN UNNEST(ARRAY['load_time','start_duration']) t(clock)
), hist AS (
    SELECT os,version,IF(grouping(arm)=1,'all',arm) AS arm,
           IF(grouping(load_type)=1,'all',load_type) AS mode,clock,sec,count(*) AS freq
    FROM samples
    WHERE sec >= 0 AND is_finite(sec)
    GROUP BY GROUPING SETS (
        (os,version,clock,sec), (os,version,arm,clock,sec),
        (os,version,load_type,clock,sec), (os,version,arm,load_type,clock,sec)
    )
    HAVING (grouping(arm)=1 OR (os='Android' AND version={target}))
       AND (grouping(load_type)=1 OR clock='load_time')
), ranked AS (
    SELECT *, sum(freq) OVER (PARTITION BY os,version,arm,mode,clock) AS n,
           sum(freq) OVER (PARTITION BY os,version,arm,mode,clock ORDER BY sec ROWS UNBOUNDED PRECEDING) AS cumul
    FROM hist
)
SELECT os,version,arm,mode,clock,max(n) AS n,
       min(sec) FILTER (WHERE cumul*100 >= n*50) AS p50_seconds,
       min(sec) FILTER (WHERE cumul*100 >= n*95) AS p95_seconds,
       sum(IF(sec>3,freq,0)) AS above_3s
FROM ranked GROUP BY 1,2,3,4,5
