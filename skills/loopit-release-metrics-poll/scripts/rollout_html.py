"""Render the statistics and optional analyst decision from one rollout snapshot."""
from datetime import datetime
from html import escape


def fmt(value, digits=0):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}"


def rate(n, d, scale=100, digits=2):
    if n is None or d is None:
        return "—"
    if not d:
        return f"{fmt(n)}/0（无样本）"
    unit = "%" if scale == 100 else "/万"
    return f"{fmt(n)}/{fmt(d)}（{n * scale / d:.{digits}f}{unit}）"


def table(title, columns, rows, note=""):
    cells = "".join("<th>" + escape(value) + "</th>" for value in columns)
    body = []
    for row in rows:
        body.append("<tr>" + "".join("<td>" + escape(str(value)) + "</td>" for value in row) + "</tr>")
    if not body:
        body.append(f'<tr><td colspan="{len(columns)}">没有返回数据行，见来源状态。</td></tr>')
    return ("<section><h2>" + escape(title) + "</h2><p>" + escape(note) + "</p>"
            + "<div><table><thead><tr>" + cells + "</tr></thead><tbody>" + "".join(body)
            + "</tbody></table></div></section>")


def render(data, summary):
    target = data["target"]
    title = f"Loopit {target}" + (f" 对比 {data['compare']}" if data["compare"] else "") + " 灰度观察"
    window = [datetime.fromisoformat(v).strftime("%Y-%m-%d %H:%M") for v in data["window"]]
    out = ["<!doctype html><html lang='zh-CN'><meta charset='utf-8'><meta name='viewport' "
           "content='width=device-width,initial-scale=1'><title>" + escape(title) + "</title>",
           """<style>
body{font:15px/1.55 system-ui,sans-serif;color:#17232a;max-width:1280px;margin:auto;padding:24px}
h1{font-size:1.65rem}h2{font-size:1.16rem;margin-top:1.8rem}p{color:#40545c}li{margin:.4em 0}
section>div{overflow:auto}table{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:.88rem}
td,th{padding:.43rem .7rem;border-bottom:1px solid #d7e0e4;text-align:right;white-space:nowrap}
th{background:#ecf2f4}td:first-child,th:first-child{text-align:left}
</style><main>""", "<h1>" + escape(title) + "</h1>",
           "<p>北京时间 " + " 至 ".join(window) + "（截止时刻不含）</p>"]
    if summary:
        out.append("<h2>放量判断</h2><strong>" + escape(summary["verdict"]) + "</strong><ol>"
                   + "".join("<li>" + escape(s) + "</li>" for s in summary["insights"]) + "</ol><p>"
                   + escape(summary["next_check"]) + "</p>")
    else:
        out.append("<p>当前为数据快照，尚未填写放量判断。</p>")
    src = data["sources"]
    errors = [(source + "/" + label, msg) for source, rec in src.items()
              for label, msg in rec["errors"].items()]
    if errors:
        out.append(table("部分来源未完成", ["查询", "原因"], errors, "本次已取得的结果保留，缺测项显示为 —。"))
    sections = {k: v for rec in src.values() for k, v in rec["sections"].items()}
    exp_rows = sections.get("exposure", [])
    swipes = sections.get("swipes", [])
    base_exp = {(r["version"], r["os"]): r for r in exp_rows if r["arm"] == "all"}
    base_sw = {(r["version"], r["os"]): r for r in swipes
               if (r["arm"], r["mode"], r["device_scope"]) == ("all", "all", "all")}
    base = {(r["version"], r["os"]): r for r in sections.get("versions", [])}
    headers = ["指标"]
    columns = [["曝光用户数（UV）", "曝光设备数", "OK/EXP", "首互动后3秒划走/EXP", "曝光后3秒首划/EXP",
                "崩溃会话/会话", "前台ANR/万会话", "后台ANR", "未知ANR", "新装当日登录"]]
    for os_name in ("Android", "iOS"):
        for v in filter(None, (target, data["compare"])):
            key = (v, os_name)
            b = base.get(key, {})
            exp, login, crash, anr = (b.get(k, {}) for k in ("exposure", "login", "crash", "anr"))
            e, s = base_exp.get(key, {}), base_sw.get(key, {})
            if not exp:
                exp = e
            headers.append(f"{os_name} {v}")
            columns.append([fmt(exp.get("users")), fmt(exp.get("devices", e.get("devices"))), rate(exp.get("ok"), exp.get("exp")),
                            rate(e.get("legacy_3s"), e.get("exp")), rate(s.get("swipe_3s"), s.get("exp")),
                            rate(crash.get("crashed"), crash.get("sessions"), digits=4),
                            rate(anr.get("foreground"), crash.get("sessions"), 10000), fmt(anr.get("background")),
                            fmt(anr.get("unknown")), rate(login.get("ok"), login.get("installs"))])
    out.append(table("版本核心指标", headers, zip(*columns, strict=True),
                     "曝光用户数按各平台、各版本有 p_exp 的 TD #user_id 去重，含匿名用户。"
                     "同一用户可出现在多列。曝光取真机全页面，覆盖多个分发渠道。Sentry 取 production 环境。"))
    arm_names = {"all": "全部", "v1": "v1 · legacy", "v2": "v2 · unified", "unknown": "未归组"}
    modes = {"all": "全部", "load": "直接加载", "preload": "预加载", "reuse": "复用", "unknown": "未标明"}
    def armname(r):
        return arm_names.get(r["arm"], r["arm"])
    def modename(r):
        return modes.get(r["mode"], r["mode"])
    exp = {r["arm"]: r for r in exp_rows if r["os"] == "Android" and r["version"] == target and r["arm"] != "all"}
    faults = {r["arm"]: r for r in sections.get("sentry_faults", [])}
    login = {r["arm"]: r for r in sections.get("container_login", [])}
    rows = []
    for a in ("v2", "v1", "unknown"):
        e, l, f = exp.get(a, {}), login.get(a, {}), faults.get(a, {})
        rows.append([arm_names[a], fmt(e.get("devices")), rate(e.get("ok"), e.get("exp")),
                     rate(e.get("legacy_3s"), e.get("exp")), rate(l.get("login_ok"), l.get("installs")),
                     fmt(f.get("fatal_or_unhandled_events")), fmt(f.get("anr_foreground")),
                     fmt(f.get("anr_background")), fmt(f.get("anr_unknown"))])
    out.append(table(f"Android {target} 引擎对比", ["引擎", "曝光设备", "OK/EXP", "首互动后3秒划走/EXP",
                    "新装当日登录", "Fatal或未处理事件", "前台ANR", "后台ANR", "未知ANR"], rows,
                    "严重事件计数可能含重投、重启镜像及 ANR。容器级缺会话分母。"))
    for r in sections.get("device_overlap", []):
        out.append("<p>曝光设备去重 " + fmt(r.get("devices")) + " 台，使用过 v1 和 v2 的共有 "
                   + fmt(r.get("shared_devices")) + " 台。</p>")
    if "v2" in exp and "v1" in exp:
        total_known = exp["v2"]["exp"] + exp["v1"]["exp"]
        out.append("<p>v2 在已知引擎中的曝光份额 " + rate(exp["v2"]["exp"], total_known)
                   + "。版本放量、引擎分流配置另依发布与实验记录核对。</p>")
    outcomes = sections.get("mode_outcomes", [])
    rows = []
    for mode in ("load", "preload", "reuse"):
        arms = {r["arm"]: r for r in outcomes if r["mode"] == mode}
        v1, v2 = arms.get("v1", {}), arms.get("v2", {})
        delta = None
        if v1.get("exp") and v2.get("exp") and all(d.get("matched_ok") is not None for d in [v1, v2]):
            delta = v2["matched_ok"] - v2["exp"] * v1["matched_ok"] / v1["exp"]
        rows.append([modes[mode], rate(v2.get("matched_ok"), v2.get("exp")), rate(v1.get("matched_ok"), v1.get("exp")),
                     rate(v2.get("within_3s"), v2.get("exp")), rate(v1.get("within_3s"), v1.get("exp")), fmt(delta, 1)])
    out.append(table("按加载方式核对 OK", ["方式", "v2 同次 OK/EXP", "v1 同次 OK/EXP", "v2 三秒内成功/EXP",
                                    "v1 三秒内成功/EXP", "按 v2 曝光量折算的最终 OK 差"], rows,
                     "分母为可识别的唯一曝光。三秒指成功事件 #duration ≤3 秒。净差是描述性点估计。"))
    rows, states = [], []
    for r in swipes:
        n, a, b, c = (r[k] for k in ("exp", "swipe_1s", "swipe_2s", "swipe_3s"))
        group = [r["os"], r["version"], armname(r), modename(r), "全设备" if r["device_scope"] == "all" else "扣指定设备"]
        rows.append(group + [fmt(n), rate(a, n), rate(b, n), rate(c, n), rate(b-a, n), rate(c-b, n)])
        if r["os"] == "Android" and r["version"] == target and r["arm"] in ("v1", "v2") and r["mode"] == "preload":
            states.append([armname(r), group[-1], fmt(b-a)] +
                          [rate(r.get(k), b-a) for k in ("second_no_ok", "second_ok_no_play", "second_ok_play")])
    out.append(table("曝光后首次上下滑", ["平台", "版本", "引擎", "方式", "设备", "全部曝光",
                                   "<1秒", "<2秒", "<3秒", "1至不足2秒", "2至不足3秒"], rows,
                     "以客户端曝光计时，同设备、作品、视图内首次上下滑每曝光至多一次。首互动后的 p_3s_slide 单列于上表。"))
    out.append(table("预加载在第二秒首划时的业务信号", ["引擎", "设备", "本段首划", "划前无OK", "有OK无p_play", "有OK且有p_play"], states))
    for key, heading, note in [
        ("load_time", "业务可玩耗时", "成功事件 p_exp_ok.#duration，秒。无 OK 的曝光没有成功耗时。"),
        ("start_duration", "从开始加载计时", "raw.start_duration 从加载开始，到成功与曝光中较晚者，可能包含离屏预加载。")]:
        rows = [[r["os"], r["version"], armname(r), modename(r) if "mode" in r else "全部",
                 fmt(r["n"]), fmt(r.get("p50_seconds"), 3), fmt(r.get("p95_seconds"), 3), rate(r.get("above_3s"), r["n"])]
                for r in sections.get(key, [])]
        out.append(table(heading, ["平台", "版本", "引擎", "方式", "有效样本", "P50 秒", "P95 秒", "超过3秒/样本"], rows, note))
    def sec(ms):
        return fmt(ms / 1000, 3) if ms is not None else "—"
    stages = {"visible": "可见", "interactive": "可交互", "t0_t8": "T0–T8"}
    out.append(table("Sentry 生产加载采样", ["平台", "版本", "引擎", "阶段", "样本", "阶段P95 秒", "同批根事务P95 秒", "阶段超过30秒/样本"],
                     ([r["os"], r["version"], armname(r), stages.get(r["stage"], r["stage"]), fmt(r["samples"]),
                       sec(r.get("p95_ms")), sec(r.get("root_p95_ms")), rate(r.get("over_30s"), r["samples"])]
                      for r in sections.get("sentry_load", [])), "可见、可交互分别统计达到该阶段且有 measurement 的事务。"))
    out.append(table("v2 可交互超过30秒的事务", ["版本", "样本", "根事务P95 秒", "根事务最大值 秒"],
                     ([r["version"], fmt(r["samples"]), sec(r.get("root_p95_ms")), sec(r.get("root_max_ms"))]
                      for r in sections.get("sentry_tail", [])), "要还原用户真实等待，继续关联同次 TD 曝光。"))
    watchdog = sections.get("sentry_watchdog", [])
    if watchdog:
        out.append(table("iOS Watchdog", ["版本", "Release", "事件数", "Sentry用户"],
                         ([r["version"], r.get("release") or "—", fmt(r["events"]), fmt(r["users"])] for r in watchdog),
                         "用户数按 release 去重，跨构建直接相加会重复。"))
    elif not any("watchdog" in k for k, _ in errors) and "sentry_watchdog" in sections:
        out.append("<p>iOS Watchdog 查询完成，本窗无匹配事件。</p>")
    out.append("</main></html>")
    return "\n".join(out)
