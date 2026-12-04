, by_device AS (
    SELECT os, version, arm, device,
           count_if(ev = 'p_exp') AS exp,
           count_if(ev = 'p_exp_ok') AS ok,
           count_if(ev = 'p_3s_slide') AS legacy_3s
    FROM events GROUP BY 1,2,3,4
), membership AS (
    SELECT *, count_if(arm IN ('v1','v2') AND exp > 0)
              OVER (PARTITION BY os, version, device) AS known_arms
    FROM by_device
)
SELECT os, version, IF(grouping(arm) = 1, 'all', arm) AS arm,
       sum(exp) AS exp, sum(ok) AS ok, sum(legacy_3s) AS legacy_3s,
       count(DISTINCT device) FILTER (WHERE exp > 0) AS devices,
       count(DISTINCT device) FILTER (WHERE known_arms = 2) AS shared_devices
FROM membership
GROUP BY GROUPING SETS ((os, version), (os, version, arm))
HAVING grouping(arm) = 1 OR (os = 'Android' AND version = {target})
