import base64
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONF = json.loads((ROOT / "settings.json").read_text(encoding="utf-8"))
USERS = ("admin", "alice", "bob")
WRITES = {"Mint", "Transfer"}

def parse_json(text):
    decoder = json.JSONDecoder()
    for i, char in enumerate(text):
        if char != "{":
            continue
        try:
            obj, end = decoder.raw_decode(text[i:])
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    raise RuntimeError("CMC没有返回JSON：" + text[-1500:])

def run_cmc(args):
    p = subprocess.run(
        [str(Path(CONF["cmc_dir"]) / "cmc"), *args],
        cwd=CONF["cmc_dir"], capture_output=True,
        text=True, encoding="utf-8", timeout=75)
    if p.returncode:
        raise RuntimeError((p.stdout + "\n" + p.stderr)[-3000:])
    return parse_json(p.stdout)

def sdk_args(user):
    if user not in USERS:
        raise ValueError("未知账户")
    return ["--sdk-conf-path=" + str(ROOT / "config" / (user + ".yml")),
            "--enable-cert-hash=false"]

def call(user, method, params=None):
    result = {"user": user, "method": method, "params": params or {},
              "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    write = method in WRITES
    try:
        args = ["client", "contract", "user", "invoke" if write else "get",
                "--contract-name=" + CONF["contract"], "--method=" + method,
                "--params=" + json.dumps(params or {}, ensure_ascii=False),
                *sdk_args(user)]
        if write:
            args += ["--sync-result=true", "--timeout=60"]

        raw = run_cmc(args)
        result["raw"] = raw
        result["tx_id"] = raw.get("tx_id", "")
        result["height"] = raw.get("tx_block_height")
        cr = raw.get("contract_result")

        if not isinstance(cr, dict):
            raise RuntimeError("回执缺少contract_result")
        if int(raw.get("code", 0)) != 0 or int(cr.get("code", 0)) != 0:
            detail = cr.get("result") or ""
            try:
                detail = base64.b64decode(
                    detail, validate=True
                ).decode("utf-8")
            except Exception:
                detail = ""
            raise RuntimeError(
                detail or str(cr.get("message") or raw.get("message") or raw)
            )

        encoded = cr.get("result") or ""
        text = base64.b64decode(encoded, validate=True).decode("utf-8")
        try:
            result["data"] = json.loads(text)
        except ValueError:
            result["data"] = text
        result["ok"] = True
    except Exception as exc:
        result.update(ok=False, error=str(exc))
        if isinstance(exc, subprocess.TimeoutExpired):
            result["error"] = "CMC等待超时，交易状态待核实；不要立即重复提交"

    if write:
        with (ROOT / "results" / "operations.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
    return result

def required(user, method, params=None):
    r = call(user, method, params)
    if not r["ok"]:
        raise RuntimeError(r["error"])
    return r["data"]

def identities():
    values = {u: required(u, "WhoAmI") for u in USERS}
    if len(set(values.values())) != 3:
        raise RuntimeError("三个SDK配置没有对应三个不同的调用身份")
    info = required("admin", "Info")
    if info["admin"] != values["admin"]:
        raise RuntimeError("部署者与admin配置不一致")
    return values

def query(kind, value):
    return run_cmc(["query", kind, str(value), "--chain-id=chain1",
                    *sdk_args("admin")])

def verify():
    ids = identities()
    info = required("admin", "Info")
    balances = {
        u: int(required("admin", "BalanceOf", {"account": a}))
        for u, a in ids.items()
    }
    print(json.dumps({
        "contract": CONF["contract"], "accounts": ids,
        "info": info, "balances": balances
    }, ensure_ascii=False, indent=2))

    if balances != {"admin": 0, "alice": 750, "bob": 250} or int(info["total_supply"]) != 1000:
        raise RuntimeError("数值与本说明的一轮测试不一致，请核对是否重复铸造/转账")

    rows = [
        json.loads(x) for x in
        (ROOT / "results" / "operations.jsonl").read_text(
            encoding="utf-8").splitlines()
    ]
    r = next(x for x in reversed(rows)
             if x["method"] == "Transfer" and x["ok"])
    txid = r["tx_id"]
    if not txid:
        raise RuntimeError("成功转账回执缺少交易ID")

    tx = query("tx", txid)
    block = query("block-by-txid", txid)["block"]
    h = int(block["header"]["block_height"])

    if tx["transaction"]["payload"]["tx_id"] != txid or int(tx["block_height"]) != h:
        raise RuntimeError("交易ID或区块高度不一致")

    matched = [t for t in block["txs"] if t["payload"]["tx_id"] == txid]
    if len(matched) != 1 or matched[0]["payload"]["contract_name"] != CONF["contract"]:
        raise RuntimeError("区块中没有找到本次合约交易")
    if matched[0]["payload"]["method"] != "Transfer":
        raise RuntimeError("方法名不是Transfer")

    bh = block["header"]["block_hash"]
    by_height = query("block-by-height", h)["block"]
    if by_height["header"]["block_hash"] != bh:
        raise RuntimeError("按高度回查的哈希不一致")

    if len(bh) == 64 and all(c in "0123456789abcdefABCDEF" for c in bh):
        hash_hex = bh
    else:
        hash_hex = base64.b64decode(bh, validate=True).hex()

    by_hash = query("block-by-hash", hash_hex)["block"]
    if by_hash["header"]["block_hash"] != bh:
        raise RuntimeError("按哈希回查的区块不一致")

    evidence = {
        "tx_id": txid, "height": h, "block_hash_hex": hash_hex,
        "transaction": tx, "block": block
    }
    (ROOT / "results" / "verified-transaction.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    print("验证通过：A=750，B=250，总量=1000")
    print("交易、按交易查块、按高度查块、按哈希查块一致")
    print("tx_id =", txid, "\nheight =", h, "\nblock_hash =", hash_hex)

if __name__ == "__main__":
    if sys.argv[1] == "identities":
        print(json.dumps(identities(), ensure_ascii=False, indent=2))
    elif sys.argv[1] == "verify":
        verify()
    else:
        reply = call(
            sys.argv[1], sys.argv[2],
            json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        )
        print(json.dumps(reply, ensure_ascii=False, indent=2))
        sys.exit(0 if reply["ok"] else 1)
