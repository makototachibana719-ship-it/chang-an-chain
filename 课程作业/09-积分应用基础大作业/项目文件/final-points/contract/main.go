package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"log"
	"strconv"
	"strings"

	"chainmaker.org/chainmaker/contract-sdk-go/v2/pb/protogo"
	"chainmaker.org/chainmaker/contract-sdk-go/v2/sandbox"
	"chainmaker.org/chainmaker/contract-sdk-go/v2/sdk"
)

const Limit uint64 = 1000000000000

type Points struct{}

func fail(err error) protogo.Response {
	return sdk.Error(err.Error())
}

func reply(value interface{}) protogo.Response {
	b, err := json.Marshal(value)
	if err != nil {
		return fail(err)
	}
	return sdk.Success(b)
}

func balanceKey(address string) string {
	sum := sha256.Sum256([]byte(address))
	return hex.EncodeToString(sum[:])
}

func readNumber(key, field string) (uint64, error) {
	value, err := sdk.Instance.GetState(key, field)
	if err != nil {
		return 0, err
	}
	if value == "" {
		return 0, nil
	}
	n, err := strconv.ParseUint(value, 10, 64)
	if err != nil || n > Limit {
		return 0, fmt.Errorf("E_STATE: invalid stored number")
	}
	return n, nil
}

func writeNumber(key, field string, value uint64) error {
	return sdk.Instance.PutState(key, field, strconv.FormatUint(value, 10))
}

func validAddress(s string) bool {
	if len(s) == 0 || len(s) > 128 {
		return false
	}
	for _, c := range s {
		if !((c >= '0' && c <= '9') ||
			(c >= 'a' && c <= 'z') ||
			(c >= 'A' && c <= 'Z') ||
			c == '_' || c == '-' || c == '.') {
			return false
		}
	}
	return true
}

func amountValue(s string) (uint64, error) {
	if s == "" {
		return 0, fmt.Errorf("E_AMOUNT: amount is required")
	}
	for _, c := range s {
		if c < '0' || c > '9' {
			return 0, fmt.Errorf("E_AMOUNT: amount must be a positive integer")
		}
	}
	n, err := strconv.ParseUint(s, 10, 64)
	if err != nil || n == 0 || n > Limit {
		return 0, fmt.Errorf("E_AMOUNT: amount must be in 1..1000000000000")
	}
	return n, nil
}

func (c *Points) InitContract() protogo.Response {
	existing, err := sdk.Instance.GetState("meta", "admin")
	if err != nil {
		return fail(err)
	}
	if existing != "" {
		return sdk.Error("E_INIT: already initialized")
	}
	admin, err := sdk.Instance.Origin()
	if err != nil {
		return fail(err)
	}
	if !validAddress(admin) {
		return sdk.Error("E_INIT: invalid origin address")
	}
	if err = sdk.Instance.PutState("meta", "admin", admin); err != nil {
		return fail(err)
	}
	if err = writeNumber("meta", "supply", 0); err != nil {
		return fail(err)
	}
	return reply("initialized")
}

func (c *Points) UpgradeContract() protogo.Response {
	// 升级时保留管理员、已有余额和发行量。
	return reply("upgraded without resetting balances")
}

func (c *Points) InvokeContract(method string) protogo.Response {
	switch method {
	case "WhoAmI":
		address, err := sdk.Instance.Sender()
		if err != nil {
			return fail(err)
		}
		return reply(address)
	case "Name":
		return reply("做的全队校园积分")
	case "Symbol":
		return reply("POINT")
	case "Decimals":
		return reply(0)
	case "TotalSupply":
		n, err := readNumber("meta", "supply")
		if err != nil {
			return fail(err)
		}
		return reply(n)
	case "Info":
		admin, err := sdk.Instance.GetState("meta", "admin")
		if err != nil {
			return fail(err)
		}
		n, err := readNumber("meta", "supply")
		if err != nil {
			return fail(err)
		}
		return reply(map[string]interface{}{
			"name": "做的全队校园积分", "symbol": "POINT",
			"decimals": 0, "total_supply": n, "admin": admin,
		})
	case "BalanceOf":
		account := strings.TrimSpace(string(sdk.Instance.GetArgs()["account"]))
		if !validAddress(account) {
			return sdk.Error("E_ACCOUNT: invalid account")
		}
		n, err := readNumber("balance", balanceKey(account))
		if err != nil {
			return fail(err)
		}
		return reply(n)
	case "Mint", "Transfer":
		return c.change(method)
	default:
		return sdk.Error("E_METHOD: unknown method")
	}
}

func (c *Points) change(method string) protogo.Response {
	args := sdk.Instance.GetArgs()
	amount, err := amountValue(strings.TrimSpace(string(args["amount"])))
	if err != nil {
		return fail(err)
	}

	sender, err := sdk.Instance.Sender()
	if err != nil {
		return fail(err)
	}
	origin, err := sdk.Instance.Origin()
	if err != nil {
		return fail(err)
	}
	if sender != origin {
		return sdk.Error("E_CALLER: direct user call required")
	}

	target := strings.TrimSpace(string(args["to"]))
	if method == "Mint" {
		target = strings.TrimSpace(string(args["account"]))
	}
	if !validAddress(target) {
		return sdk.Error("E_ACCOUNT: invalid target")
	}

	if method == "Mint" {
		admin, err := sdk.Instance.GetState("meta", "admin")
		if err != nil {
			return fail(err)
		}
		if sender != admin {
			return sdk.Error("E_ROLE: only admin can mint")
		}

		balance, err := readNumber("balance", balanceKey(target))
		if err != nil {
			return fail(err)
		}
		supply, err := readNumber("meta", "supply")
		if err != nil {
			return fail(err)
		}
		if balance > Limit-amount || supply > Limit-amount {
			return sdk.Error("E_OVERFLOW: amount exceeds limit")
		}
		if err = writeNumber("balance", balanceKey(target), balance+amount); err != nil {
			return fail(err)
		}
		if err = writeNumber("meta", "supply", supply+amount); err != nil {
			return fail(err)
		}
		sdk.Instance.EmitEvent("Mint", []string{
			sender, target, strconv.FormatUint(amount, 10),
		})
		return reply(map[string]interface{}{
			"action": "Mint", "account": target, "amount": amount,
			"balance": balance + amount, "total_supply": supply + amount,
		})
	}

	from := strings.TrimSpace(string(args["from"]))
	if from != sender {
		return sdk.Error("E_FROM: sender does not own from account")
	}
	if target == sender {
		return sdk.Error("E_SELF: self transfer is not allowed")
	}

	fromBalance, err := readNumber("balance", balanceKey(sender))
	if err != nil {
		return fail(err)
	}
	if fromBalance < amount {
		return sdk.Error("E_BALANCE: insufficient balance")
	}
	toBalance, err := readNumber("balance", balanceKey(target))
	if err != nil {
		return fail(err)
	}
	if toBalance > Limit-amount {
		return sdk.Error("E_OVERFLOW: receiver balance exceeds limit")
	}

	if err = writeNumber("balance", balanceKey(sender), fromBalance-amount); err != nil {
		return fail(err)
	}
	if err = writeNumber("balance", balanceKey(target), toBalance+amount); err != nil {
		return fail(err)
	}
	sdk.Instance.EmitEvent("Transfer", []string{
		sender, target, strconv.FormatUint(amount, 10),
	})
	return reply(map[string]interface{}{
		"action": "Transfer", "from": sender, "to": target, "amount": amount,
		"from_balance": fromBalance - amount, "to_balance": toBalance + amount,
	})
}

func main() {
	if err := sandbox.Start(new(Points)); err != nil {
		log.Fatal(err)
	}
}
