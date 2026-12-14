## 1. 标题

[BUG] 库存 5 件的商品在 10 并发下成功下单 9~10 单，库存被扣成 -4 ~ -5

## 2. 环境

| 项 | 值 |
| --- | --- |
| 被测版本 | `mock_server.py`（缺陷版） |
| 服务地址 | http://127.0.0.1:18080 |
| 操作系统 | Windows 11 (10.0.26300) |
| Python | 3.13.2（项目 `.venv`） |
| requests / pytest | 2.34.2 / 9.2.0 |

## 3. 前置条件

- 商品 2「无线鼠标」库存 5，单价 99 元
- 账号 `test01 / 123456` 已登录，token 有效
- 数据已重置（`POST /api/admin/reset`）

## 4. 复现步骤

1. 启动被测服务：`python mock_server.py`
2. 登录拿 token：`POST /api/login`，body `{"username":"test01","password":"123456"}`
3. 10 个线程同时提交：`POST /api/orders`，Header `Authorization: Bearer <token>`，body `{"product_id":2,"quantity":1}`
4. 统计 10 个响应中 201 的个数，再 `GET /api/products` 查商品 2 的库存

脚本化复现（已入库，无需装任何东西）：

```bash
python repro/repro_defects.py 01
```

## 5. 预期结果

- 成功 5 单（201），其余 5 单返回 400 + `code: 40002`「库存不足」
- 商品 2 剩余库存 0
- 库存任何时刻都不应出现负数

## 6. 实际结果

连续执行 6 次，**6 次全部复现**：

| 第几次 | 成功单数 | 剩余库存 |
| --- | --- | --- |
| 1 | 9 | -4 |
| 2 | 10 | -5 |
| 3 | 10 | -5 |
| 4 | 10 | -5 |
| 5 | 10 | -5 |
| 6 | 10 | -5 |

示例订单号：`ORDD85950001D`、`ORD8ABEBE55CE`、`ORD313FC30D12`

`pytest` 用例 `test_order.py::test_concurrent_oversell` 同步报错：

```
AssertionError: 库存 5 件却成功下单 10 单，发生超卖
assert 10 == 5
```

## 7. 严重程度

- [x] 致命：资损 + 库存账实不符，卖出去的货发不出来

## 8. 优先级

- [x] P0 立即修

## 附：定位线索

根因在 `mock_server.py` 的下单处理 `_create_order()`：

- 第 133 行 `if product["stock"] < quantity:` —— 先校验库存
- 第 136 行 `time.sleep(0.05)` —— 主动让出 GIL，10 个请求全部挤进这 50ms
- 第 139 行 `product["stock"] -= quantity` —— 再扣库存

「查」和「扣」不在同一个临界区，10 个请求几乎同时通过第 133 行的校验，各自扣一次，于是扣成负数。第 39 行虽然定义了 `ORDER_LOCK`，但全文没有一处使用。

修复思路：把「二次校验 + 扣库存」放进同一个 `with ORDER_LOCK` 里（参考 `mock_server_fixed.py:113-122`）。

回归验证方式：

```bash
MOCK_VERSION=fixed python repro/repro_defects.py 01
# 期望输出：成功 5 单，剩余库存 0；退出码 0
```
