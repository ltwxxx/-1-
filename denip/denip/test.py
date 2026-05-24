#%%
# ----------- 询价文件数据库 -------------
from pathlib import Path
import unittest
import re
data_dir = Path('/home/frank/files/deni/data/报价')
files = [f.name for f in (data_dir.glob('*'))]

#%%
# ---------- AI 客户端 ---------------
from dotenv import load_dotenv
import os
from openai import OpenAI
load_dotenv()

# 从环境变量中获取您的API KEY，配置方法见：https://www.volcengine.com/docs/82379/1399008
api_key = os.getenv('ALIYUN_API_KEY')

client = OpenAI(
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    api_key=api_key,
)

# ---------- 自动询价 ---------------
import json
import openpyxl 
wb = openpyxl.load_workbook('/home/frank/files/deni/data/暖通工程-工程量清单表.xlsx',read_only=True)
ws = wb.active
output_json = '/home/frank/files/deni/test.jsonl'

total_token_cost = 0
file_stk = client.files.list(limit=20)
file_id_map = {
    f.filename: f.id for f in file_stk.data
}
i=0
for row in list(ws.iter_rows(min_row=2, values_only=True))[:5]:
    i+=1
    print(f'当前处理第{i}行：')
    # row 是一整行的数据，格式：元组
    idx, name, description, unit, quant, _, _ = row
    
    if not name or not description:
        continue

    # 提前定义输出格式
    output = {
        "序号": idx,
        "名称": name,
        "品牌": None,
        "单价": None,
        "匹配程度": 0,
        "开销": 0,
        "调试信息": [],
    }

    # 提示词
    prompt_for_idx = f'''
你是一个建造工程师。你正在完成一项报价任务。
这是你当前需要购买的零件，其具体内容如下：

```零件描述
名称: {name} 
描述: {description}
计量单位: {unit}
用量: {quant}
```

当前，采购部门提供的询价单包括: 

```询价单列表
{'\n'.join(files)}
```

每一个xl文件，为一类材料的询价情况。你需要根据该材料，选择你认为最合适的询价单，
你的输出需要严格为询价单的文件名，从询价单列表中选择若干项。
你的最终输出为json字符串，记录匹配到的选单文件名称列表，以及匹配原因，如：

{{matched_files:[不锈钢风管--欣旺达南京项目(启迪风管).xlsx, 江西华岐  钢管.xlsx], reason: "...",}}

注意，保留json字符串格式，不需要代码块包裹、说明等其他内容。
如果你觉得没有任何一项符合要求，输出中的matched_files列表为空即可。
'''
    response = client.responses.create(
        model="qwen3.6-flash",
        input=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": prompt_for_idx
                    }
                ],
            }
        ]
    )
    print('匹配询价单完成')
    # 计算token开销
    output['开销'] += response.usage.total_tokens
    
    # 答案
    try:
        answer_text = response.output[-1].content[0].text
        answer = json.loads(answer_text)
    except:
        output["调试信息"].append(f'在匹配询价单过程中，解析答案失败，输出为{answer_text}')
        with open(output_json, 'a') as f:
            f.write(json.dumps(output) + '\n')
        continue

    if "matched_files" not in answer or "reason" not in answer:
        output["调试信息"].append(f'在匹配询价单过程中，答案格式错误，输出为{answer_text}')
        with open(output_json, 'a') as f:
            f.write(json.dumps(output) + '\n')
        continue

    if not answer["matched_files"]:
        output["调试信息"].append(f'在匹配询价单过程中，没有匹配到任何一项')
        with open(output_json, 'a') as f:
            f.write(json.dumps(output) + '\n')
        continue

    output['调试信息'].append(json.dumps(answer["matched_files"]))
    output["调试信息"].append(answer["reason"])
    for file in answer["matched_files"]:
        if file not in files:
            output["调试信息"].append(f'在匹配询价单过程中，{file}不在询价单列表中')
            continue
        
        if file not in file_id_map.keys():
            # 上传询价单
            upload_info = client.files.create(
                file = Path('/home/frank/files/deni/data/报价') / file, 
                purpose="file-extract"
            )
            file_id_map[file] = upload_info.id
        file_id = file_id_map[file]
        
    # prompt
    prompt_for_price = f'''
这是你当前需要购买的零件，其具体内容如下：

```零件描述
名称: {name} 
描述: {description}
计量单位: {unit}
用量: {quant}
```

当前，你已经匹配到了若干询价单文件，并且上传了，如下：

请你阅读这些询价单，根据零件的描述，选择你认为最合适的零件。
你的输出格式需要严格为json字符串，
该json需要记录你选到的品牌、单价（即 元/计量单位）、匹配程度和选择原因。
其中，匹配程度为0~1的浮点数，如果完全不符合，匹配程度为0；如果完全符合，匹配程度为1。
输出的示例如下：

{{品牌:"欣旺达",单价:30,匹配程度:0.8,选择原因:"..."}}

输出不能带任何其他内容，如说明、代码块等。需要能通过json.loads(output)解析。

注意：
1.如果匹配到同一产品的多个品牌，请选择你认为最合适的品牌。  
2.如果匹配统一产品到多个报价，选择最低的即可。
3.如果你认为完全没有匹配到任何产品，则品牌、单价为空，匹配程度为0，选择原因写为什么认为没有匹配到任何产品。
严禁编造内容，你的所有输出都要经得起询价单的对证！
'''
    msg = [
            {"role": "system", "content": "你是一个建造工程师。你正在完成一项报价任务。"},
            {"role": "system", "content": ','.join([f"fileid://{file_id_map[f]}" for f in answer["matched_files"]][:2])},
            {"role": "user", "content": prompt_for_price}
        ]
    completion = client.chat.completions.create(
        model="qwen3.6-flash",  # "qwen-doc-turbo"仅支持一个文件
        messages=msg
    )
    print('选择零件完成')
    output['开销'] += completion.usage.total_tokens
    total_token_cost += output['开销']
    
    try:
        price_text = completion.choices[0].message.content
        price_dict = json.loads(price_text)
    except:
        output['调试信息'].append(f'在选择零件过程中，解析答案失败，输出为{price_text}')
        with open(output_json, 'a') as f:
            f.write(json.dumps(output) + '\n')
        continue

    if "品牌" not in price_dict or "单价" not in price_dict or "匹配程度" not in price_dict or "选择原因" not in price_dict:
        output['调试信息'].append(f'在选择零件过程中，答案格式错误，输出为{price_text}')
        with open(output_json, 'a') as f:
            f.write(json.dumps(output) + '\n')
        continue
    
    output['品牌'] = price_dict['品牌']
    output['单价'] = float(price_dict['单价']) if price_dict['单价'] else None
    output['匹配程度'] = float(price_dict['匹配程度']) if price_dict['匹配程度'] else 0
    output['调试信息'].append(price_dict['选择原因'])

    # 保存
    with open(output_json, 'a') as f:
        f.write(json.dumps(output) + '\n')

    print(output)
    print('-' * 40)
print(f'总开销：{total_token_cost} tokens')

#%%
# 转excel
import polars as pl
jsonfile = pl.read_ndjson(output_json)
jsonfile.write_excel('output.xlsx')
    

# %%
