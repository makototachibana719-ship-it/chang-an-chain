#!/bin/bash
# runType 定时时间 0：实时，1：每小时，2：每6小时，3：每12小时，4：每24小时"`

declare -a GLOBAL_TASKS=()    # 格式: "type_tag==value"
declare -a BUSINESS_TYPES=()  # 格式: "tag=business_type"

#需要修改的配置
ChainID="zuodequandui-chain1"
TablePrefix=""

ADMIN_PASSWORD="${ADMIN_PASSWORD:?Set ADMIN_PASSWORD before running}"
EXPLORER_HOST='http://127.0.0.1:9996' # 本地测试环境
INIT_SLEEP_TIME=300  # 等待初始数据清洗完成的时间（秒）


# 默认数据库类型
DB_TYPE="${1:-mysql}"  # 支持 mysql/pgsql

# 设置接口URL
LOGIN_URL="$EXPLORER_HOST/chainmaker/?cmb=AccountLogin"
CREATE_QUERY_URL="$EXPLORER_HOST/dquery/sqlQuery?cmb=SaveQuerySql"
CREATE_TASK_URL="$EXPLORER_HOST/dquery/sqlQuery?cmb=SaveRegularQueryTask"
SAVE_QUERY_TASK_URL="$EXPLORER_HOST/dquery/sqlQuery?chainId=${ChainID}&cmb=SaveChartDqueryTask"

# 参数校验
if [[ ! "$DB_TYPE" =~ ^(mysql|pgsql)$ ]]; then
    echo "错误：数据库类型必须是 mysql 或 pgsql"
    exit 1
fi

# 密码加密函数（模拟 Go 的 MD5 加密）
md5_hash() {
    local input="$1"
    
    if [[ "$(uname)" == "Darwin" ]]; then
        echo -n "$input" | md5
    else
        echo -n "$input" | openssl dgst -md5 | sed 's/^.* //'
    fi
}

# 登录并获取 token
login() {
    local password="$ADMIN_PASSWORD"
    # 获取当前时间戳作为 randomNum
    randomNum=$(date +%s)  # 获取当前时间戳（秒）
    local encryptedPassword=$(md5_hash "${password}_${randomNum}")

    echo "正在登录并获取token..."
    local login_response=$(curl --silent --request POST \
        --url "$LOGIN_URL" \
        --header "Content-Type: application/json" \
        --data "{
            \"RandomNum\": $randomNum,
            \"Password\": \"$encryptedPassword\"
        }")

    echo url: $LOGIN_URL
    echo "登录请求数据: {\"RandomNum\": $randomNum, \"Password\": \"$encryptedPassword\"}"
    echo "登录响应数据: $login_response"

    # 解析返回的JSON，提取token
    auth_token=$(echo "$login_response" | jq -r '.Response.Data.Token')

    if [ -z "$auth_token" ]; then
        echo "获取token失败！请检查登录信息或接口设置。"
        exit 1
    fi

    echo "获取到的token: $auth_token"
}

# Base64 编码并 URL 编码函数
encode_and_escape_query_sql() {
    local query_sql="$1"
    
    # 清理 SQL 查询中的换行符和多余空格
    query_sql=$(echo "$query_sql" | tr -d '\n' | sed 's/[[:space:]]*$//')

    # URL 编码
    #local encoded_query=$(echo "$query_sql" | jq -sRr @uri)

    # Base64 编码
    encoded_query=$(echo -n "$query_sql" | base64)

    echo "$encoded_query"
}

# 创建 SQL 查询
create_query() {
    local sql_query="$1"
    local query_params="$2"
    
    # 加密 SQL 查询
    local encoded_sql=$(encode_and_escape_query_sql "$sql_query")

    # 构建JSON请求数据
    local query_json_data=$(cat <<EOF
{
    "queryId": 0,
    "queryParams": $query_params,
    "querySql": "$encoded_sql"
}
EOF
)
    # 调用API接口并获取返回值
    local query_response=$(curl --silent --request POST \
        --url "$CREATE_QUERY_URL" \
        --header "Authorization: Bearer $auth_token" \
        --header "Content-Type: application/json" \
        --data "$query_json_data")

    #echo "构建的查询请求数据: $query_json_data"
    # 解析返回的JSON，提取queryId
    echo "$query_response" | jq -r '.data.queryId'
}

# 创建任务
create_task() {
    local query_id="$1"
    local title="$2"
    local runType="$3"
    local isUseTempTable="$4"
    local initDataSql="$5"
    local primaryKeys="$6"
    local tag="$7"
    local params="$8"


    # 加密 SQL 查询
    local encoded_init_sql=""
    if [[ -n "$initDataSql" && "$initDataSql" != "null" ]]; then
        encoded_init_sql=$(encode_and_escape_query_sql "$initDataSql")
    fi

    # 构建任务请求数据
    local task_json_data=$(cat <<EOF
{
    "queryId": $query_id,
    "chainId": "$ChainID",
    "title": "$title",
    "runType": $runType,
    "isUseTempTable": $isUseTempTable,
    "initDataSql": "$encoded_init_sql",
    "primaryKeys": $primaryKeys,
    "params": $params,
    "isPublic": true
}
EOF
)

    # 调用创建任务的API接口并获取返回值
    local task_response=$(curl --silent --request POST \
        --url "$CREATE_TASK_URL" \
        --header "Authorization: Bearer $auth_token" \
        --header "Content-Type: application/json" \
        --data "$task_json_data")

    # 输出构建的任务请求数据
    echo "构建的任务请求数据: $task_json_data"
    echo "构建的任务response: $task_response"
   
    # 从响应中提取 taskId
    local task_id
    task_id=$(echo "$task_response" | jq -r '.data.taskId')
    local task_table
    task_table=$(echo "$task_response" | jq -r '.data.tempTableName')

    # 检查 taskId 是否获取成功
    if [[ -n "$task_id" && "$task_id" != "null" ]]; then
        # 分别存储 taskID 和 tableName
        set_task_value "taskID" "$tag" "$task_id"
        set_task_value "tableName" "$tag" "$task_table"
        echo "任务创建成功，taskId: $task_id 已存储，标题: $title, 表名称：$task_table"
    else
        echo "任务创建失败，响应: $task_response"
    fi
}

# 自动注册图表类型
explorer_save_query_task() {
    local chart_type="$1"
    local task_id="$2"
    local business_type="$3"
    
    url="$SAVE_QUERY_TASK_URL&taskId=$task_id&chartType=$chart_type&businessType=$business_type"
    # 调用 API 接口并获取返回值
    local response=$(curl --silent --request GET \
        --url "$url")

    # 输出构建的任务请求数据
    echo "构建的任务response: $response"
}

process_yaml_file() {
    local yaml_file="$1"
    local business_type="$2"

    # 读取 YAML 文件内容
    local queries=$(yq eval -o=json '.queries' "$yaml_file")

    # 确保 queries 不为空
    if [[ -z "$queries" ]]; then
        echo "错误：没有查询数据。"
        return
    fi

    # 循环处理每个查询
    local query_count=$(echo "$queries" | jq '. | length')
    for ((i=0; i<query_count; i++)); do
        local query=$(echo "$queries" | jq -c ".[$i]")
        
        local title=$(echo "$query" | jq -r '.title')
        local tag=$(echo "$query" | jq -r '.tag')
        local dependsOnTag=$(echo "$query" | jq -r '.dependsOnTag')
        local isUseTempTable=$(echo "$query" | jq -r '.isUseTempTable')
        local runType=$(echo "$query" | jq -r '.runType')
        local queryParams=$(echo "$query" | jq -c '.queryParams // []')

        # 提取 primaryKeys 数组
        local primaryKeys=$(echo "$query" | jq -r '.primaryKeys')

        local sql=$(echo "$query" | jq -r '.sql')
        local initDataSql=$(echo "$query" | jq -r '.initDataSql')
         # 替换 {chainId} 占位符
        sql=$(echo "$sql" | sed "s/{chainId}/$ChainID$TablePrefix/g")
        initDataSql=$(echo "$initDataSql" |  sed "s/{chainId}/$ChainID$TablePrefix/g")

        # 使用 dependsOnTag 获取表名
        local table_name=$(get_task_value "tableName" "$dependsOnTag")
        echo "依赖标签: $dependsOnTag, 表名: $table_name"  # 调试输出

        if [[ -n "$table_name" && "$table_name" != "null" ]]; then 
            sql=$(replace_table_name "$sql" "$table_name")
        fi

        echo "正在处理 SQL 查询: $title"
        echo "$sql"

        local query_id=$(create_query "$sql" "$queryParams")
        # 检查 query_id 是否有效
        if [[ "$query_id" != "0" ]]; then
            create_task "$query_id" "$title" "$runType" "$isUseTempTable" "$initDataSql" "$primaryKeys" "$tag" "$queryParams"
        else
            echo "创建 SQL 查询失败，queryId 为 0！"
        fi

        # 动态遍历所有使用过的 tag，并保存业务类型
        if [[ "$business_type" != "" ]]; then
            set_business_type "$tag" "$business_type"  # 使用新函数
        fi
    done
}

replace_table_name() {
    local sql="$1"
    local table="$2"
    
    # 使用变量替换 {{table_name}}
    echo "${sql//\{\{table_name\}\}/$table}"
}

set_task_value() {
    local type="$1"  # 类型: taskID/tableName
    local tag="$2"
    local value="$3"
    local key="${type}_${tag}"  # 复合键名
    
    # 删除旧条目（避免重复）
    GLOBAL_TASKS=(${GLOBAL_TASKS[@]//${key}=*/})
    
    # 添加新条目
    GLOBAL_TASKS+=("${key}=${value}")
    #echo "DEBUG: 存储键值 ${key}=${value}"
}

get_task_value() {
    local type="$1"  # 类型: taskID/tableName
    local tag="$2"
    local key="${type}_${tag}"
    
    # 遍历数组匹配键
    for entry in "${GLOBAL_TASKS[@]}"; do
        if [[ "$entry" == "${key}="* ]]; then
            echo "${entry#*=}"  # 提取值
            return
        fi
    done
    echo ""
}

set_business_type() {
    local tag="$1"
    local business_type="$2"
    
    # 删除旧条目（避免重复）
    BUSINESS_TYPES=("${BUSINESS_TYPES[@]/${tag}=*/}")
    # 添加新条目
    BUSINESS_TYPES+=("${tag}=${business_type}")
    #echo "DEBUG: 存储业务类型 ${tag}=${business_type}"
}

# 主处理函数
process_queries_pgsql() {
    if [ "$DB_TYPE" != "pgsql" ]; then
        echo "不是使用 PostgreSQL 数据库"
        return
    fi

    # 处理初始化数据
    process_yaml_file "pgsql_chart_init_chain.yaml"
    process_yaml_file "pgsql_chart_init_chain_v238.yaml"

    # 等待初始数据清洗完成
    sleep "$INIT_SLEEP_TIME"
     
    # 创建第二阶段任务，依据初始数据，二次统计数据  
    process_yaml_file "pgsql_chart_second_chain.yaml" "chain"
    process_yaml_file "pgsql_chart_second_cross_chain.yaml" "crossChain"
    process_yaml_file "pgsql_chart_second_risk_guardian.yaml" "riskGuardian"
    process_yaml_file "pgsql_chart_second_chain_v238.yaml" "chain"
}

process_queries_mysql() {
    if [ "$DB_TYPE" != "mysql" ]; then
        echo "不是使用 MySQL 数据库"
        return
    fi

    # 处理初始化数据
    process_yaml_file "mysql_chart_init_chain.yaml"
    process_yaml_file "mysql_chart_init_chain_v238.yaml"

    # 等待初始数据清洗完成
    sleep "$INIT_SLEEP_TIME" 
        
    # 创建第二阶段任务，依据初始数据，二次统计数据
    process_yaml_file "mysql_chart_second_chain.yaml" "chain"
    process_yaml_file "mysql_chart_second_cross_chain.yaml" "crossChain"
    process_yaml_file "mysql_chart_second_risk_guardian.yaml" "riskGuardian"
    process_yaml_file "mysql_chart_second_chain_v238.yaml" "chain"
}

# # 主程序
main() {
    login
    # 处理mysql数据
    process_queries_mysql
    # 处理pgsql数据
    process_queries_pgsql


 # 遍历业务类型
    for entry in "${BUSINESS_TYPES[@]}"; do
        # 解析键值对
        local tag="${entry%%=*}"
        local business_type="${entry#*=}"
        
        # 跳过无效条目
        [[ -z "$business_type" ]] && continue
        
        # 获取任务ID
        local task_id=$(get_task_value "taskID" "$tag")
        explorer_save_query_task "$tag" "$task_id" "$business_type"
    done
}

# 执行主程序
main
