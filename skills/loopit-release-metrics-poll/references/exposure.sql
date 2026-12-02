WITH windows (win, lo, hi) AS (VALUES {windows}),
events AS (
    SELECT "#os" AS os, "#app_version" AS version, "$part_event" AS kind,
           date_add('second', cast((8-coalesce("#zone_offset",0))*3600 AS bigint), "#event_time") AS at_local
    FROM v_event_3
    WHERE "$part_date" BETWEEN '{part_lo}' AND '{part_hi}'
      AND "$part_event" IN ('p_exp', 'p_exp_ok') AND "#app_version" IN ({versions})
      AND "#os" IN ('Android', 'iOS')
      AND lower(cast("#simulator" AS varchar)) = 'false'
      AND coalesce(lower(app_environment),'') NOT IN ('development','test','staging')
)
SELECT win, os, version, count_if(kind='p_exp_ok') AS ok, count_if(kind='p_exp') AS exp
FROM events JOIN windows ON at_local >= lo AND at_local < hi
GROUP BY 1,2,3
