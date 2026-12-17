import json
import logging
import os
import requests
from access_control import authorize_and_reserve

def rule_report(t, products):
    flagged = products[products['诊断'] != '未触发规则']
    counts = {x: int(products['诊断'].str.contains(x, regex=False).sum()) for x in ['高曝光低点击','高点击低转化','高转化商品','低库存','销售表现异常']}
    actions = []
    if counts['低库存']:
        actions.append('核查低库存商品的可售库存、补货周期和在途数量。')
    if counts['高点击低转化']:
        actions.append('检查高点击低转化商品的价格、详情页与评价，结合访客数据验证原因。')
    if counts['高曝光低点击']:
        actions.append('对高曝光低点击商品测试主图、标题及投放人群。')
    if counts['销售表现异常']:
        actions.append('复核低 ROAS 商品的广告投入及成本，确认是否需要调整投放。')
    if counts['高转化商品']:
        actions.append('检查高转化商品的库存与流量潜力，谨慎测试扩量。')
    if not actions:
        actions.append('当前没有商品触发规则，可检查筛选范围和阈值后持续观察。')
    action_text = '\n'.join(f'{i}. {action}' for i, action in enumerate(actions, 1))
    return (f"### 整体经营总结\n共分析 {len(products)} 个 SKU，销售额 {t['销售额']:.2f}，订单量 {t['订单量']:.0f}。\n\n"
            f"### 商品异常诊断\n触发规则的商品共 {len(flagged)} 个。" + '；'.join(f'{k} {v} 个' for k,v in counts.items()) +
            "。详见商品明细。\n\n### 经营风险\n低库存可能影响销售；低 ROAS 不等同于亏损，数据未包含成本与利润。\n\n"
            "### 优化建议\n根据触发的规则安排核查，原因均为待验证假设。\n\n"
            f"### 优先级行动清单\n{action_text}")

def generate(t, products, access_code=None):
    fallback = rule_report(t, products)
    if access_code is None:
        return fallback, '规则分析'
    allowed, reason = authorize_and_reserve(access_code)
    if not allowed:
        return fallback, reason
    key = os.getenv('DEEPSEEK_API_KEY', '').strip()
    summary = {'总指标': t, '商品数量': len(products), '商品样本说明': '按销售额排序，最多传前30个商品', '商品': json.loads(products.sort_values('销售额', ascending=False).head(30).fillna('无数据').to_json(orient='records', force_ascii=False))}
    try:
        response = requests.post('https://api.deepseek.com/chat/completions', headers={'Authorization': 'Bearer '+key}, json={'model':'deepseek-chat','temperature':0.1,'max_tokens':2500,'messages':[{'role':'system','content':'你是电商分析助手。仅依据提供的数据分析，缺失数据明确说明；禁止编造数字和因果关系。按整体经营总结、商品异常诊断、经营风险、优化建议、优先级行动清单输出。建议标注为待验证假设。'}, {'role':'user','content':json.dumps(summary, ensure_ascii=False)}]}, timeout=90)
        response.raise_for_status()
        choice = response.json()['choices'][0]
        result = choice['message']['content']
        if not result: raise ValueError('返回内容为空')
        return result, 'DeepSeek AI 分析（请核对原始指标）'
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        logging.exception('AI 报告请求失败，已降级')
        return fallback, '规则分析（AI 请求失败，已自动降级）'
