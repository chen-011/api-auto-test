"""
缺陷复现脚本 —— 不依赖 pytest，单独跑，用来给缺陷单/Issue 提供可复现的实测数据。

用法（在 ecommerce-api-test 目录下执行）：
    python repro/repro_defects.py 01      # 复现缺陷1：并发超卖
    python repro/repro_defects.py 02      # 复现缺陷2：满减边界差一错误
    python repro/repro_defects.py 03      # 复现缺陷3：幂等缺失
    python repro/repro_defects.py 04      # 复现缺陷4：登录空请求体绕过
    python repro/repro_defects.py all     # 四个一起跑

验证修复效果（打完补丁后，用同一套脚本回归）：
    MOCK_VERSION=fixed python repro/repro_defects.py all

退出码：0 = 全部符合预期（无缺陷）；1 = 有场景命中缺陷。
—— 也就是说，这个脚本本身就是回归门禁：修完了跑一遍，退出码必须是 0。
"""
import concurrent.futures
import importlib
import os
import sys
import threading
import time

import requests

sys.stdout.reconfigure(encoding="utf-8")
# 脚本在 repro/ 子目录里，要能 import 到上一级的被测服务
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

VERSION = os.environ.get("MOCK_VERSION", "")
_MODULES = {"fixed": "mock_server_fixed", "nolock": "mock_server_nolock"}
_mod = importlib.import_module(_MODULES.get(VERSION, "mock_server"))
BASE_URL = f"http://{_mod.HOST}:{_mod.PORT}"
VERSION_NAME = _MODULES.get(VERSION, "mock_server") + ".py"


def start_server():
    threading.Thread(target=_mod.run_server, daemon=True).start()
    for _ in range(100):
        try:
            requests.get(f"{BASE_URL}/api/products", timeout=1)
            return
        except requests.exceptions.ConnectionError:
            time.sleep(0.1)
        except requests.exceptions.ReadTimeout:
            time.sleep(0.1)
    raise SystemExit("被测服务启动超时")


def login():
    r = requests.post(f"{BASE_URL}/api/login",
                      json={"username": "test01", "password": "123456"}, timeout=5)
    return r.json()["data"]["token"]


def reset():
    requests.post(f"{BASE_URL}/api/admin/reset", timeout=5)


def get_stock(product_id):
    for p in requests.get(f"{BASE_URL}/api/products", timeout=5).json()["data"]:
        if p["id"] == product_id:
            return p["stock"]
    return None


def buy(headers, product_id, quantity=1, request_id=None):
    payload = {"product_id": product_id, "quantity": quantity}
    if request_id:
        payload["request_id"] = request_id
    return requests.post(f"{BASE_URL}/api/orders", headers=headers,
                         json=payload, timeout=10)


def bug01_oversell():
    """缺陷1：先查库存、后扣库存，中间有 50ms 耗时且不加锁 → 并发超卖"""
    reset()
    headers = {"Authorization": f"Bearer {login()}"}

    def one(_):
        r = buy(headers, product_id=2, quantity=1)
        return r.status_code, (r.json().get("data") or {}).get("order_id")

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(one, range(10)))

    success = [oid for code, oid in results if code == 201]
    stock = get_stock(2)

    print(f"[场景] 商品2(无线鼠标) 初始库存 5，10 个线程并发各下 1 单")
    print(f"[期望] 成功 5 单，剩余库存 0")
    print(f"[实际] 成功 {len(success)} 单，剩余库存 {stock}")
    if success:
        print(f"[订单] 共 {len(success)} 笔，前 3 笔：{success[:3]}")
    ok = len(success) == 5 and stock == 0
    print(f"[结论] {'符合预期' if ok else '缺陷复现：超卖 ' + str(len(success) - 5) + ' 件'}")
    return ok


def bug02_threshold():
    """缺陷2：满 500 减 50，代码写成 amount > 500，正好 500 元不享受优惠"""
    reset()
    headers = {"Authorization": f"Bearer {login()}"}
    r = buy(headers, product_id=4, quantity=2)     # 250 x 2 = 正好 500
    data = r.json().get("data") or {}
    amount = data.get("amount")

    print(f"[场景] 商品4(头戴耳机) 单价 250，买 2 件 = 订单金额 500.00")
    print(f"[期望] 满 500 减 50 → 应付 450.00")
    print(f"[实际] 应付 {amount}（订单号 {data.get('order_id')}）")
    ok = amount == 450.0
    print(f"[结论] {'符合预期' if ok else '缺陷复现：少减了 50 元'}")
    return ok


def bug03_idempotent():
    """缺陷3：服务端不认 request_id，同一幂等键重复提交生成两笔订单、扣两次库存"""
    reset()
    headers = {"Authorization": f"Bearer {login()}"}
    req_id = "REQ_IDEMPOTENT_001"

    r1 = buy(headers, product_id=1, quantity=1, request_id=req_id)
    r2 = buy(headers, product_id=1, quantity=1, request_id=req_id)
    oid1 = (r1.json().get("data") or {}).get("order_id")
    oid2 = (r2.json().get("data") or {}).get("order_id")
    stock = get_stock(1)

    print(f"[场景] 商品1(机械键盘) 初始库存 10，同一 request_id={req_id} 提交两次")
    print(f"[期望] 返回同一笔订单，库存只扣 1 次 → 9")
    print(f"[实际] 生成 {oid1} / {oid2}，库存 {stock}")
    ok = oid1 == oid2 and stock == 9
    print(f"[结论] {'符合预期' if ok else '缺陷复现：重复扣库存 ' + str(10 - stock) + ' 件'}")
    return ok


def bug04_empty_login():
    """缺陷4：登录空 body（{}）时 username/password 都是 None，None != None 为假 → 被绕过签发 token"""
    reset()
    try:
        r = requests.post(f"{BASE_URL}/api/login", json={}, timeout=5)
        code, body = r.status_code, r.text[:120]
    except requests.exceptions.RequestException as e:   # 修复前修复版会 KeyError 断连
        code, body = "连接异常", type(e).__name__
    print("[场景] POST /api/login，请求体为空 JSON {}")
    print("[期望] 401 + code 40101「用户名或密码错误」，不签发 token")
    print(f"[实际] HTTP {code}，响应 {body}")
    ok = code == 401
    print(f"[结论] {'符合预期' if ok else '缺陷复现：空请求体也能登录（应 401）'}")
    return ok


CASES = {"01": bug01_oversell, "02": bug02_threshold, "03": bug03_idempotent, "04": bug04_empty_login}


def main():
    arg = (sys.argv[1] if len(sys.argv) > 1 else "all").lower()
    todo = CASES if arg == "all" else ({arg: CASES[arg]} if arg in CASES else None)
    if not todo:
        print(f"用法：python {sys.argv[0]} [01|02|03|04|all]")
        raise SystemExit(2)

    print(f"=== 被测版本：{VERSION_NAME} ===\n")
    start_server()
    all_ok = True
    for key, fn in todo.items():
        print(f"---------- 缺陷 {key} ----------")
        ok = fn()
        all_ok = all_ok and ok
        print()

    print("=== 全部符合预期，未命中缺陷 ===" if all_ok else "=== 有场景命中缺陷（退出码 1）===")
    raise SystemExit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
