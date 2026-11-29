package main

import (
	"crypto/sha256"
	"encoding/hex"
	"log"
	"strconv"
	"strings"

	"chainmaker.org/chainmaker/contract-sdk-go/v2/pb/protogo"
	"chainmaker.org/chainmaker/contract-sdk-go/v2/sandbox"
	"chainmaker.org/chainmaker/contract-sdk-go/v2/sdk"
)

type AgeContract struct{}

func (c *AgeContract) InitContract() protogo.Response {
	return sdk.Success([]byte("age contract initialized"))
}

func (c *AgeContract) UpgradeContract() protogo.Response {
	return sdk.Success([]byte("age contract upgraded"))
}

// 姓名和学号共同标识一条记录。学号保留字符串形式，保留前导零。
// 转为固定长度的十六进制键，使中文姓名也能用于查询。
func studentKey(name, id string) string {
	sum := sha256.Sum256([]byte(name + "\x00" + id))
	return hex.EncodeToString(sum[:])
}

func (c *AgeContract) InvokeContract(method string) protogo.Response {
	if method != "saveAge" && method != "getAge" {
		return sdk.Error("unknown method: " + method)
	}

	args := sdk.Instance.GetArgs()
	name := strings.TrimSpace(string(args["Studentname"]))
	id := strings.TrimSpace(string(args["StudentID"]))

	if name == "" {
		return sdk.Error("Studentname is required")
	}
	if len(id) == 0 || len(id) > 32 || strings.Trim(id, "0123456789") != "" {
		return sdk.Error("StudentID must contain 1 to 32 digits")
	}

	key := studentKey(name, id)

	switch method {
	case "saveAge":
		age, err := strconv.Atoi(strings.TrimSpace(string(args["Age"])))
		if err != nil || age < 0 || age > 150 {
			return sdk.Error("Age must be an integer from 0 to 150")
		}

		if err := sdk.Instance.PutStateFromKey(key, strconv.Itoa(age)); err != nil {
			return sdk.Error("write age failed: " + err.Error())
		}
		return sdk.Success([]byte("saved"))

	case "getAge":
		age, err := sdk.Instance.GetStateFromKey(key)
		if err != nil {
			return sdk.Error("read age failed: " + err.Error())
		}
		if age == "" {
			return sdk.Error("age not found")
		}
		return sdk.Success([]byte(age))
	}

	return sdk.Error("unknown method")
}

func main() {
	if err := sandbox.Start(new(AgeContract)); err != nil {
		log.Fatal(err)
	}
}
