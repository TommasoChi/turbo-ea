# 后端请求限流

Turbo EA 默认按 IP 地址限制部分 API 请求。除非外部策略已保护所有后端访问路径，否则请保留 `RATELIMIT_ENABLED=true`。该开关同时控制所有内置 SlowAPI 配额，不能豁免单个 IP 或改为按用户计数。

## 请求计数位置

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

MCP 服务器通常直接调用后端。Nginx 前的 API 网关可能看不到第二段调用。服务网格也需要显式配置策略才能接管检查。

每个后端进程在内存中按客户端键和实际请求路径计数，忽略查询字符串。路径中的资源 ID 不同可能使用不同的计数器。相同路径和限制下的不同方法可能共享计数器。首次计数启动一分钟窗口。重启会清空计数器。各工作进程和副本有独立配额。

### 按哪个 IP 地址计数？

- 默认使用直接连接的网络对端。若 `TRUST_PROXY_HEADERS=true` 且 `X-Real-IP` 包含不同的有效地址，计数键会组合两个地址。
- 内置 Nginx 会覆盖 `X-Real-IP`。若其前面还有代理，请在 `NGINX_TRUSTED_PROXIES` 中仅填写可信代理的地址或 CIDR 范围，并在[审计日志](audit-log.md)中核对客户端地址。
- 请勿公开后端。若客户端可直接访问，请设置 `TRUST_PROXY_HEADERS=false`，防止客户端自行选择计数使用的转发地址。

同一办公室 NAT 后的两名员工可能共享每分钟十次登录请求。若两人通过同一代理和后端进程分别请求六次和四次，该窗口内的下一次请求会收到 HTTP 429。成功的请求也计数。直接调用 MCP 时也可能共享 MCP 服务器的地址。

## 内置配额

下表仅适用于所列操作，其他操作不会自动继承默认配额。

| 领域 | 每分钟请求数 |
|---|---|
| 身份验证 | 注册、忘记密码、重置密码各 5 次。登录 10 次。SSO 回调 20 次。 |
| 公共图表和门户 | 每个 SSO 回调 20 次。门户读取卡片 240 次、组合或流程地图 60 次、流程图 120 次。 |
| MCP 会话 | 创建 120 次、刷新 600 次、撤销 60 次，仅限会话操作。 |
| 自动化 | 修改规则、解除暂停和使用模板 60 次。运行、试运行、设置和更改 webhook 密钥 30 次。 |
| 自定义语言 | 目录 30 次、安装或翻译 10 次、语言包 600 次。 |
| 扩展 | 社区目录 30 次，每个安装路由 10 次。 |
| 调查 | 回答以及每种成本或许可证预览各 60 次。 |

配额用尽后，后端返回 HTTP 429。请等到窗口重置。客户端不应依赖 `Retry-After` 标头。修改限制前先核对响应来自后端还是外部代理。

## 配置示例

### Docker Compose

独立部署时，请在部署的 `.env` 文件中保留默认值。

```dotenv
RATELIMIT_ENABLED=true
```

确认外部策略覆盖后，将 `RATELIMIT_ENABLED=false` 用于委托限流，并使用新环境重新创建后端。在临时开发工作副本的根目录运行 `python dev/compose.py up`。仅重启容器不会应用更改后的 Compose 环境。

### Helm

如要委托给已配置的网关或服务网格，请在 [Kubernetes](kubernetes.md) 的值文件中使用布尔值。

```yaml
backend:
  rateLimitEnabled: false
```

从 `backend.extraEnv` 中移除重复的 `RATELIMIT_ENABLED` 条目。在下次 Helm 升级时应用这些值，等效参数为 `--set backend.rateLimitEnabled=false`。

## 验证变更和回滚

1. 在隔离环境中确认各客户端地址显示正确，并列出绕过边缘代理的客户端。
2. 保持内置限流开启，验证浏览器和服务直接调用路径上的外部策略。覆盖登录、密码恢复和 MCP 会话。使用测试账号并从日志核对 HTTP 429 的来源。
3. 检查通过后再禁用后端配额，并确认外部策略仍然生效。如果有未覆盖的路径，请恢复 `true` 并重新创建或部署后端。

登录失败导致的账号锁定和扩展批量写入的独立限制（`EXTENSION_MAX_BATCHES_PER_MINUTE`）仍然有效。两种配置下，发布的 OpenAPI 契约均列出可能的 HTTP 429 响应。
