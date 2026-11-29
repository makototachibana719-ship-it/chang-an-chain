package main

import (
	"encoding/json"
	"log"
	"strconv"
	"strings"

	"chainmaker.org/chainmaker/contract-sdk-go/v2/pb/protogo"
	"chainmaker.org/chainmaker/contract-sdk-go/v2/sandbox"
	"chainmaker.org/chainmaker/contract-sdk-go/v2/sdk"
)

const studentKey = "student"

type Student struct {
	ID    string `json:"stu_id"`
	Name  string `json:"name"`
	Age   int    `json:"age"`
	Class string `json:"class"`
}

type StudentContract struct{}

func (s *StudentContract) InitContract() protogo.Response {
	return sdk.Success([]byte("student initialized"))
}

func (s *StudentContract) UpgradeContract() protogo.Response {
	return sdk.Success([]byte("student upgraded"))
}

func (s *StudentContract) InvokeContract(method string) protogo.Response {
	args := sdk.Instance.GetArgs()
	id := strings.TrimSpace(string(args["stu_id"]))
	if len(id) == 0 || len(id) > 32 || strings.Trim(id, "0123456789") != "" {
		return sdk.Error("stu_id must contain 1 to 32 digits")
	}

	switch method {
	case "save":
		name := strings.TrimSpace(string(args["name"]))
		class := strings.TrimSpace(string(args["class"]))
		age, err := strconv.Atoi(string(args["age"]))
		if name == "" || class == "" || len(name) > 150 || len(class) > 300 {
			return sdk.Error("name or class is empty or too long")
		}
		if err != nil || age < 1 || age > 150 {
			return sdk.Error("age must be an integer from 1 to 150")
		}
		data, err := json.Marshal(Student{ID: id, Name: name, Age: age, Class: class})
		if err != nil {
			return sdk.Error(err.Error())
		}
		if err := sdk.Instance.PutState(studentKey, id, string(data)); err != nil {
			return sdk.Error(err.Error())
		}
		return sdk.Success(data)

	case "query", "delStu":
		data, err := sdk.Instance.GetState(studentKey, id)
		if err != nil {
			return sdk.Error(err.Error())
		}
		if data == "" {
			return sdk.Error("student not found: " + id)
		}
		if method == "query" {
			return sdk.Success([]byte(data))
		}
		if err := sdk.Instance.DelState(studentKey, id); err != nil {
			return sdk.Error(err.Error())
		}
		return sdk.Success([]byte("deleted: " + id))

	default:
		return sdk.Error("unknown method: " + method)
	}
}

func main() {
	if err := sandbox.Start(new(StudentContract)); err != nil {
		log.Fatal(err)
	}
}
