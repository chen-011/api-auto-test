## 1. 标题

[BUG] 登录接口未拦截空请求体：空 body 直接返回 200 与可用 token（修复前修复版抛 KeyError 断连）

## 2. 环境

| 项 | 值 |
| --- | --- |
| 被测版本 | `mock_server.py`（缺陷版）/ `mock_server_fixed.py`（修复前） |
| 服务地址 | http://127.0.0.1:18080 |
| 操作系统 | Windows 11 (10.0.26300) |
| Python | 3.13.2（项目 `.venv`） |
| requests / pytest | 2.34.2 / 9.2.0 |

## 3. 前置条件

- 被测服务已启动
- 不携带任何账号信息（无 token 亦可）

## 4. 复现步骤

1. 启动被测服务：`python mock_server.py`
2. 发送空 JSON 请求体：

```bash
curl -i -X POST http://127.0.0.1:18080/api/login -H "Content-Type: application/json" -d "{}"
```

3. 若返回 200，拿响应里的 `data.token` 继续下单一笔：

   `POST /api/orders`，Header `Authorization: Bearer <token>`，body `{"product_id":1,"quantity":1}`

脚本化复现（pytest 用例，加用例时新发现）：

```bash
python -m pytest test_order.py::test_login_missing_fields -v
```

## 5. 预期结果

- 空 body / 缺用户名 / 缺密码 / 空用户名 都应返回 **401** + `code: 40101`「用户名或密码错误」
- 不应签发任何 token

## 6. 实际结果

- **缺陷版** `mock_server.py`：空 body 返回 **200**，且签发了一个可用 token：
  `{"code": 0, "data": {"token": "0443…5c5", "username": null}}`
  拿这个 token 下单还成功返回 **201**（`username: null` 的订单已入库）
- **修复前修复版** `mock_server_fixed.py`：`TOKENS[token] = data["username"]` 抛 `KeyError: 'username'`，handler 线程崩溃，客户端收到连接被断开（`requests.exceptions.ConnectionError / RemoteDisconnected`），同样不是 401
- 复现率：**100%**（一条请求即触发，不依赖并发）
- `pytest` 用例 `test_order.py::test_login_missing_fields[payload0]` 报错：`assert 200 == 401`（缺陷版）

## 7. 严重程度

- [x] 致命：登录鉴权绕过 —— 不提供任何凭据即可拿到有效登录态并成功下单，属认证类安全缺陷

## 8. 优先级

- [x] P0 立即修复

## 附：定位线索

- `mock_server.py:100`：`if USERS.get(username) != password:`
  当 body 为 `{}` 时 `username = None`、`password = None`；`USERS.get(None)` 返回 `None`，`None != None` 为 `False` → **走过了 401 分支**
- `mock_server.py:102-103`：`token = uuid.uuid4().hex` → `TOKENS[token] = username`（即 `None`），照样签发 token
- `mock_server_fixed.py:84` 同样存在该判断；修复前是 `TOKENS[token] = data["username"]`，`data` 里没有 `username` 键 → `KeyError` 直接打断请求

修复思路（`mock_server_fixed.py` 已改）：

```python
username, password = data.get("username"), data.get("password")
if not username or not password or USERS.get(username) != password:
    return self._send(401, {"code": 40101, "msg": "用户名或密码错误"})
```

回归验证：

```bash
MOCK_VERSION=fixed python -m pytest test_order.py::test_login_missing_fields -v
# 4 条全部 401 通过；全量回归 64 passed
```
