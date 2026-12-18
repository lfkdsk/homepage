# 首页子域名更新
使用 Cloudflare 权威 DNS 记录，不再依赖证书透明度日志或 HTTP 探测。DNS 记录不代表网站当前可用。

1. 在 Cloudflare 创建只允许读取 `lfkdsk.org` 这个 zone 的 API token，权限为 **Zone → DNS → Read**。
2. 在 GitHub Actions 添加 secret `CLOUDFLARE_DNS_TOKEN` 和变量 `CLOUDFLARE_ZONE_ID`（Cloudflare Zone ID）。不要把 token 放在仓库里。
3. 在 Actions 中添加仓库 Secret `HOMEPAGE_EXCLUDE`，值为一级子域名前缀的 JSON 数组，例如 `["private","internal"]`。无需额外排除时填 `[]`。缺失或格式错误时停止生成，保留旧页面。请勿将真实私有名单提交到公开仓库。
4. 默认收录所有一级 A、AAAA、CNAME，包括没有配置网站的记录。忽略根域名、通配符、多级域名和脚本中 `EXCLUDE` 列出的邮件等服务。也可以在任一同名记录的备注或标签中设置 `homepage:private`，排除该名称的全部记录。无需添加 `homepage:public`。`subdomains-meta.json` 仅控制名称、颜色和图标。

   **公开范围**：更新分支和草稿 PR 都是公开的。添加私有服务前先设置排除规则。后续排除不会清除 Git 历史。生成页面只使用域名，不包含 DNS 记录值或 IP。
5. 合并前，在 **Actions → Update subdomain list → Run workflow** 选 PR 分支，保持 **validate_only** 勾选。摘要会报告公开卡片增减数量；检查是否符合预期。非 master 分支不会推送或开 PR。合并后，定时更新照常；要手动提交真实更新，只能选择 master 并取消勾选 **validate_only**。读取失败会保留现有页面；只有内容变化才推分支并尝试开草稿 PR。如果仓库不允许 Actions 创建 PR，摘要会提供比对链接供手动审核，不必放宽仓库权限。不会自动合并。

本地离线测试：`python -m unittest discover -s scripts -p 'test_*.py'`。
