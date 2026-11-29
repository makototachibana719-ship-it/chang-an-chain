package main

import (
	"bytes"
	"context"
	"fmt"
	"log"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"chainmaker.org/chainmaker/pb-go/v2/common"
	sdk "chainmaker.org/chainmaker/sdk-go/v2"
	sdkutils "chainmaker.org/chainmaker/sdk-go/v2/utils"
)

const (
	chainID  = "chain1"
	contract = "age_zuodequandui_1015"
	team     = "做的全队（zuodequandui）"
)

func must[T any](value T, err error) T {
	if err != nil {
		log.Fatal(err)
	}
	return value
}

func env(key string) string {
	value := os.Getenv(key)
	if value == "" {
		log.Fatalf("缺少环境变量 %s，请先执行实验第一、二、三节的export命令", key)
	}
	return value
}

func org(i int) string {
	return fmt.Sprintf("wx-org%d.chainmaker.org", i)
}

func addr(i int) string {
	return fmt.Sprintf("%s:%d", env("CM_RPC_HOST"), 12300+i)
}

func tlsName(i int) string {
	return strings.ReplaceAll(env("CM_TLS_NAME"), "{n}", strconv.Itoa(i))
}

// nodes可以是单个节点，也可以同时包含四个节点。
func newClient(nodes ...int) *sdk.ChainClient {
	root := env("CRYPTO_DIR")
	user := filepath.Join(root, org(1), "user", "client1", "client1")
	opts := []sdk.ChainClientOption{
		sdk.WithAuthType("permissionedwithcert"),
		sdk.WithChainClientChainId(chainID),
		sdk.WithChainClientOrgId(org(1)),
		sdk.WithUserKeyFilePath(user + ".tls.key"),
		sdk.WithUserCrtFilePath(user + ".tls.crt"),
		sdk.WithUserSignKeyFilePath(user + ".sign.key"),
		sdk.WithUserSignCrtFilePath(user + ".sign.crt"),
		sdk.WithRetryLimit(120),
		sdk.WithRetryInterval(500),
	}
	for _, i := range nodes {
		node := sdk.NewNodeConfig(
			sdk.WithNodeAddr(addr(i)),
			sdk.WithNodeConnCnt(1),
			sdk.WithNodeUseTLS(true),
			sdk.WithNodeTLSHostName(tlsName(i)),
			sdk.WithNodeCAPaths([]string{filepath.Join(root, org(i), "ca")}),
		)
		opts = append(opts, sdk.AddChainClientNodeConfig(node))
	}
	return must(sdk.NewChainClient(opts...))
}

func checked(r *common.TxResponse, err error) *common.TxResponse {
	if err != nil {
		log.Fatal(err)
	}
	if r == nil {
		log.Fatal("节点返回空回执")
	}
	if r.Code != common.TxStatusCode_SUCCESS || r.ContractResult == nil {
		log.Fatalf("交易失败：tx=%s code=%v message=%s result=%v",
			r.TxId, r.Code, r.Message, r.ContractResult)
	}
	if r.ContractResult.Code != 0 {
		log.Fatalf("合约执行失败：tx=%s code=%d message=%s",
			r.TxId, r.ContractResult.Code, r.ContractResult.Message)
	}
	return r
}

func checkNodes() {
	// 从CMC目录运行，原YAML里的./testdata相对路径可继续使用。
	y := must(sdk.NewChainClient(sdk.WithConfPath("./testdata/sdk_config.yml")))
	fmt.Printf("原YAML验证通过 chain=%s height=%d\n",
		chainID, must(y.GetCurrentBlockHeight()))
	y.Stop()

	for i := 1; i <= 4; i++ {
		c := newClient(i)
		h := must(c.GetCurrentBlockHeight())
		fmt.Printf("节点%d org=%s rpc=%s tls=%s height=%d\n",
			i, org(i), addr(i), tlsName(i), h)
		c.Stop()
	}

	c := newClient(1, 2, 3, 4)
	defer c.Stop()
	fmt.Printf("四节点客户端验证通过 team=%s chain=%s height=%d\n",
		team, chainID, must(c.GetCurrentBlockHeight()))
}

func deploy(c *sdk.ChainClient) {
	payload := must(c.CreateContractCreatePayload(
		contract, "1.0", env("PACKAGE_PATH"), common.RuntimeType_DOCKER_GO, nil,
	))

	var endorsers []*common.EndorsementEntry
	for i := 1; i <= 4; i++ {
		admin := filepath.Join(env("CRYPTO_DIR"), org(i), "user", "admin1", "admin1")
		e := must(sdkutils.MakeEndorserWithPath(admin+".sign.key", admin+".sign.crt", payload))
		endorsers = append(endorsers, e)
	}
	r := checked(c.SendContractManageRequest(payload, endorsers, 60, true))
	fmt.Printf("SDK部署成功 name=%s version=1.0 endorsers=%d height=%d tx=%s\n",
		contract, len(endorsers), r.TxBlockHeight, r.TxId)
}

func kv(key, value string) *common.KeyValuePair {
	return &common.KeyValuePair{Key: key, Value: []byte(value)}
}

func student(id string) []*common.KeyValuePair {
	return []*common.KeyValuePair{kv("Studentname", "张三"), kv("StudentID", id)}
}

func write(c *sdk.ChainClient) {
	var previous uint64
	var records []string
	for i := 1; i <= 6; i++ {
		id := fmt.Sprintf("20261015%02d", i)
		age := strconv.Itoa(17 + i)
		args := append(student(id), kv("Age", age))
		r := checked(c.InvokeContract(contract, "saveAge", "", args, 60, true))
		if string(r.ContractResult.Result) != "saved" {
			log.Fatalf("saveAge返回值异常：%q", r.ContractResult.Result)
		}

		// 用交易ID再查一次上链高度，供后续订阅核对。
		tx := must(c.GetTxByTxId(r.TxId))
		h := tx.BlockHeight
		if h <= previous {
			log.Fatalf("第%d笔交易的高度未递增：previous=%d current=%d tx=%s",
				i, previous, h, r.TxId)
		}
		previous = h
		fmt.Printf("写入%d 学号=%s 年龄=%s height=%d tx=%s\n", i, id, age, h, r.TxId)
		records = append(records, fmt.Sprintf("%d:%s", h, r.TxId))
	}

	// 先打印订阅命令。即使后面的只读查询需要排查，也能使用已有的6笔交易。
	fmt.Printf("\n复制下面整行订阅本轮区块：\n\"$APP\" sub %s\n\n",
		strings.Join(records, " "))

	q := checked(c.QueryContract(contract, "getAge", student("2026101506"), 60))
	age := string(q.ContractResult.Result)
	fmt.Printf("SDK查询 getAge 学号=2026101506 年龄=%s\n", age)
	if age != "23" {
		log.Fatalf("期望年龄23，实际为%q", age)
	}
}

func subscribe(c *sdk.ChainClient, records []string) {
	if len(records) != 6 {
		log.Fatal("请复制write输出的整条sub命令，需包含6组 高度:交易ID")
	}
	expected := make(map[uint64]string)
	var first, last uint64
	for i, record := range records {
		p := strings.SplitN(record, ":", 2)
		if len(p) != 2 || p[1] == "" {
			log.Fatalf("参数格式错误：%s", record)
		}
		h := must(strconv.ParseUint(p[0], 10, 63))
		if h <= last {
			log.Fatal("请按write输出顺序传入6个递增的高度")
		}
		if i == 0 {
			first = h
		}
		last = h
		expected[h] = p[1]
	}

	ctx, cancel := context.WithTimeout(context.Background(), 90*time.Second)
	defer cancel()

	// 订阅固定在节点1，先等它同步到最后一笔交易的高度。
	for must(c.GetCurrentBlockHeight()) < last {
		select {
		case <-ctx.Done():
			log.Fatal("节点1尚未同步到目标高度")
		case <-time.After(time.Second):
		}
	}

	// onlyHeader=false，收到完整BlockInfo，既能打印哈希，也能比对交易ID。
	ch := must(c.SubscribeBlock(ctx, int64(first), int64(last), false, false))
	fmt.Printf("开始SDK区块订阅 chain=%s start=%d end=%d\n", chainID, first, last)
	for len(expected) > 0 {
		select {
		case <-ctx.Done():
			log.Fatalf("订阅超时，尚有%d个目标区块未核对", len(expected))
		case msg, ok := <-ch:
			if !ok {
				log.Fatalf("订阅流已关闭，尚有%d个目标区块未核对", len(expected))
			}
			info, ok := msg.(*common.BlockInfo)
			if !ok || info == nil || info.Block == nil || info.Block.Header == nil {
				log.Fatalf("区块订阅返回异常：%T", msg)
			}
			b := info.Block
			h := b.Header.BlockHeight
			want, needed := expected[h]
			if !needed {
				continue // 实验期间可能还有其他交易出块。
			}
			found := false
			for _, tx := range b.Txs {
				p := tx.GetPayload()
				if p != nil && p.TxId == want && p.ContractName == contract && p.Method == "saveAge" {
					found = true
					break
				}
			}
			if !found || b.Header.ChainId != chainID || len(b.Header.BlockHash) == 0 {
				log.Fatalf("区块与本次写入不匹配：height=%d tx=%s", h, want)
			}
			fmt.Printf("订阅命中 height=%d hash=%x\n", h, b.Header.BlockHash)
			fmt.Printf("         tx=%s\n", want)

			if h == first {
				again := must(c.GetBlockByHeight(h, false))
				if again.GetBlock().GetHeader() == nil ||
					!bytes.Equal(again.Block.Header.BlockHash, b.Header.BlockHash) {
					log.Fatal("同高度区块的查询哈希与订阅哈希不一致")
				}
				fmt.Printf("按高度复查通过 height=%d，查询与订阅哈希一致\n", h)
			}
			delete(expected, h)
		}
	}
	fmt.Println("验收通过：6笔saveAge交易，对应6个不同区块，订阅高度、哈希和交易ID均已核对。")
}

func main() {
	log.SetFlags(0)
	if len(os.Args) < 2 {
		log.Fatal("用法：sdk1015 check | deploy | write | sub 高度:交易ID ...")
	}
	fmt.Printf("队伍=%s chain=%s contract=%s\n", team, chainID, contract)
	switch os.Args[1] {
	case "check":
		checkNodes()
	case "deploy", "write":
		c := newClient(1, 2, 3, 4)
		defer c.Stop()
		if os.Args[1] == "deploy" {
			deploy(c)
		} else {
			write(c)
		}
	case "sub":
		c := newClient(1)
		defer c.Stop()
		subscribe(c, os.Args[2:])
	default:
		log.Fatalf("未知命令：%s", os.Args[1])
	}
}
