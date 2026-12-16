# 首页子域名更新
使用 Cloudflare 权威 DNS 记录，不再依赖证书透明度日志或 HTTP 探测。DNS 记录不代表网站当前可用。

1. 在 Cloudflare 创建只允许读取 `lfkdsk.org` 这个 zone 的 API token，权限为 **Zone → DNS → Read**。
2. 在 GitHub Actions 添加 secret `CLOUDFLARE_DNS_TOKEN` 和变量 `CLOUDFLARE_ZONE_ID`（Cloudflare Zone ID）。不要把 token 放在仓库里。
3. 新增希望公开展示的一级子域名时，在它的 A、AAAA 或 CNAME 记录上将备注设为 `homepage:public`（免费套餐可用），或加同名标签。已有公开条目用 `subdomains-meta.json` 的 `publish: true` 保留；只有 DNS 仍有相应记录才会展示。要下架，去掉备注或标签及对应的 `publish: true`，或删除对应 DNS 记录。未选中的域名、通配符、邮件记录、记录值和 IP 不会进入页面或 PR。
4. 先手动运行 **Update subdomain list** 看摘要。读取失败会保留现有页面；只有内容变化才推分支并尝试开草稿 PR。如果仓库不允许 Actions 创建 PR，摘要会提供比对链接供手动审核，不必放宽仓库权限。不会自动合并。

本地离线测试：`python -m unittest discover -s scripts -p 'test_*.py'`。
