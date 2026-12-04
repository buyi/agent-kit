, installation_tags AS (
    SELECT o.instance, o.day, o.success, f.install_arm
    FROM outcomes o JOIN windows ON o.anchor >= lo AND o.anchor < hi
    JOIN facts f ON f.instance=o.instance AND f.day=o.day AND f.at_local=o.anchor
                AND f.kind='ta_app_install'
    WHERE o.os='Android'
), attributed AS (
    SELECT instance,day,success,IF(min(install_arm)=max(install_arm),min(install_arm),'unknown') AS arm
    FROM installation_tags GROUP BY 1,2,3
)
SELECT 'Android' AS os,{target} AS version,IF(grouping(arm)=1,'all',arm) AS arm,
       count(*) AS installs,count_if(success) AS login_ok
FROM attributed GROUP BY GROUPING SETS ((arm), ())
