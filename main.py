from time import sleep

import akshare as ak

from client import StrapiClient

# ===================== 配置 =====================
STRAPI_URL = "http://localhost:1337/api"
STRAPI_TOKEN = "2cc6ac18d876c3f5536304876a2ab4cbee6a37b93cad9b59e0530912fa320f3982d6218d725039906193e17bceda70cf6ebb4340cdc09d9c877ff4084a1123fb522e834596d9f50e7ae4a49bf5d1b5fc65c5578d8db9c3ce01d0033c5d7b30c7bd58c38182e95f501409d6130eeb0c9bef8cde752ef3fbde46d8a470377719bc"


client = StrapiClient(STRAPI_URL,STRAPI_TOKEN)

def update_existing_stock_codes(client):

    # 1. 一次性获取所有已存在的代码 (假设数据量在万级别，Strapi 分页需调大)
    all_existing = client.get("stocks", params={"fields": ["code"], "pagination[limit]": 10000})
    existing_codes = {item["code"] for item in all_existing.get("data", [])} # 这里的路径根据你的响应调整

    # ===================== 获取股票实时数据 =====================
    stock_df = ak.stock_zh_a_spot()  # 你之前能用的接口
    # 2. 循环时只在内存中对比
    for idx, row in stock_df.iterrows():
        if row["代码"] in existing_codes:
            continue  # 内存对比极其快，跳过请求
        code = row["代码"]
        name = row["名称"]


        client.create(
            "stocks",
            data={
                "code": code,
                "name": name
            }
        )


def init_stock_kline(client):
    # 1. 获取 stock_klines 关联为空的股票
    # 过滤条件说明：filters[stock_klines][id][$null]=true 表示筛选关联 K 线 ID 为空的记录
    params = {
        "fields": ["code"],
        "filters": {
            "stock_klines": {
                "id": {
                    "$null": "true"
                }
            }
        },
        "pagination[limit]": 10000  # 建议一次处理 1000 条，处理完再跑一次，或者用循环
    }

    print("正在查询尚未同步 K 线数据的股票...")
    all_existing = client.get("stocks", params=params)
    print(f"已获取 {len(all_existing.get('data', []))} 条数据。")
    existing_codes = {item["documentId"]: item["code"] for item in all_existing.get("data", [])}

    # 用于记录失败的股票信息
    failed_stocks = []

    for documentId, code in existing_codes.items():
        try:
            print(f"正在同步股票: {code} ...")
            # 获取 K 线数据
            stock_kline_df = ak.stock_zh_a_daily(symbol=code, start_date="20230101", end_date="20260426", adjust="qfq")

            if stock_kline_df.empty:
                print(f"警告: 股票 {code} 返回数据为空，跳过。")
                continue

            for idx, row in stock_kline_df.iterrows():
                # 处理日期
                date_str = row["date"]
                if hasattr(date_str, 'strftime'):
                    date_str = date_str.strftime("%Y-%m-%d")
                else:
                    date_str = str(date_str)

                # 提交数据
                res = client.create(
                    "stock-klines",
                    data={
                        "stock": documentId,
                        "trade_date": date_str,
                        "open": float(row["open"]),
                        "high": float(row["high"]),
                        "low": float(row["low"]),
                        "close": float(row["close"]),
                        "volume": int(row["volume"]),
                        "amount": int(row["amount"])
                    }
                )

                # 如果 client.create 返回了特定错误状态码，也可以记录
                # 假设 res 是 response 对象，如果是 False 则代表删除/创建失败
                if res is False:
                    raise Exception("API 创建失败")

            print(f"✅ 股票 {code} 同步完成")
            sleep(1)  # 适当延迟

        except Exception as e:
            error_msg = f"错误: 股票 {code} 处理失败，原因: {str(e)}"
            print(error_msg)
            failed_stocks.append({
                "code": code,
                "documentId": documentId,
                "error": str(e)
            })
            # 遇到错误后稍作休息，防止触发 API 熔断
            sleep(2)

    # 打印最终总结
    print("\n" + "=" * 30)
    print(f"同步任务结束。成功: {len(existing_codes) - len(failed_stocks)} 只，失败: {len(failed_stocks)} 只。")

    if failed_stocks:
        print("以下股票同步失败:")
        for f in failed_stocks:
            print(f"- {f['code']}: {f['error']}")

    return failed_stocks


def remove_duplicate_stocks(client):
    # 1. 获取所有股票数据
    print("正在检索全量数据以检查重复项...")
    # 建议加上 pagination[limit]=-1 (Strapi 特有，代表不限制数量)
    # 或者设为一个足够大的值如 10000
    response = client.get("stocks", params={"fields": ["code"], "pagination[limit]": 10000})
    items = response.get("data", [])

    if not items:
        print("数据库为空，无需清理。")
        return

    # 2. 统计重复情况
    # code_records 格式: { "股票代码": [docId1, docId2, ...] }
    code_records = {}
    for item in items:
        code = item["code"]
        doc_id = item.get("documentId")  # Strapi 5 推荐使用 documentId

        if code not in code_records:
            code_records[code] = []
        code_records[code].append(doc_id)

    # 3. 执行删除操作
    total_deleted = 0
    for code, ids in code_records.items():
        if len(ids) > 1:
            print(f"发现重复代码 {code}，共 {len(ids)} 条记录。")
            # 保留第一个 (ids[0])，删除后续所有
            to_delete = ids[1:]
            for target_id in to_delete:
                print(f"  正在删除多余记录 ID: {target_id}...", end="")
                success = client.delete("stocks", target_id)
                if success:
                    print(" 成功")
                    total_deleted += 1
                else:
                    print(" 失败 (可能已被删除或权限不足)")

    print(f"\n清理完成！共删除 {total_deleted} 条重复记录。")

if __name__ == '__main__':
    init_stock_kline( client )