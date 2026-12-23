# 电商订单系统 · 接口自动化测试

基于 Python + pytest + requests 的接口自动化测试项目：自建一个模拟真实电商业务的订单服务（登录鉴权 → 商品查询 → 下单 → 库存扣减 → 满减计算 → 订单查询 → 幂等），从零搭一套可回归的接口自动化框架，并走完「发现缺陷 → 定位根因 → 修复 → 回归 → Issue 关单」的完整闭环。

## 项目成果（一页看懂）

| 维度 | 结果 |
|---|---|
| 被测服务（自建） | 5 个接口 / 4 个商品 / 3 套版本：缺陷版、修复版、无锁对照版（`MOCK_VERSION` 切换） |
| 自动化用例 | **64 条 = 42 条手写 + 22 条 CSV 数据驱动**，12 组场景 |
| 缺陷发现 | **5 处缺陷代码 → 按根因归 4 类**，5 条用例命中，全部定位到代码行 |
| 修复回归 | 缺陷版 **5 failed / 59 passed** → 修复版 **64 passed**；复现脚本退出码 **1 → 0** |
| 对照实验 | 无锁版仅删锁并把 50ms 窗口留在查/扣之间：**仅并发用例失败**（1 failed / 63 passed） |
| 缺陷闭环 | GitHub Issues **#1 #2 #3 #4 全部 Closed**：8 字段建单 → 贴回归验证评论 → 关单 |
| 可复现性 | `repro/repro_defects.py` 不依赖 pytest，退出码即结论；超卖 6/6 必现 |

> 被测服务只用 Python 标准库（零依赖，`python mock_server.py` 即起）；测试只依赖 `pytest / requests / pytest-html`。

## 一、项目亮点

| 亮点 | 说明 |
|---|---|
| **64 条用例，12 组场景** | 登录鉴权、下单正常流、参数异常、满减边界、库存边界、并发超卖、并发充足对照、幂等（同键/异键）、登录与鉴权边界、商品契约、数据重置、未知路由 |
| **4 类根因缺陷，5 条用例命中** | 超卖（临界区）/ 差一错误 / 幂等缺失 / 登录空请求体绕过；5 条失败用例逐个定位到代码行 |
| **第 4 个缺陷是加用例时新挖出来的** | 补「登录缺字段」边界用例时发现空 body 也能拿到 200 + token，补判空后修复，并补建 Issue #4 |
| **缺陷全流程闭环** | 建单（GitHub Issues，8 字段规范）→ 定位根因 → 修复 → 脚本回归 → 补验证评论 → 关单（#1~#4 均已 Closed） |
| **可复现脚本** | `repro/repro_defects.py` 不依赖 pytest，一条命令输出期望/实际，退出码 1=有缺陷、0=修好 |
| **闭环验证（红→绿）** | 修复后回归 64 条全部通过（5 failed → 64 passed） |
| **对照实验** | `mock_server_nolock.py` 去掉锁、保留 50ms 查扣窗口，其余同修复版：只有并发用例挂 → 证明超卖根因就是临界区没锁 |
| **数据驱动 / 用例独立** | 22 条用例写在 `cases.csv`，加用例不改代码；每条用例前自动重置数据 |

## 二、目录结构

```
ecommerce-api-test/
├── mock_server.py              被测服务（缺陷版：5 处缺陷代码 / 4 类根因，演示 5 failed）
├── mock_server_fixed.py        被测服务（修复版：回归 64 passed）
├── mock_server_nolock.py       无锁对照版（仅并发用例失败：1 failed / 63 passed）
├── conftest.py                 pytest 配置：启动服务、登录态、数据重置、报告脱敏
├── test_order.py               主测试集：42 条手写用例（12 组场景）
├── test_data_driven.py         数据驱动测试：22 条用例（读 cases.csv）
├── cases.csv                   用例数据表（TC01~TC22）
├── repro/repro_defects.py      缺陷复现脚本（脱离 pytest，独立出证据；01~04 / all）
├── tools/build_issue_page.py   生成「一键提交 Issue」页面
├── docs/issues/*.md            4 份完整缺陷报告（8 字段，BUG-01~04）
├── .github/ISSUE_TEMPLATE/     缺陷报告模板（新建 Issue 时自动套用）
└── requirements.txt            依赖清单
```

## 三、如何运行

```bash
pip install -r requirements.txt

# 测「缺陷版」，应看到 5 failed, 59 passed
python -m pytest test_order.py test_data_driven.py -v

# 测「修复版」，应看到 64 passed
MOCK_VERSION=fixed python -m pytest test_order.py test_data_driven.py -v

# 测「无锁对照版」，应看到 1 failed（只有并发用例）, 63 passed
MOCK_VERSION=nolock python -m pytest -q

# 生成 HTML 测试报告
python -m pytest --html=report_defect.html
MOCK_VERSION=fixed python -m pytest --html=report_fixed.html
```

单独复现某个缺陷（不用 pytest，输出直接可贴进缺陷单）：

```bash
python repro/repro_defects.py 01     # 并发超卖
python repro/repro_defects.py 02     # 满减边界
python repro/repro_defects.py 03     # 幂等缺失
python repro/repro_defects.py 04     # 登录空请求体绕过
python repro/repro_defects.py all    # 四个一起跑

# 修复后回归：退出码 0 才算过
MOCK_VERSION=fixed python repro/repro_defects.py all; echo $?
```

## 四、发现的缺陷：4 类根因，5 条用例命中

被测服务共 5 处缺陷代码，按**根因**归并为 4 类 —— 其中「库存扣减没做二次兜底」和第 1 处「查/扣不在同一临界区」是同一个临界区问题，只是表现不同，合进同一个 Issue。写缺陷单时这点很关键：一个根因一个 Issue。

| # | 缺陷 | 命中用例 | 严重程度 | 优先级 | 复现命令 |
|---|------|---------|---------|--------|---------|
| 1 | 并发下单超卖，库存被扣成负数 | `test_concurrent_oversell` | 致命 | P0 | `python repro/repro_defects.py 01` |
| 2 | 满减门槛写成 `>`，正好 500 不减 50 | `test_full_reduction_exact_500`、`test_order_from_csv[TC07]` | 严重 | P1 | `python repro/repro_defects.py 02` |
| 3 | 幂等键不生效，重复提交生成两笔订单 | `test_idempotent_submit` | 严重 | P1 | `python repro/repro_defects.py 03` |
| 4 | 登录空请求体未拦截，{} 直接拿到 200 + token | `test_login_missing_fields[payload0]` | 致命 | P0 | `python repro/repro_defects.py 04` |

### 缺陷 1：并发超卖（致命 / P0）

- **现象**：商品 2 库存 5 件，10 个线程并发各买 1 件，成功下单 **9~10 单**，库存变成 **-4 ~ -5**
- **实测**：连续跑 6 次，6 次全部复现；其中 5 次成功 10 单（库存 -5），1 次成功 9 单（库存 -4）
- **用例**：`test_concurrent_oversell`
- **根因**：`mock_server.py:133` 先查库存 → `:136` `time.sleep(0.05)` 让出 GIL → `:139` 才扣减。「查」与「扣」不在同一临界区，10 个请求几乎同时通过校验后各扣一次；`:39` 定义了 `ORDER_LOCK` 但全文未使用
- **修复**：把「二次校验 + 扣减」放进同一个 `with ORDER_LOCK`（`mock_server_fixed.py:113-122`）
- **对照**：`mock_server_nolock.py` 去掉锁、其余同修复版 → 仅 `test_concurrent_oversell` 失败（1 failed / 63 passed）
- **业务影响**：超卖导致用户付款后无货，需赔付或强制退款，属资损类问题

### 缺陷 2：满减门槛差一错误（严重 / P1）

- **现象**：满 500 减 50 的活动，正好 500 元不减（实付 500.0，应为 450.0），订单号 `ORD1F35C449A2`
- **边界三点**：495 → 495.0 ✅；**500 → 500.0 ❌**；598 → 548.0 ✅。只有临界点错，普通用例测不出来
- **用例**：`test_full_reduction_exact_500`、`test_order_from_csv[TC07]`
- **根因**：`mock_server.py:143` 判断写成 `amount > 500`，应为 `amount >= 500`
- **修复**：改为 `>=`（`mock_server_fixed.py:126`）
- **业务影响**：用户投诉「说好的满减没减」，属资损与口碑问题

### 缺陷 3：重复提交产生两笔订单（严重 / P1）

- **现象**：同一 `request_id` 提交两次，返回两个订单号 `ORDBC1C6021A6` / `ORD21437E5C18`，库存 10 → 8
- **复现率**：10/10（串行请求即必现，不依赖并发）
- **用例**：`test_idempotent_submit`
- **根因**：`mock_server.py:123` 把 `request_id` 读进来了，但全文没有任何查重逻辑，`:147` 无条件生成新订单号。接口声明了幂等键却不实现，等于把防重责任推给客户端
- **修复**：`REQUEST_CACHE` 记录 `request_id → order_id`，命中直接返回原单；查重与落单必须在同一把锁内，否则并发重试照样穿透（`mock_server_fixed.py:114-115, 141-142`）
- **业务影响**：用户手抖连点或网络重试会被重复扣款

### 缺陷 4：登录空请求体绕过（致命 / P0，加用例时新发现）

- **现象**：`POST /api/login` 请求体为 `{}` 时返回 **200** 并签发可用 token：`{"code":0,"data":{"token":"0443…","username":null}}`，拿它下单还返回 201（`username: null` 的订单入库）
- **修复前修复版**：`TOKENS[token] = data["username"]` 抛 `KeyError: 'username'`，handler 线程崩溃、连接被断开（同样不是 401）
- **用例**：`test_login_missing_fields[payload0]`（设计「登录缺字段」边界用例时发现）
- **根因**：`mock_server.py:100` `USERS.get(None) != None` 为假（`USERS.get(None)` 返回 `None`）→ 绕过 401 分支；随后照样签发 token
- **修复**：先判空再比对 —— `if not username or not password or USERS.get(username) != password: return 401`（`mock_server_fixed.py:84-89`）
- **业务影响**：认证绕过，任何人无凭据即可拿到登录态并下单，属安全类致命缺陷

### 缺陷 5：库存扣减未做二次校验

与缺陷 1 同源（同一个临界区），单独列出来是因为它的修复动作不同：加锁只解决「同时进入」的问题，锁内还要再校验一次库存，才能挡住「排队时前一个请求已把库存买空」的情况。所以归并成 1 个 Issue，修复里写两条。

### 缺陷是怎么管的

不是写在文档里，而是走 GitHub Issues：

1. `.github/ISSUE_TEMPLATE/bug_report.md` 固定 8 字段（标题 / 环境 / 前置条件 / 复现步骤 / 预期 / 实际 / 严重程度 / 优先级），新建 Issue 时自动套用
2. 正文里的「实际结果」必须给数字或订单号，不接受「结果不对」
3. 严重程度（影响多大）和优先级（多急）分开填，不混为一谈
4. 修复后用 `repro/repro_defects.py` 或 pytest 回归，把输出贴成 Issue 评论，再关闭
5. 实际状态：GitHub Issues **#1 / #2 / #3 / #4 均已 Closed**，每个 Issue 下各贴 1 条「修复位置 + 回归命令 + 结果」验证评论（可在仓库 Issues 页逐条点开查验）

## 五、测试设计思路

1. **先划分场景**：把链路拆成「鉴权 → 参数 → 库存 → 金额 → 并发 → 幂等 → 契约 / 重置」多段，每段独立设计用例
2. **异常优先**：正常流只需 1-2 条，重点放在参数异常、库存不足、未登录、缺字段等分支上
3. **边界必测**：满减门槛 495 / 500 / 598 三点；库存「刚好买空」与「超 1 件」；数量 0、负数、字符串、小数
4. **每个缺陷配对照用例**：并发超卖 ↔ 库存充足并发全成；同键幂等 ↔ 异键两笔独立订单——防「修过头」也防「修不全」
5. **加用例就会挖新问题**：补「登录缺字段」用例时挖出空请求体绕过（缺陷 4），继续补进缺陷清单和 Issue
6. **每条用例独立**：靠 fixture 重置数据，保证失败可复现、不影响其他用例

## 六、可继续完善的方向

- 接入 Allure 生成可视化测试报告
- 增加数据库断言，校验订单落库与库存一致性
- 用 GitHub Actions 做持续集成，每次提交自动跑回归
