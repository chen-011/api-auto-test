## 1. 标题

[BUG] 同一 request_id 重复提交生成两笔订单，库存被扣两次

## 2. 环境

| 项 | 值 |
| --- | --- |
| 被测版本 | `mock_server.py`（缺陷版） |
| 服务地址 | http://127.0.0.1:18080 |
| 操作系统 | Windows 11 (10.0.26300) |
| Python | 3.13.2（项目 `.venv`） |
| requests / pytest | 2.34.2 / 9.2.0 |

## 3. 前置条件

- 商品 1「机械键盘」库存 10，单价 299 元
- 有效 token（`test01 / 123456`）

## 4. 复现步骤

1. 启动被测服务：`python mock_server.py`
2. 登录拿 token
3. 用**同一个幂等键**连续提交两次：
   `POST /api/orders`，body `{"product_id":1,"quantity":1,"request_id":"REQ_IDEMPOTENT_001"}`
4. 对比两次响应的 `data.order_id`，再 `GET /api/products` 查商品 1 库存

脚本化复现：

```bash
python repro/repro_defects.py 03
```

## 5. 预期结果

- 服务端应识别 `request_id` 重复，第二次直接返回**第一笔订单**（同一 `order_id`）
- 库存只扣一次：10 → 9
- 数据库里只应存在一笔订单（对应「用户只付一次钱」）

## 6. 实际结果

- 两次响应返回**两个不同的订单号**：`ORDBC1C6021A6` / `ORD21437E5C18`
- 库存被扣两次：10 → **8**
- 复现率：**10/10**（同进程内两次串行请求，必现，不依赖并发）

`pytest` 用例 `test_order.py::test_idempotent_submit` 报错：

```
AssertionError: 同一请求生成了两笔订单：ORD33B9CFC92B / ORDB68EEAD523
assert 'ORD33B9CFC92B' == 'ORDB68EEAD523'
```

## 7. 严重程度

- [x] 严重：同一笔业务重复落单 → 用户被重复扣款 / 仓库重复发货，属资损类；但需要「客户端重试或用户手抖连点」才触发，非 100% 正常流程必经

## 8. 优先级

- [x] P1 本迭代必修

## 附：定位线索

`mock_server.py` 里 `request_id` **被读进来了，但全程没被用过**：

- 第 123 行 `request_id = data.get("request_id")  # 幂等键` —— 读到了
- 第 147 行 `order_id = "ORD" + uuid.uuid4()...` —— 每次无条件生成新订单号
- 第 158 行 `ORDERS[order_id] = order` —— 直接落库

全文件搜索 `request_id` 只有这两处，没有任何「查重 → 命中原单直接返回」的逻辑。接口文档声明了幂等键却不实现，等于把防重责任推给客户端。

修复思路：维护 `REQUEST_CACHE = {request_id: order_id}`，命中即返回已有订单，且查重与落单必须在同一把锁内，否则并发重试照样能穿透（参考 `mock_server_fixed.py:114-115, 141-142`）。

回归验证：

```bash
MOCK_VERSION=fixed python repro/repro_defects.py 03
# 期望：两次返回同一 order_id，库存 9；退出码 0
```
