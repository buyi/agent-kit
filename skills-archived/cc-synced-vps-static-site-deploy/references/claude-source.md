---
name: vps-static-site-deploy
description: "把一个静态站部署到自己的 DigitalOcean VPS（nginx）并挂到 Cloudflare 上，含无 SSH 时走 DO 网页控制台传文件、DNS/SSL、Search Console、Umami、Email Routing 的完整收尾。"
---

# 静态站 → VPS + Cloudflare 部署流程

2026-09-14 用 randomanvil.com 跑通的流程。适用于：纯静态站（HTML/JS/CSS，无后端）、域名在 Cloudflare、服务器是自己的 Ubuntu VPS 且已装 nginx。

## 0. 已知环境（默认值）

- VPS：DigitalOcean Droplet `ubuntu-s-1vcpu-2gb-sgp1`，公网 IP `167.99.65.162`，Ubuntu 24.04，nginx 1.24，ufw 开着
- 机器上已有：nginx `singbox-sub` 站点在 :8080（不要动）、tailscaled 占了 Tailscale IP 的 :443、Hermes Agent 的 systemd 用户服务
- DO 网页控制台：https://cloud.digitalocean.com/droplets/577872484/terminal/ui/ （Chrome 里登录 DO 后可用）
- 网络限制：Claude 的云端沙箱和 Cowork 本机沙箱都出不去 SSH，也访问不了 Google / DO API / RDAP。能用的通道：WebFetch（拉 JSON/网页）、Chrome 扩展（操作 DO 控制台、Cloudflare、Search Console）。

## 1. 服务器一次性配置（nginx 站点）

脚本模板见 `randomanvil/deploy/setup-server.sh`。要点：

1. 站点根目录 `/var/www/<site>`，配置写到 `/etc/nginx/sites-available/<domain>` 并软链到 `sites-enabled`。
2. **只绑公网 IP**：`listen 167.99.65.162:80;` / `listen 167.99.65.162:443 ssl http2;`。不要写 `listen 443` 或 `[::]:443`，会和 tailscaled 撞。
3. **nginx 1.24 不认 `http2 on;`**，必须写在 listen 行里。
4. 自签证书给 Cloudflare↔源站这一段：`openssl req -x509 -nodes -newkey rsa:2048 -days 3650 -subj "/CN=<domain>" -addext "subjectAltName=DNS:<domain>,DNS:www.<domain>"`，Cloudflare SSL 模式选 **Full**（不是 Flexible，也不必 Full strict）。
5. 80 → 301 到 https；www → 301 到裸域；`set_real_ip_from 0.0.0.0/0; real_ip_header CF-Connecting-IP;`；`/assets/` 一年 immutable 缓存；`try_files $uri $uri/ $uri.html =404`；`error_page 404 /404.html`。
6. `ufw allow 80/tcp; ufw allow 443/tcp`。
7. **systemd 覆盖**（绑具体 IP 的 nginx 重启后可能比网络先起来）：
   ```
   mkdir -p /etc/systemd/system/nginx.service.d
   printf '[Unit]\nAfter=network-online.target\nWants=network-online.target\n[Service]\nRestart=on-failure\nRestartSec=5\n' > /etc/systemd/system/nginx.service.d/override.conf
   systemctl daemon-reload
   ```
8. `nginx -t && systemctl reload nginx`，然后源站自测：`curl -sk -o /dev/null -w '%{http_code}' --resolve <domain>:443:<IP> https://<domain>/`。

## 2. 把文件传到 VPS

**有 SSH（用户 Mac 上）**：`bash deploy/deploy.sh` —— 本地 `node build.mjs` 构建后 `rsync -az --delete dist/ root@167.99.65.162:/var/www/<site>/` 并 reload nginx。

**没有 SSH（Claude 自己操作）**：走 DO 网页控制台 + Chrome 扩展，base64 粘贴：

1. 云端：`tar czf site.tgz -C dist . && base64 -w0 site.tgz > site.b64`，记下 `sha256sum site.tgz` 前 12 位；`split -b 5500` 切块。
2. 控制台先 `clear`，等 shell 提示符出现再输入（页面刚打开时输入会丢）。
3. `cat > /tmp/site.b64 <<'B64'`，逐块 type，每块结尾回车，最后 `B64`。
4. **必查**：`awk '{print NR, length($0)}' /tmp/site.b64` 对比每块长度；控制台偶发丢 1-2 个字符。丢了就单独重打那一块到 `/tmp/l2`，用 `{ sed -n 1p; cat /tmp/l2; sed -n '3,4p'; }` 拼回去。
5. `base64 -d /tmp/site.b64 > /tmp/site.tgz && sha256sum /tmp/site.tgz`，和本地一致再解压：`rm -rf /var/www/<site>/* && tar xzf /tmp/site.tgz -C /var/www/<site> && chown -R www-data:www-data /var/www/<site>`。
6. 小改动（比如注入一段 script）直接在 VPS 上 `sed -i` 改 HTML，不用重传。
7. 脚本文件同样用 heredoc 传，传完 `sha256sum` 对比。脚本内容保持纯 ASCII（把 — … 换成 - ...）。

## 3. Cloudflare

1. DNS → Records：`A  @  <IP>  Proxied`；`CNAME  www  <domain>  Proxied`。
2. SSL/TLS → Overview：模式 **Full**（新域名默认就是 Full，确认一下）。
3. SSL/TLS → Edge Certificates → **Always Use HTTPS** 打开（Full 模式下不会和源站的 80→443 跳转形成循环）。
4. 验证（在 VPS 上 curl 走公网）：`http://` 301、`https://www.` 301、首页 200、`/sitemap.xml` 200、乱路径 404、响应头有 `server: cloudflare`。

## 4. 收尾三件事

- **Search Console**：添加「网域」资源 → DNS 验证 → 会弹 Cloudflare 的「Authorize DNS records from Google」（加一条 TXT，DNS only），点 Authorize → 回 GSC 验证 → Sitemaps 提交 `sitemap.xml`。
- **Umami Cloud**（免费、无 cookie）：Add website → 拿 website id → 写进 `src/pages.mjs` 的 `umamiId` 默认值 → 重新构建部署；线上已存在的页面可 `sed` 把占位注释换成 `<script defer src="https://cloud.umami.is/script.js" data-website-id="<id>"></script>`。
- **Email Routing**：Destination Addresses 加 Gmail 并点验证邮件 → Routing rules 建 `hello@<domain>` → Send to an email → Gmail；Catch-all 保持 Drop。用 `https://dns.google/resolve?name=<domain>&type=MX`（WebFetch）确认三条 `route*.mx.cloudflare.net`。

## 5. 验证清单（部署后跑一遍）

```
nginx -t; systemctl is-enabled nginx; systemctl is-active nginx
ss -tlnp | grep -E '<IP>:(80|443)'
ufw status | grep -E '^(80|443)/tcp '
openssl x509 -in /etc/nginx/ssl/<domain>.crt -noout -enddate
for u in http://<domain>/ https://www.<domain>/ https://<domain>/ https://<domain>/sitemap.xml https://<domain>/nope; do curl -s -o /dev/null -w "$u %{http_code} -> %{redirect_url}\n" $u; done
curl -sI https://<domain>/ | grep -iE '^(server|x-content-type-options):'
```

## 6. 踩过的坑

- Chrome 扩展要先在目标域名（cloud.digitalocean.com、dash.cloudflare.com）上被允许，否则连截图都拒绝；DO 登录态过期要用户自己点 Google 登录。
- 控制台刚打开时 type 的内容会丢，先等 10 秒看到提示符。
- `add_header` 在 location 里会覆盖 server 级的安全头（assets 那个 location 没有安全头），可接受。
- Cloudflare Registrar 买 .com 约 $10.44/年，域名可注册性用 `https://rdap.verisign.com/com/v1/domain/<name>.com`（WebFetch，404 = 可注册）。
- 系统提示 restart required 时，重启前确认 nginx 有上面的 systemd 覆盖。