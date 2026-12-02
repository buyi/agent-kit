WITH params AS (
    SELECT date '{{start_day}}' AS start_day,
           timestamp '{{cutoff_local}}' AS cutoff,
           '{{version}}' AS target_version
),
events AS (
    SELECT "$part_event" AS kind, lower(trim("#distinct_id")) AS instance,
           date_trunc('second', date_add('second',
               cast((8 - coalesce("#zone_offset", 0)) * 3600 AS bigint), "#event_time")) AS at_local,
           "#os" AS os, "#app_version" AS version,
           CASE WHEN lower(trim("#account_id")) NOT IN
               ('', '0', 'null', 'none', 'unknown', 'undefined', '(null)', '00000000-0000-0000-0000-000000000000')
               THEN trim("#account_id") END AS account_uid,
           CASE WHEN lower(trim(user_id)) NOT IN
               ('', '0', 'null', 'none', 'unknown', 'undefined', '(null)', '00000000-0000-0000-0000-000000000000')
               THEN trim(user_id) END AS property_uid,
           success_stage, destination_kind, reason, stage, login_result
    FROM v_event_3 CROSS JOIN params
    WHERE "$part_date" BETWEEN cast(date_add('day', -2, start_day) AS varchar)
                           AND cast(date_add('day', 1, cast(cutoff AS date)) AS varchar)
      AND "$part_event" IN ('ta_app_install', 'loopit_login_success', 'u_login',
                            'session_restore', 'login_result_write_skip')
      AND coalesce(lower(cast("#simulator" AS varchar)), '') <> 'true'
      AND coalesce(lower(app_environment), '') NOT IN ('development', 'test', 'staging')
),
facts AS (
    SELECT e.*, cast(at_local AS date) AS day,
           coalesce(account_uid, property_uid) IS NOT NULL
               AND (account_uid IS NULL OR property_uid IS NULL OR account_uid = property_uid) AS valid_uid
    FROM events e CROSS JOIN params
    WHERE at_local >= cast(start_day AS timestamp) AND at_local < cutoff
),
first_installs AS (
    SELECT instance, day, min(at_local) AS anchor
    FROM facts WHERE kind = 'ta_app_install'
    GROUP BY instance, day
),
cohort AS (
    SELECT a.instance, a.day, a.anchor,
           CASE WHEN count(DISTINCT coalesce(f.os, '')) = 1 THEN
               CASE lower(trim(min(f.os))) WHEN 'ios' THEN 'iOS' WHEN 'iphone os' THEN 'iOS'
                    WHEN 'android' THEN 'Android' ELSE 'Unknown' END
               ELSE 'Unknown' END AS os
    FROM first_installs a JOIN facts f
      ON f.instance = a.instance AND f.at_local = a.anchor AND f.kind = 'ta_app_install'
    CROSS JOIN params
    GROUP BY a.instance, a.day, a.anchor, target_version
    HAVING count(DISTINCT coalesce(f.version, '')) = 1 AND min(f.version) = target_version
),
outcomes AS (
    SELECT c.instance, c.day, c.os,
           count_if(f.kind = 'loopit_login_success' AND f.valid_uid AND
               (f.success_stage = 'handshake' OR
                (f.success_stage = 'route' AND f.destination_kind IN ('tabs', 'onboarding', 'birthday_gate')))) > 0 AS new_success,
           count_if((f.kind = 'u_login' AND f.account_uid IS NOT NULL) OR
                    (f.kind = 'session_restore' AND f.valid_uid)) > 0 AS old_success,
           count_if(f.kind = 'login_result_write_skip' AND f.valid_uid AND
                    f.reason = 'restored_session' AND f.stage = 'user_login_emit' AND
                    f.login_result = 'success') > 0 AS restore_skip
    FROM cohort c LEFT JOIN facts f
      ON c.instance = f.instance AND c.day = f.day AND f.at_local >= c.anchor
    GROUP BY c.instance, c.day, c.os
)
SELECT cast(day AS varchar) AS day, os, count(*) AS installs,
       count_if(new_success OR restore_skip) AS new_compatible,
       count_if(old_success OR restore_skip) AS old_confirmed
FROM outcomes GROUP BY day, os ORDER BY day, os
