# Bing Crawler Lab Notes

## 结论

当前项目是一个 **Bing crawler 实验服务**，目标是提供 SearXNG 兼容的 `/search` 接口，供后续评估是否接入 `omnibox-wizard`。

当前版本已经具备：

- Bing 搜索结果抓取和解析。
- SearXNG 兼容响应格式。
- 成功缓存和失败缓存。
- 多 browser profile 池。
- 单 profile 风控隔离和熔断。
- Turnstile 等异常页分类。
- 风控证据截图和 HTML 保存。
- `/status` 状态观测。
- 精简 trace attributes。

当前版本仍是实验服务，不应直接投入生产。

## 运行命令

在项目根目录运行：

```bash
cd /Users/lichenyang/Desktop/bing-crawler-python-lab
PYTHONPATH=src uv run uvicorn bing_crawler_lab.main:app --port 8010
```

本地调试建议使用 headful：

```env
BCL_HEADLESS=false
```

服务器形态后续需要单独验证 Docker / Xvfb / 固定出口 IP。

## 关键配置

```env
BCL_HEADLESS=false
BCL_BROWSER_PROFILE_DIRS=browser-profile-a,browser-profile-b
BCL_CACHE_TTL_SECONDS=600
BCL_CACHE_MAX_SIZE=256
BCL_ERROR_CACHE_TTL_SECONDS=30
BCL_SERIALIZE_BING_REQUESTS=true
BCL_MIN_REQUEST_INTERVAL_SECONDS=3
BCL_VERIFICATION_COOLDOWN_SECONDS=120
BCL_LOCALE=zh-CN
BCL_TIMEZONE_ID=Asia/Shanghai
BCL_BING_SETLANG=zh-CN
BCL_BING_CC=CN
```

兼容旧配置：

```env
BCL_BROWSER_PROFILE_DIR=browser-profile
```

如果 `BCL_BROWSER_PROFILE_DIRS` 有值，服务优先使用多个 profile。
否则回退到 `BCL_BROWSER_PROFILE_DIR`。

## API

### Health

```http
GET /health
```

返回：

```json
{"status":"ok"}
```

### Search

```http
GET /search?q=OpenAI&pageno=1&format=json&count=3
```

成功响应兼容 SearXNG：

```json
{
  "results": [
    {
      "url": "https://openai.com/",
      "title": "OpenAI | Research & Deployment",
      "content": "...",
      "publishedDate": null
    }
  ]
}
```

### Status

```http
GET /status
```

返回当前进程状态，不访问 Bing。

重点字段：

- `cache.search.size`：成功缓存数量。
- `cache.error.size`：失败缓存数量。
- `profiles[]`：每个 browser profile 的状态。
- `profiles[].status`：`healthy` 或 `cooling_down`。
- `profiles[].circuitBreaker.retryAfterSeconds`：该 profile 冷却剩余秒数。
- `profiles[].circuitBreaker.evidencePath`：最近一次风控证据截图。
- `throttle.secondsSinceLastBingRequest`：距离上次真实 Bing 请求的秒数。

## Profile 池设计

一个 profile 对应一个 Playwright persistent context。
每个 profile 有独立 circuit breaker。

调度规则：

1. 请求先查成功缓存。
2. 再查失败缓存。
3. 未命中缓存时，从 profile 池选择 healthy profile。
4. 选中 profile 后发起 Bing 请求。
5. 如果命中 Turnstile 或验证页，只熔断当前 profile。
6. 如果所有 profile 都不可用，快速返回 `search_unavailable`。

全部 profile 不可用时的响应：

```json
{
  "detail": {
    "message": "No healthy Bing browser profile is available.",
    "reason": "all_profiles_unavailable",
    "type": "search_unavailable",
    "evidencePath": null,
    "retryAfterSeconds": 22.07
  }
}
```

## 风控结论

当前已确认样本是 **Cloudflare Turnstile 自动挑战**。

证据特征：

- 页面显示“最后一步 / 请解决以下难题以继续 / 正在验证...”。
- HTML 包含 `challenges.cloudflare.com/turnstile/v0/api.js`。
- HTML 包含 `CfConfig`。
- 验证接口包含 `/challenge/verify`。

这只是当前样本结论，不能假设 Bing 永远只返回这一种风控。
服务仍需要继续分类其他异常页。

## 异常分类

当前分类包括：

- `normal_results`：正常搜索结果页。
- `turnstile_verification`：Cloudflare Turnstile 风控页。
- `verification_page`：其他验证页。
- `empty_or_blocked_serp`：空白或疑似拦截 SERP。
- `timeout`：Playwright 超时。
- `browser_error`：Playwright 浏览器自动化错误。
- `search_unavailable`：所有 profile 都不可用。

命中异常页时，服务会保存：

- HTML：`debug-bing-pages/*.html`
- 截图：`debug-bing-pages/*.png`

`debug-bing-pages/` 已加入 `.gitignore`。

## Trace 字段

trace 只记录影响服务正常进行的关键决策。
不要把 trace 当日志使用。

当前字段：

- `bing.outcome`
- `bing.profile.name`
- `bing.error.type`
- `bing.circuit.action`
- `bing.circuit.retry_after_seconds`
- `bing.result.count`
- `bing.request.elapsed_ms`

取值示例：

```text
bing.outcome=success
bing.outcome=cache_hit
bing.outcome=error_cache_hit
bing.outcome=search_unavailable
bing.profile.name=profile-0
bing.error.type=turnstile_verification
bing.circuit.action=opened
bing.circuit.retry_after_seconds=60.0
bing.result.count=3
bing.request.elapsed_ms=8626.0
```

不进入 trace 的内容：

- query
- cache key
- evidence path
- profile dir
- 所有 profile 状态
- throttle sleep
- HTML / title / body 摘要

这些内容通过 `/status`、错误响应和诊断文件查看。

## 验证命令

编译检查：

```bash
uv run python -m compileall src/bing_crawler_lab
```

查看状态：

```bash
curl "http://127.0.0.1:8010/status" | python -m json.tool
```

搜索验证：

```bash
curl "http://127.0.0.1:8010/search?q=OpenAI&pageno=1&format=json&count=3" | python -m json.tool
```

中文 query 需要 URL 编码，推荐使用：

```bash
curl --get "http://127.0.0.1:8010/search" \
  --data-urlencode "q=人工智能" \
  --data-urlencode "pageno=1" \
  --data-urlencode "format=json" \
  --data-urlencode "count=3" \
  | python -m json.tool
```

profile 池验证重点：

1. `/status` 能看到多个 `profiles`。
2. 第一个 profile 命中风控后变成 `cooling_down`。
3. 第二个 profile 仍可被调度。
4. 全部 profile 都熔断后，`/search` 快速返回 `search_unavailable`。

## 已知问题

### Playwright 关闭噪音

服务关闭时可能出现：

```text
Future exception was never retrieved
Exception: Connection closed while reading from the driver
```

目前判断为 Playwright 关闭阶段噪音，不影响接口行为。
之前尝试过滤无效，已撤回。

### Headless 风控风险

`headless=true` 更容易触发 Turnstile。
本地实验中 `headless=false` + persistent profile 更稳定。
服务器部署不能直接假设 headless 可用。

### Profile 占用

如果同一个 profile 已被其他 Chrome / Playwright 会话占用，服务启动可能失败。
部署时必须保证每个 profile 目录只被一个进程使用。

## 生产前风险清单

投入生产前必须继续验证：

- Docker + Xvfb 是否可稳定运行。
- 固定出口 IP 下的长期稳定性。
- 多 profile 是否真的提升可用性，而不是更快触发风控。
- profile 冷却后是否能自动恢复。
- 连续运行数小时是否有内存或浏览器上下文泄漏。
- Bing 异常页样本是否覆盖足够多。
- `search_unavailable` 如何让调用方降级。
- 合规和 ToS 风险是否可接受。

## 接入 omnibox-wizard 的原则

短期不要把 Playwright crawler 直接嵌入 `omnibox-wizard`。

推荐形态：

- Bing crawler 保持独立服务。
- 对外暴露 SearXNG 兼容 `/search`。
- `omnibox-wizard` 通过配置把搜索 base URL 指向该服务。
- crawler 不可用时，调用方应支持降级。

这样可以隔离浏览器生命周期、profile、IP、风控和部署复杂度。
