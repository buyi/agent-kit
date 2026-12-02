WITH windows (win, lo, hi) AS (VALUES {windows}),
events AS (
    SELECT lower(trim("#distinct_id")) AS instance, "$part_event" AS kind,
           date_trunc('second', date_add('second', cast((8-coalesce("#zone_offset",0))*3600 AS bigint), "#event_time")) AS at_local,
           "#os" AS os, "#app_version" AS version,
           CASE WHEN lower(trim("#account_id")) NOT IN ({invalid}) THEN trim("#account_id") END AS account_uid,
           CASE WHEN lower(trim(user_id)) NOT IN ({invalid}) THEN trim(user_id) END AS property_uid,
           success_stage, destination_kind, reason, stage, login_result
    FROM v_event_3
    WHERE "$part_date" BETWEEN '{part_lo}' AND '{part_hi}'
      AND "$part_event" IN ('ta_app_install','loopit_login_success','login_result_write_skip')
      AND lower(trim("#distinct_id")) NOT IN ({invalid})
      AND coalesce(lower(cast("#simulator" AS varchar)),'') <> 'true'
      AND coalesce(lower(app_environment),'') NOT IN ('development','test','staging')
), facts AS (
    SELECT *, cast(at_local AS date) AS day,
           coalesce(property_uid,account_uid) IS NOT NULL AND
           (property_uid IS NULL OR account_uid IS NULL OR property_uid=account_uid) AS valid_uid
    FROM events WHERE at_local >= timestamp '{anchor_day}' AND at_local < timestamp '{cutoff}'
), anchors AS (
    SELECT instance, day, min(at_local) AS anchor
    FROM facts WHERE kind='ta_app_install' GROUP BY 1,2
), cohort AS (
    SELECT a.instance, a.day, a.anchor, min(f.version) AS version,
           CASE WHEN count(DISTINCT coalesce(f.os,''))>1 THEN 'Unknown'
                WHEN lower(trim(min(f.os))) IN ('ios','iphone os') THEN 'iOS'
                WHEN lower(trim(min(f.os)))='android' THEN 'Android' ELSE 'Unknown' END AS os
    FROM anchors a JOIN facts f ON f.instance=a.instance AND f.at_local=a.anchor AND f.kind='ta_app_install'
    GROUP BY 1,2,3
    HAVING count(DISTINCT coalesce(f.version,''))=1 AND min(f.version) IN ({versions})
), outcomes AS (
    SELECT c.instance,c.day,c.anchor,c.os,c.version,
           count_if(f.valid_uid AND (
               (f.kind='loopit_login_success' AND (f.success_stage='handshake' OR
                   (f.success_stage='route' AND f.destination_kind IN ('tabs','onboarding','birthday_gate'))))
               OR (f.kind='login_result_write_skip' AND f.reason='restored_session'
                   AND f.stage='user_login_emit' AND f.login_result='success')
           ))>0 AS success
    FROM cohort c LEFT JOIN facts f ON f.instance=c.instance AND f.day=c.day AND f.at_local>=c.anchor
    GROUP BY 1,2,3,4,5
)
SELECT win, os, version, count_if(success) AS login_ok, count(*) AS installs
FROM outcomes JOIN windows ON anchor>=lo AND anchor<hi GROUP BY 1,2,3
