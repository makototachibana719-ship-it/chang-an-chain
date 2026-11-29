#!/usr/bin/env python3
import copy
import csv
import json
import math
import os
import random
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

W = Path(os.environ["CM_WORK"]).resolve()
OLD = Path(os.environ["OLD"]).resolve()
S = W / "chainmaker-go"
CMC = S / "tools/cmc"
BUILD = S / "build"
REL = BUILD / "release"
ACTIVE = W / "current-1022.json"
FACT = os.environ.get("FACT", "fact_zuodequandui_1022")
DBS = ("blockdb_config", "statedb_config", "historydb_config", "resultdb_config")
CASES = {"tbft-level": (1, "leveldb"), "raft-level": (4, "leveldb"),
         "tbft-badger": (1, "badgerdb")}


def cmd(args, cwd=None, timeout=120):
    p = subprocess.run(list(map(str, args)), cwd=cwd, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if p.returncode:
        raise RuntimeError((p.stderr + "\n" + p.stdout).strip()[-2200:])
    return p.stdout


def run_script(name, *args):
    subprocess.run(["bash", name, *map(str, args)], cwd=S / "scripts", check=True)


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load(path):
    return json.loads(path.read_text())


def state():
    if not ACTIVE.exists():
        raise RuntimeError("没有活动的1022实验轮次；请先执行up")
    return load(ACTIVE)


def output_dir():
    return Path(state()["result"])


def wait_for(fn, seconds=90):
    end = time.monotonic() + seconds
    last = "条件未满足"
    while time.monotonic() < end:
        try:
            value = fn()
            if value:
                return value
        except (RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
            last = str(e)
        time.sleep(2)
    raise RuntimeError(f"等待超时：{last}")


def sdk(node):
    return output_dir() / f"node{node}.yml"


def cm(args, node=1, timeout=75):
    raw = cmd(["./cmc", *args, f"--sdk-conf-path={sdk(node)}",
               "--enable-cert-hash=false"], cwd=CMC, timeout=timeout)
    try:
        return json.loads(raw)
    except ValueError as e:
        raise RuntimeError("CMC未返回完整JSON：\n" + raw[-1600:]) from e


def receipt(args, timeout=75):
    r = cm(args, timeout=timeout)
    cr = r.get("contract_result")
    good = (0, "0", "SUCCESS")
    if (r.get("code", 0) not in good or not isinstance(cr, dict)
            or cr.get("code", 0) not in good or not r.get("tx_id")
            or int(r.get("tx_block_height") or 0) <= 0):
        raise RuntimeError("交易未得到成功上链回执：" + json.dumps(r, ensure_ascii=False))
    return r


def query(kind, *args, node=1):
    return cm(["query", kind, *map(str, args), "--chain-id=chain1"], node, 12)


def tip(node):
    hdr = query("block-by-height", node=node)["block"]["header"]
    if not hdr.get("block_hash"):
        raise RuntimeError("没有读到区块哈希")
    return int(hdr.get("block_height", 0)), hdr["block_hash"]


def converge(min_h=0):
    def read_all():
        rows = [tip(i) for i in range(1, 5)]
        return rows if len(set(rows)) == 1 and rows[0][0] >= min_h else None
    rows = wait_for(read_all)
    for i, (height, block_hash) in enumerate(rows, 1):
        print(f"node{i} rpc=127.0.0.1:{12300+i} height={height} hash={block_hash}")
    return rows[0][0]


def node_process(i):
    # lsof查到的PID必须来自本轮release目录。
    p = subprocess.run(["lsof", "-nP", "-t", f"-iTCP:{12300+i}", "-sTCP:LISTEN"],
                       text=True, stdout=subprocess.PIPE)
    ids = set(p.stdout.split())
    if len(ids) != 1:
        raise RuntimeError(f"节点{i}监听PID数={len(ids)}")
    pid = int(ids.pop())
    exe = Path(f"/proc/{pid}/exe").resolve()
    if exe.name != "chainmaker" or REL.resolve() not in exe.parents:
        raise RuntimeError(f"端口不属于本轮实验：pid={pid} exe={exe}")
    return pid, exe.parent


def configure(engine, ctype, dest):
    paths = sorted((BUILD / "config").glob("node*/chainmaker.yml"))
    if len(paths) != 4:
        raise RuntimeError(f"期望四份节点配置，实际{len(paths)}份")
    for i, path in enumerate(paths, 1):
        conf = yaml.safe_load(path.read_text())
        store = conf["storage"]
        store["disable_block_file_db"] = False  # A和C均为BFDB
        for name in DBS:
            cfg = store[name]
            directory = cfg.get("leveldb_config", {}).get("store_path")
            if not directory:
                raise RuntimeError(f"{path}中{name}没有原始store_path")
            for key in ("leveldb_config", "badgerdb_config", "sqldb_config", "tikvdb_config"):
                cfg.pop(key, None)
            cfg["provider"] = engine
            if engine == "leveldb":
                cfg["leveldb_config"] = dict(store_path=directory,
                    write_buffer_size=64, bloom_filter_bits=10)
            else:
                cfg["badgerdb_config"] = dict(store_path=directory,
                    compression=0, value_threshold=10240, write_batch_size=128)
        path.write_text(yaml.safe_dump(conf, sort_keys=False))
        bc = yaml.safe_load((path.parent / "chainconfig/bc1.yml").read_text())
        if int(bc["consensus"]["type"]) != ctype or bc["chain_id"] != "chain1":
            raise RuntimeError("创世共识或chain_id与本轮不符")
        print(f"node{i} consensus={ctype} BFDB=True",
              " ".join(f"{n}={store[n]['provider']}" for n in DBS))
    save(dest / "storage-config.json", {"consensus": ctype, "storage": store})


def make_sdk_files(dest):
    template = OLD / "chainmaker-go/tools/cmc/testdata/sdk_config.yml"
    seed = yaml.safe_load(template.read_text())
    crypto = BUILD / "crypto-config"
    user = crypto / "wx-org1.chainmaker.org/user/client1/client1"
    for i in range(1, 5):
        doc = copy.deepcopy(seed)
        c = doc["chain_client"]
        c.update(chain_id="chain1", org_id="wx-org1.chainmaker.org")
        for key, ext in (("user_key_file_path", ".tls.key"),
                         ("user_crt_file_path", ".tls.crt"),
                         ("user_sign_key_file_path", ".sign.key"),
                         ("user_sign_crt_file_path", ".sign.crt")):
            p = Path(str(user) + ext)
            if not p.is_file():
                raise RuntimeError(f"本轮缺证书或密钥：{p}")
            c[key] = str(p)
        ca = crypto / f"wx-org{i}.chainmaker.org/ca"
        c["nodes"] = [dict(node_addr=f"127.0.0.1:{12300+i}", conn_cnt=1,
                           enable_tls=True, tls_host_name="chainmaker.org",
                           trust_root_paths=[str(ca)])]
        (dest / f"node{i}.yml").write_text(yaml.safe_dump(doc, sort_keys=False))


def deploy():
    admins = [BUILD / f"crypto-config/wx-org{i}.chainmaker.org/user/admin1/admin1"
              for i in range(1, 5)]
    def paths(ext):
        return ",".join(str(p) + ext for p in admins)
    r = receipt(["client", "contract", "user", "create", "--contract-name=" + FACT,
        "--runtime-type=WASMER", "--version=1.0",
        "--byte-code-path=./testdata/claim-wasm-demo/rust-fact-2.0.0.wasm",
        "--admin-key-file-paths=" + paths(".sign.key"),
        "--admin-crt-file-paths=" + paths(".sign.crt"),
        "--sync-result=true", "--timeout=60", "--params={}"])
    save(output_dir() / "deploy.json", r)
    print(f"部署成功 contract={FACT} tx={r['tx_id']} height={r['tx_block_height']}")


def up(case):
    if case not in CASES:
        raise RuntimeError("轮次必须为tbft-level、raft-level或tbft-badger")
    if ACTIVE.exists() or BUILD.exists():
        raise RuntimeError("1022目录已有活动轮次或build；先检查当前轮次，不要覆盖账本")
    ports = cmd(["ss", "-H", "-lnt"])
    occupied = {int(line.split()[3].rsplit(":", 1)[-1]) for line in ports.splitlines()}
    required = set(range(11301, 11305)) | set(range(12301, 12305))
    if occupied & required:
        raise RuntimeError(f"实验端口仍被占用：{sorted(occupied & required)}")

    rid = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + case
    dest = W / "results" / rid
    dest.mkdir()
    save(ACTIVE, dict(case=case, result=str(dest), run_id=rid))
    ctype, engine = CASES[case]
    print(f"team=zuodequandui RUN_ID={rid} chain=chain1", flush=True)
    run_script("prepare.sh", 4, 1, 11301, 12301, 32351, 22351,
               "-c", ctype, "-l", "INFO", "-v", "false")
    configure(engine, ctype, dest)
    run_script("build_release.sh")
    make_sdk_files(dest)
    run_script("cluster_quick_start.sh", "normal")
    for i in range(1, 5):
        wait_for(lambda i=i: node_process(i))
    converge()
    deploy()
    print("result_dir =", dest)


def write(label, limit=60):
    params = dict(file_name=label, file_hash="hash-" + label, time="1700000000")
    return receipt(["client", "contract", "user", "invoke",
        "--contract-name=" + FACT, "--method=save",
        "--params=" + json.dumps(params, separators=(",", ":")),
        "--sync-result=true", f"--timeout={limit}"], timeout=limit+5)


def verify_tx(txid):
    tx = query("tx", txid)
    b = query("block-by-txid", txid)["block"]
    h = int(b["header"]["block_height"])
    if (tx["transaction"]["payload"]["tx_id"] != txid
            or int(tx["block_height"]) != h
            or not any(t["payload"]["tx_id"] == txid for t in b["txs"])):
        raise RuntimeError("交易ID或区块高度不一致")
    print(f"回查成功 tx_id={txid}\nheight={h} block_hash={b['header']['block_hash']}")
    return h


def baseline():
    rows = []
    for i in range(1, 21):
        r = write(f"baseline-{i:02d}")
        rows.append(r["tx_id"])
        print(f"[{i:02d}/20] height={r['tx_block_height']} tx={r['tx_id']}", flush=True)
    if len(set(rows)) != 20:
        raise RuntimeError("交易ID有重复")
    (output_dir() / "baseline-txids.txt").write_text("\n".join(rows) + "\n")
    h = verify_tx(random.choice(rows))
    converge(h)
    print("success=20/20")


def disk():
    dirs = sorted(REL.glob("*/data"))
    if len(dirs) != 4:
        raise RuntimeError(f"预期四个release/*/data目录，实际找到{len(dirs)}个")
    # 同时保留实际分配字节和指导书du -sb使用的表观字节。
    def total(flag):
        lines = cmd(["du", flag, *dirs]).splitlines()
        return sum(int(line.split()[0]) for line in lines)
    return {"allocated": total("-sB1"), "apparent": total("-sb")}


def bench():
    dest = output_dir()
    csvpath = dest / "latency.csv"
    if csvpath.exists():
        raise RuntimeError("本轮已有原始测量；保留该轮，正式重测请从新账本开始")
    for i in range(1, 6):
        r = write(f"warmup-{i:02d}")
    converge(int(r["tx_block_height"]))
    before = disk()
    ids = ",".join(str(node_process(i)[0]) for i in range(1, 5))
    samples, rounds, errors = [], [], 0
    last_h = 0
    with csvpath.open("x", newline="") as f, (dest/"resources.txt").open("w") as resources:
        out = csv.writer(f)
        out.writerow(["round", "index", "ok", "ms", "height", "tx_id_or_error"])
        for rnd in range(1, 4):
            start = time.perf_counter()
            ok = 0
            for i in range(1, 21):
                t = time.perf_counter()
                try:
                    r = write(f"bench-{rnd}-{i:02d}")
                except (RuntimeError, subprocess.TimeoutExpired) as e:
                    ms = (time.perf_counter() - t) * 1000
                    errors += 1
                    out.writerow([rnd, i, 0, round(ms, 3), "", str(e)])
                    continue
                ms = (time.perf_counter() - t) * 1000
                ok += 1
                last_h = int(r["tx_block_height"])
                samples.append(ms)
                out.writerow([rnd, i, 1, round(ms, 3), last_h, r["tx_id"]])
            seconds = round(time.perf_counter() - start, 3)
            rounds.append(seconds)
            f.flush()
            resources.write(f"round={rnd}\n" + cmd(["ps", "-p", ids, "-o", "pid,pcpu,rss,comm"]))
            print(f"round={rnd} success={ok}/20 elapsed_s={seconds}", flush=True)
    converge(last_h)
    after = disk()
    samples.sort()
    summary = dict(run_id=state()["run_id"], case=state()["case"], success=len(samples),
        attempts=60, errors=errors, round_s=rounds,
        p50_ms=round(statistics.median(samples), 3) if samples else None,
        p95_ms=round(samples[math.ceil(.95*len(samples))-1], 3) if samples else None,
        before_bytes=before, after_bytes=after,
        delta_bytes={k: after[k]-before[k] for k in before})
    save(dest / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("result_dir =", dest)
    if errors:
        raise RuntimeError("有失败交易，见latency.csv；不要把这一轮标成60/60")


def stop_one(i):
    pid, bindir = node_process(i)
    os.kill(pid, signal.SIGTERM)
    wait_for(lambda: not Path(f"/proc/{pid}").exists(), 45)
    print(f"node{i} 已停 pid={pid}", flush=True)
    return bindir


def fault():
    if state()["case"] != "raft-level":
        raise RuntimeError("fault仅在本次Raft轮次运行")
    r = write("raft-before-stop")
    verify_tx(r["tx_id"])
    converge(int(r["tx_block_height"]))
    stopped = {}
    try:
        for i in (4,):
            stopped[i] = stop_one(i)
        # 留时间给仍在线的节点完成可能的重新选主。
        time.sleep(6)
        one = write("raft-one-down", 40)
        print(f"停1个：提交成功 height={one['tx_block_height']} tx={one['tx_id']}")
        verify_tx(one["tx_id"])

        stopped[3] = stop_one(3)
        before = tip(1)[0]
        start = time.monotonic()
        try:
            unexpected = write("raft-two-down", 15)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print("停2个：本次同步调用未取得提交回执；CMC输出：", str(e)[:1200])
        else:
            raise RuntimeError("停2个仍收到成功提交回执：" + unexpected["tx_id"])
        time.sleep(max(0, 20 - (time.monotonic() - start)))
        after = tip(1)[0]
        print(f"停2个：观察至少20秒，node1高度 {before} -> {after}", flush=True)
        if before != after:
            raise RuntimeError("观察期间高度变化，检查停止的是哪些节点")
    finally:
        for i, bindir in sorted(stopped.items()):
            subprocess.run(["bash", "./start.sh", "alone"], cwd=bindir, check=False)
    for i in range(1, 5):
        wait_for(lambda i=i: node_process(i))
    wait_for(lambda: tip(3) and tip(4))
    time.sleep(5)
    r = write("raft-after-recovery", 60)
    h = verify_tx(r["tx_id"])
    if h <= after:
        raise RuntimeError("恢复后的新交易高度没有增长")
    converge(h)
    print("Raft恢复验证通过")


def down():
    st = state()
    # 只向本轮release下、占用对应RPC端口的进程发送停止信号。
    for i in (4, 3, 2, 1):
        listeners = cmd(["ss", "-H", "-lnt", f"sport = :{12300+i}"]).strip()
        if listeners:
            stop_one(i)
    if BUILD.exists():
        dest = S / ("build_" + st["run_id"])
        if dest.exists():
            raise RuntimeError("目标备份目录已存在")
        BUILD.rename(dest)
        print("本轮构建与账本已保留：", dest)
    ACTIVE.unlink()


if __name__ == "__main__":
    op = sys.argv[1]
    if op == "up":
        up(sys.argv[2])
    else:
        {"base": baseline, "bench": bench, "fault": fault, "down": down}[op]()
