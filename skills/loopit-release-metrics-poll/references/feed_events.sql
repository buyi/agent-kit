WITH events AS (
    SELECT "#os" AS os, "#app_version" AS version, "$part_event" AS ev,
           {device_id} AS device,
           {arm_case} AS arm
           {fields}
    FROM v_event_3
    WHERE "$part_date" BETWEEN '{part_lo}' AND '{part_hi}'
      AND "#app_version" IN ({versions}) AND "#os" IN ('Android', 'iOS')
      AND "$part_event" IN ({event_types})
      AND lower(cast("#simulator" AS varchar)) = 'false'
      AND coalesce(lower(app_environment), '') NOT IN ('development','test','staging')
      AND date_add('second',cast((8-coalesce("#zone_offset",0))*3600 AS bigint),"#event_time") >= timestamp '{start}'
      AND date_add('second',cast((8-coalesce("#zone_offset",0))*3600 AS bigint),"#event_time") < timestamp '{end}'
)
