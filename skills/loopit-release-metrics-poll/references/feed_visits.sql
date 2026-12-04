, anchored AS (
    SELECT *,
           count_if(ev = 'p_exp') OVER (PARTITION BY os, version, device, game, view_id) AS view_exposures,
           min(IF(ev = 'p_exp', track_ms, NULL)) OVER same_view AS exposure_ms,
           min(IF(ev = 'p_exp', account_id, NULL)) OVER same_view AS exposure_account,
           min(IF(ev = 'p_exp', distinct_id, NULL)) OVER same_view AS exposure_distinct
    FROM events
    WINDOW same_view AS (PARTITION BY os, version, arm, device, game, view_id)
), scoped AS (
    SELECT *, ((exposure_distinct IS NOT NULL OR exposure_account IS NOT NULL)
               AND account_id IS NOT DISTINCT FROM exposure_account
               AND distinct_id IS NOT DISTINCT FROM exposure_distinct) AS same_owner
    FROM anchored
), business AS (
    SELECT *, min(IF(same_owner AND ev = 'p_exp_ok' AND track_ms >= exposure_ms, track_ms, NULL))
              OVER (PARTITION BY os, version, arm, device, game, view_id) AS ok_ms
    FROM scoped
), visits AS (
    SELECT os, version, arm, device, game, view_id,
           count_if(ev = 'p_exp') AS exp, max(view_exposures) AS view_exposures,
           min(exposure_ms) AS exposure_ms, min(ok_ms) AS ok_ms,
           min(track_ms) FILTER (WHERE ev = 'p_play' AND same_owner AND track_ms >= ok_ms) AS play_ms,
           min(track_ms) FILTER (WHERE ev = 'p_slide' AND slide_type IN ('slide_up','slide_down')
                                       AND track_ms >= exposure_ms) AS swipe_ms,
           count_if(ev = 'p_exp_ok' AND same_owner) AS ok_count,
           min(seconds) FILTER (WHERE ev = 'p_exp_ok' AND same_owner) AS wait_seconds,
           coalesce(min(load_type) FILTER (WHERE ev = 'p_exp'), 'unknown') AS load_type
    FROM business
    GROUP BY 1,2,3,4,5,6
    HAVING count_if(ev = 'p_exp') > 0
), qualified AS (
    SELECT *, (view_exposures = 1 AND device IS NOT NULL AND game IS NOT NULL AND view_id IS NOT NULL) AS eligible,
           (ok_count = 1 AND ok_ms IS NOT NULL) AS matched,
           IF(view_exposures = 1, load_type, 'unknown') AS exposure_mode,
           swipe_ms - exposure_ms AS swipe_delta
    FROM visits
), expanded AS (
    SELECT q.*, device_scope
    FROM qualified q
    CROSS JOIN UNNEST({device_scopes}) AS scopes(device_scope)
    WHERE device_scope = 'all' OR device IS DISTINCT FROM {excluded_device}
)
SELECT os, version, IF(grouping(arm) = 1, 'all', arm) AS arm,
       IF(grouping(exposure_mode) = 1, 'all', exposure_mode) AS mode, device_scope,
       sum(exp) AS exp, count_if(eligible) AS eligible,
       count_if(eligible AND swipe_delta < 1000) AS swipe_1s,
       count_if(eligible AND swipe_delta < 2000) AS swipe_2s,
       count_if(eligible AND swipe_delta < 3000) AS swipe_3s,
       count_if(eligible AND swipe_delta >= 1000 AND swipe_delta < 2000
                AND (ok_ms IS NULL OR ok_ms > swipe_ms)) AS second_no_ok,
       count_if(eligible AND swipe_delta >= 1000 AND swipe_delta < 2000
                AND ok_ms <= swipe_ms AND (play_ms IS NULL OR play_ms > swipe_ms)) AS second_ok_no_play,
       count_if(eligible AND swipe_delta >= 1000 AND swipe_delta < 2000
                AND ok_ms <= swipe_ms AND play_ms <= swipe_ms) AS second_ok_play,
       count_if(eligible AND matched) AS matched_ok,
       count_if(eligible AND matched AND wait_seconds BETWEEN 0 AND 3) AS within_3s
FROM expanded
GROUP BY GROUPING SETS (
    (os, version, device_scope), (os, version, device_scope, arm),
    (os, version, device_scope, arm, exposure_mode)
)
HAVING grouping(arm) = 1 OR (os = 'Android' AND version = {target})
