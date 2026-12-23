"""
把 docs/issues/*.md 生成为一个「一键提交 GitHub Issue」的本地页面。

为什么要有这个脚本：正文改了就重新生成，页面永远和仓库里的缺陷报告一致，
不会出现「页面上是旧版本、Issue 里是新版本」这种自相矛盾。

用法：python tools/build_issue_page.py
输出：桌面/GitHub-Issue一键提交.html（同时复制一份到项目 docs/ 下）
"""
import html
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
ISSUE_DIR = ROOT / "docs" / "issues"
REPO = "chen-011/api-auto-test"
OUT_NAME = "GitHub-Issue一键提交.html"

files = sorted(ISSUE_DIR.glob("BUG-*.md"))
assert files, f"没找到缺陷报告：{ISSUE_DIR}"

items = []
for f in files:
    md = f.read_text(encoding="utf-8").strip()
    m = re.search(r"^##\s*1\.\s*标题\s*\n+\s*(.+)$", md, re.M)
    title = m.group(1).strip() if m else f.stem
    items.append({"title": title, "md": md, "file": f.name})

# 关单前贴在 Issue 下的验证评论（回归证据），按 BUG 顺序
COMMENTS = [
    """**修复验证**

修复位置：`mock_server_fixed.py:113-122` —— 把「二次校验 + 扣库存」放进同一个 `with ORDER_LOCK` 临界区。

回归命令与结果：

```bash
MOCK_VERSION=fixed python repro/repro_defects.py 01
```

> 成功 5 单，剩余库存 0，退出码 0

全量回归 `MOCK_VERSION=fixed pytest`：64 passed，本缺陷对应用例 `test_concurrent_oversell` 通过。验证通过，关闭。""",
    """**修复验证**

修复位置：`mock_server_fixed.py:126` —— `amount > 500` 改为 `amount >= 500`。

回归命令与结果：

```bash
MOCK_VERSION=fixed python repro/repro_defects.py 02
```

> 应付 450.0，退出码 0

边界三点复测：495 → 495.0、500 → **450.0**、598 → 548.0，全部符合促销规则。全量回归 64 passed。验证通过，关闭。""",
    """**修复验证**

修复位置：`mock_server_fixed.py:114-115, 141-142` —— 用 `REQUEST_CACHE` 记录 `request_id → order_id`，命中直接返回原单；查重与落单放在同一把锁内，避免并发重试穿透。

回归命令与结果：

```bash
MOCK_VERSION=fixed python repro/repro_defects.py 03
```

> 两次请求返回同一 order_id，库存 10 → 9，退出码 0

全量回归 64 passed，本缺陷对应用例 `test_idempotent_submit` 通过。验证通过，关闭。""",
    """**修复验证**

修复位置：`mock_server_fixed.py:84-89` —— 登录先把 `username`、`password` 取出判空，再比对密码：`if not username or not password or USERS.get(username) != password: return 401`。

回归命令与结果：

```bash
MOCK_VERSION=fixed python -m pytest test_order.py::test_login_missing_fields -v
```

> 4 条（`{}` / 缺密码 / 缺用户名 / 空用户名）全部 401 通过，退出码 0

全量回归 `MOCK_VERSION=fixed pytest`：64 passed。空 body 不再签发 token，也不再抛 `KeyError` 断连。验证通过，关闭。""",
]


def card(i, it):
    comment = COMMENTS[i] if i < len(COMMENTS) else ""
    return f"""
  <section class="card" id="card{i}">
    <div class="head">
      <span class="no">BUG-0{i + 1}</span>
      <h2>{html.escape(it['title'])}</h2>
    </div>
    <div class="meta">源文件：<code>docs/issues/{html.escape(it['file'])}</code></div>
    <div class="btns">
      <button class="primary" onclick="openIssue({i})">① 打开新建页并复制正文</button>
      <button onclick="copyOnly({i})">② 只复制正文</button>
      <button onclick="copyComment({i})">③ 复制验证评论</button>
      <label class="chk"><input type="checkbox" id="ck{i}" onchange="mark({i})"> 已提交</label>
    </div>
    <details>
      <summary>展开看正文</summary>
      <pre id="pre{i}">{html.escape(it['md'])}</pre>
    </details>
    <details>
      <summary>展开看验证评论（修复回归通过后贴这个再关单）</summary>
      <pre>{html.escape(comment)}</pre>
    </details>
  </section>
  <script type="text/plain" id="md{i}">{it['md']}</script>
  <script type="text/plain" id="cmt{i}">{comment}</script>"""


cards = "".join(card(i, it) for i, it in enumerate(items))
titles_js = ",\n  ".join('"' + it["title"].replace('"', '\\"') + '"' for it in items)

doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GitHub Issue 一键提交</title>
<style>
:root{{--bg:#f7f9fc;--card:#fff;--ink:#1e293b;--sub:#64748b;--line:#e2e8f0;--blue:#2563eb;--green:#059669;--amber:#d97706;--red:#dc2626}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--bg);color:var(--ink);font-family:-apple-system,"Microsoft YaHei","PingFang SC",sans-serif;line-height:1.7;padding:26px 16px 70px;font-size:14px}}
.wrap{{max-width:900px;margin:0 auto}}
header{{background:linear-gradient(135deg,#0f172a,#1d4ed8);color:#fff;border-radius:14px;padding:24px 28px;margin-bottom:18px}}
header h1{{margin:0 0 8px;font-size:23px}}
header p{{margin:0;opacity:.93;font-size:13.5px}}
.flow{{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 22px}}
.step{{flex:1 1 150px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 13px;font-size:12.5px;color:var(--sub)}}
.step b{{display:block;color:var(--ink);font-size:13px;margin-bottom:2px}}
.step.on{{border-color:#bfdbfe;background:#eff6ff}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:14px}}
.card.done{{border-color:#a7f3d0;background:#f0fdf9}}
.head{{display:flex;align-items:flex-start;gap:10px;flex-wrap:wrap}}
.no{{font-size:11px;font-weight:700;color:#fff;background:var(--red);padding:2px 9px;border-radius:20px;margin-top:4px;white-space:nowrap}}
.head h2{{font-size:15.5px;font-weight:600;line-height:1.5;flex:1}}
.meta{{font-size:12px;color:var(--sub);margin:6px 0 12px}}
.meta code,.step code{{background:#f1f5f9;padding:1px 5px;border-radius:4px;font-size:11.5px;color:#0f766e}}
.btns{{display:flex;gap:9px;flex-wrap:wrap;align-items:center}}
button{{font-family:inherit;font-size:13px;padding:8px 14px;border-radius:8px;border:1px solid var(--line);background:#fff;color:var(--ink);cursor:pointer}}
button:hover{{background:#f8fafc}}
button.primary{{background:var(--blue);border-color:var(--blue);color:#fff;font-weight:600}}
button.primary:hover{{background:#1d4ed8}}
.chk{{font-size:12.5px;color:var(--sub);display:flex;align-items:center;gap:5px;margin-left:auto;cursor:pointer}}
details{{margin-top:12px}}
summary{{cursor:pointer;font-size:12.5px;color:var(--blue);outline:none}}
pre{{background:#0f172a;color:#e2e8f0;padding:14px 16px;border-radius:9px;overflow:auto;font-size:12px;line-height:1.6;margin-top:9px;max-height:340px;white-space:pre-wrap;word-break:break-word}}
.tip{{background:#fffbeb;border:1px solid #fde68a;border-left:4px solid var(--amber);border-radius:9px;padding:13px 17px;font-size:13px;margin:20px 0}}
.tip b{{color:#92400e}}
.foot{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 22px;margin-top:22px;font-size:13.5px}}
.foot h3{{font-size:15px;margin-bottom:8px}}
.foot ol{{margin:6px 0 0 20px;color:#334155}}
.foot li{{margin:7px 0}}
kbd{{background:#f1f5f9;border:1px solid #cbd5e1;border-bottom-width:2px;border-radius:5px;padding:1px 6px;font-size:12px;font-family:Consolas,monospace}}
#toast{{position:fixed;left:50%;bottom:34px;transform:translateX(-50%) translateY(20px);background:#0f172a;color:#fff;padding:11px 20px;border-radius:9px;font-size:13.5px;opacity:0;pointer-events:none;transition:.25s;z-index:99;max-width:88vw;text-align:center}}
#toast.show{{opacity:1;transform:translateX(-50%) translateY(0)}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>4 个 Issue，走完整个缺陷生命周期</h1>
    <p>仓库 chen-011/api-auto-test · 缺陷正文已按 8 字段写好，点按钮 → GitHub 页面打开 → <kbd>Ctrl</kbd>+<kbd>V</kbd> → 提交（#1~#4 现已全部 Closed）</p>
  </header>

  <div class="flow">
    <div class="step on"><b>1 建单</b>本页三张卡片</div>
    <div class="step"><b>2 修复</b>mock_server_fixed.py 里已修</div>
    <div class="step"><b>3 回归</b>repro_defects.py 退出码 0</div>
    <div class="step"><b>4 补评论 + 关闭</b>贴回归结果再关单</div>
  </div>

  <div class="tip">
    <b>先看这一句：</b>页面打开后是空的属于正常 —— 正文在你剪贴板里，直接 <kbd>Ctrl</kbd>+<kbd>V</kbd> 就粘进说明框了。
    浏览器如果弹「是否允许此网站打开弹窗」，允许即可。
  </div>
{cards}

  <div class="foot">
    <h3>建完之后，把生命周期走完（这一步才值钱）</h3>
    <ol>
      <li>对每个 Issue 点 <b>Comment</b>，贴一条回归证据，例如：<br>
        <code>MOCK_VERSION=fixed python repro/repro_defects.py 01</code> → 成功 5 单、库存 0、退出码 0，验证通过。</li>
      <li>再点 <b>Close as completed</b> 关单。状态从 Open → Closed 的时间线，就是「缺陷闭环」的证据。</li>
      <li>面试怎么讲：<br>
        「我提的 3 个缺陷里，2 个是资损类（超卖、重复扣库存），1 个是差一错误。每个都写了可复现脚本和复现率，
         修复后我用同一套脚本做回归，退出码 0 才关单。」</li>
    </ol>
  </div>
</div>
<div id="toast"></div>

<script>
const REPO = "{REPO}";
const TITLES = [
  {titles_js}
];

function toast(msg, ms) {{
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.remove('show'), ms || 2600);
}}

function bodyOf(i) {{
  return document.getElementById('md' + i).textContent.trim();
}}

function copySync(text) {{
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.position = 'fixed';
  ta.style.top = '-9999px';
  ta.setAttribute('readonly', '');
  document.body.appendChild(ta);
  ta.select();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try {{ ok = document.execCommand('copy'); }} catch (e) {{ ok = false; }}
  ta.remove();
  if (!ok && navigator.clipboard) {{
    navigator.clipboard.writeText(text).then(() => toast('正文已复制到剪贴板')).catch(() => {{}});
    return true;
  }}
  return ok;
}}

function openIssue(i) {{
  const ok = copySync(bodyOf(i));
  window.open('https://github.com/' + REPO + '/issues/new?labels=bug&title=' + encodeURIComponent(TITLES[i]), '_blank');
  toast(ok ? '已打开新建页，正文已复制 → 在说明框按 Ctrl+V' : '新建页已打开，请点「只复制正文」再粘贴', 4200);
}}

function copyOnly(i) {{
  copySync(bodyOf(i)) ? toast('正文已复制 → 去 GitHub 说明框按 Ctrl+V') : toast('复制失败，请展开正文手动选中复制');
}}

function copyComment(i) {{
  const text = document.getElementById('cmt' + i).textContent.trim();
  copySync(text) ? toast('验证评论已复制 → 贴到 Issue 评论框再关单') : toast('复制失败，请展开评论手动选中复制');
}}

function mark(i) {{
  const ck = document.getElementById('ck' + i);
  document.getElementById('card' + i).classList.toggle('done', ck.checked);
  try {{
    const s = JSON.parse(localStorage.getItem('issue_done_v1') || '{{}}');
    s[i] = ck.checked;
    localStorage.setItem('issue_done_v1', JSON.stringify(s));
  }} catch (e) {{}}
}}

try {{
  const s = JSON.parse(localStorage.getItem('issue_done_v1') || '{{}}');
  Object.keys(s).forEach(k => {{
    const ck = document.getElementById('ck' + k);
    if (ck) {{ ck.checked = !!s[k]; mark(k); }}
  }});
}} catch (e) {{}}
</script>
</body>
</html>
"""

targets = [pathlib.Path("D:/D桌面") / OUT_NAME, ROOT / "docs" / OUT_NAME]
for t in targets:
    t.parent.mkdir(parents=True, exist_ok=True)
    t.write_text(doc, encoding="utf-8")
    print(f"已生成：{t}（{len(doc)} 字符）")
