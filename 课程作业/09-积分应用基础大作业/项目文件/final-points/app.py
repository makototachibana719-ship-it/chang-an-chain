import getpass
import json
import secrets
import sys

from flask import (
    Flask, abort, redirect, render_template_string,
    request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash
from chain import ROOT, CONF, USERS, call, identities, required

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax"
)

LABELS = {"admin": "积分管理员", "alice": "用户A", "bob": "用户B"}
ACCOUNTS = {}
PASSWORDS = {}
LAST = {}

PAGE = """
<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>做的全队校园积分系统</title>
<style>
body{font-family:Arial,"Microsoft YaHei",sans-serif;background:#f3f6fa;color:#172b4d;margin:0}
main{max-width:1050px;margin:35px auto;padding:25px;background:white;border-radius:12px}
h1{margin-top:0;color:#174b84}small{color:#52657a}
section{border:1px solid #dce3ed;padding:18px;margin:18px 0;border-radius:8px}
input,select,button{padding:10px;margin:6px;border:1px solid #bdcbdc;border-radius:5px}
button{background:#174b84;color:white;cursor:pointer}
table{width:100%;border-collapse:collapse}
td,th{text-align:left;padding:10px;border-bottom:1px solid #dce3ed}
.addr{font-family:monospace;overflow-wrap:anywhere}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6fa;padding:16px}
.ok{color:#137547}.bad{color:#b42318}
</style><main>
<h1>做的全队校园积分管理系统</h1>
<p>合约：{{contract}}　链：chain1　积分单位：POINT（整数）</p>
{% if message %}<p class="bad">{{message}}</p>{% endif %}
{% if not user %}
<section><h2>登录</h2>
<form method="post" action="/login">
<input type="hidden" name="csrf" value="{{csrf}}">
<select name="user">
{% for u in users %}
<option value="{{u}}">{{labels[u]}}（{{u}}）</option>
{% endfor %}
</select>
<input type="password" name="password" placeholder="本次设置的网页登录密码" required>
<button>登录</button>
</form></section>
{% else %}
<p>当前账户：<b>{{labels[user]}}（{{user}}）</b></p>
<p class="addr">实际签名地址：{{accounts[user]}}</p>
<form method="post" action="/logout">
<input type="hidden" name="csrf" value="{{csrf}}">
<button>退出并切换账户</button>
</form>

<section><h2>链上余额</h2>
<p>积分名称：{{info.name}}　总发行量：<b>{{info.total_supply}}</b></p>
<table><tr><th>账户</th><th>真实链上地址</th><th>余额</th></tr>
{% for u in users %}
<tr><td>{{labels[u]}}</td>
<td class="addr">{{accounts[u]}}</td><td>{{balances[u]}}</td></tr>
{% endfor %}
</table>
<p><a href="/">刷新链上状态</a></p>
</section>

<section><h2>积分操作</h2>
<form method="post" action="/operate">
<input type="hidden" name="csrf" value="{{csrf}}">
<select name="method">
<option value="BalanceOf">查询余额</option>
<option value="Transfer">转账</option>
<option value="Mint">管理员铸造／权限验证</option>
</select>
<select name="target">
{% for u in users %}
<option value="{{u}}" {% if u=='alice' %}selected{% endif %}>{{labels[u]}}</option>
{% endfor %}
</select>
<input name="amount" placeholder="转账或铸造数量，如1000">
<button>执行一次</button>
</form>
<small>转账从当前登录账户扣款。铸造权限由链上合约判定；普通用户可在此验证拒绝结果。</small>
</section>

{% if result %}
<section>
<h2 class="{{'ok' if result.ok else 'bad'}}">
{{'操作成功' if result.ok else '操作失败'}}
</h2>
{% if not result.ok %}<p class="bad">{{result.error}}</p>{% endif %}
<p>签名账户：{{result.user}}　方法：{{result.method}}</p>
<p class="addr">交易ID：{{result.get('tx_id','')}}　回执高度：{{result.get('height','')}}</p>
<pre>{{result | tojson(indent=2)}}</pre>
</section>
{% endif %}
{% endif %}
</main></html>
"""

@app.before_request
def csrf_check():
    session.setdefault("csrf", secrets.token_hex(24))
    if request.method == "POST":
        if not secrets.compare_digest(
                session["csrf"], request.form.get("csrf", "")):
            abort(400, "页面已失效，请刷新后重试")

def page(message="", result=None):
    user = session.get("user")
    info, balances = {}, {}
    if user:
        try:
            info = required(user, "Info")
            balances = {
                u: required(user, "BalanceOf", {"account": a})
                for u, a in ACCOUNTS.items()
            }
        except Exception as exc:
            message = "链上状态查询失败：" + str(exc)
    return render_template_string(
        PAGE, user=user, users=USERS, labels=LABELS, accounts=ACCOUNTS,
        contract=CONF["contract"], csrf=session["csrf"], info=info,
        balances=balances, message=message, result=result
    )

@app.get("/")
def index():
    return page(result=LAST.get(session.get("user")))

@app.post("/login")
def login():
    user = request.form.get("user", "")
    if user not in PASSWORDS or not check_password_hash(
            PASSWORDS[user], request.form.get("password", "")):
        return page("账户或密码错误"), 401
    session.clear()
    session.update(user=user, csrf=secrets.token_hex(24))
    return redirect(url_for("index"))

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.post("/operate")
def operate():
    user = session.get("user")
    if user not in USERS:
        return redirect(url_for("index"))

    method = request.form.get("method", "")
    target = request.form.get("target", "")
    if method not in {"BalanceOf", "Mint", "Transfer"} or target not in USERS:
        abort(400, "操作或目标账户无效")

    amount = request.form.get("amount", "").strip()
    params = {"account": ACCOUNTS[target]}
    if method == "Mint":
        params["amount"] = amount
    elif method == "Transfer":
        params = {
            "from": ACCOUNTS[user],
            "to": ACCOUNTS[target],
            "amount": amount
        }

    LAST[user] = call(user, method, params)
    return redirect(url_for("index"))

if __name__ == "__main__":
    password_file = ROOT / "users.json"
    if len(sys.argv) > 1 and sys.argv[1] == "init":
        if password_file.exists():
            raise SystemExit("users.json已存在，跳过初始化即可")
        hashes = {}
        for user in USERS:
            first = getpass.getpass(
                "设置" + LABELS[user] + "的网页密码（至少8位）：")
            second = getpass.getpass("再输入一次：")
            if len(first) < 8 or first != second:
                raise SystemExit("密码不足8位或两次不一致，请重新运行")
            hashes[user] = generate_password_hash(first)

        password_file.write_text(json.dumps(hashes), encoding="utf-8")
        password_file.chmod(0o600)
        print("三账户网页密码已设置，只保存密码哈希")
    else:
        PASSWORDS = json.loads(password_file.read_text(encoding="utf-8"))
        ACCOUNTS = identities()
        print("真实账户：", json.dumps(ACCOUNTS, ensure_ascii=False))
        app.run(host="0.0.0.0", port=5000, debug=False, threaded=False)
