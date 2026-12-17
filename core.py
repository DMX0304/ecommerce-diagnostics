"""数据校验和可解释的商品经营计算。"""
import logging
import pandas as pd

COLS = ['SKU', '商品名称', '日期', '曝光量', '点击量', '加购量', '订单量', '销售额', '广告花费', '库存']
NUM = COLS[3:]
COUNT = ['曝光量', '点击量', '加购量', '订单量', '库存']

def clean(df):
    missing = [c for c in COLS if c not in df.columns]
    if missing:
        raise ValueError('缺少字段：' + '、'.join(missing))
    df = df[COLS].copy()
    if df.empty:
        raise ValueError('数据为空')
    for c in ['SKU', '商品名称']:
        if df[c].isna().any() or df[c].astype(str).str.strip().eq('').any():
            raise ValueError(f'{c}不能为空')
        df[c] = df[c].astype(str).str.strip()
    df['日期'] = pd.to_datetime(df['日期'], errors='coerce')
    if df['日期'].isna().any():
        raise ValueError('日期格式无效或缺失')
    for c in NUM:
        original = df[c]
        converted = pd.to_numeric(original, errors='coerce')
        if (converted.isna() & original.notna() & original.astype(str).str.strip().ne('')).any():
            raise ValueError(f'{c}包含无效数字')
        df[c] = converted.fillna(0)
        if (df[c] < 0).any() or (c in COUNT and (df[c] % 1 != 0).any()):
            raise ValueError(f'{c}必须为非负数，数量字段须为整数')
    if df.duplicated(['SKU', '日期']).any():
        raise ValueError('存在重复 SKU 和日期，请先去重')
    if ((df['点击量'] > df['曝光量']) | (df['加购量'] > df['点击量']) | (df['订单量'] > df['加购量'])).any():
        raise ValueError('漏斗数量必须满足曝光量 ≥ 点击量 ≥ 加购量 ≥ 订单量；如口径不同请先调整数据')
    logging.info('已校验 %s 行', len(df))
    return df

def ratio(a, b):
    return a / b if b else None

def analyze(df, exposure=1000, ctr=0.03, clicks=100, cvr=0.03, good_cvr=0.15, stock=20, roas=1):
    # 库存是时点值，采用 SKU 最近一天；其余字段为每天增量。
    ordered = df.sort_values('日期')
    sums = ordered.groupby('SKU', as_index=False)[['曝光量','点击量','加购量','订单量','销售额','广告花费']].sum()
    latest = ordered.groupby('SKU', as_index=False).tail(1)[['SKU','商品名称','库存']]
    products = sums.merge(latest, on='SKU')
    for name, a, b in [('CTR','点击量','曝光量'),('加购率','加购量','点击量'),('CVR','订单量','点击量'),('ROAS','销售额','广告花费')]:
        products[name] = products[a].div(products[b].replace(0, float('nan')))
    def flags(r):
        out=[]
        if r['曝光量'] >= exposure and r['CTR'] < ctr: out.append('高曝光低点击')
        if r['点击量'] >= clicks and r['CVR'] < cvr: out.append('高点击低转化')
        if r['点击量'] >= clicks and r['CVR'] >= good_cvr: out.append('高转化商品')
        if r['库存'] <= stock: out.append('低库存')
        if r['广告花费'] > 0 and r['ROAS'] < roas: out.append('销售表现异常：低 ROAS')
        return '、'.join(out) or '未触发规则'
    products['诊断'] = products.apply(flags, axis=1)
    totals = {c: float(df[c].sum()) for c in ['曝光量','点击量','加购量','订单量','销售额','广告花费']}
    totals['库存'] = float(products['库存'].sum())
    for name,a,b in [('CTR','点击量','曝光量'),('加购率','加购量','点击量'),('CVR','订单量','点击量'),('ROAS','销售额','广告花费')]: totals[name]=ratio(totals[a],totals[b])
    return totals, products

def funnel(t):
    names=['曝光量','点击量','加购量','订单量']
    return [{'环节': n, '数量': t[n], '环节转化率': ratio(t[n],t[names[i-1]]) if i else None, '流失率': (1-ratio(t[n],t[names[i-1]])) if i and t[names[i-1]] else None} for i,n in enumerate(names)]

def recommend(products):
    """基于已触发规则列出待核查与扩量候选，不代表个性化推荐。"""
    rows = []
    for _, p in products.iterrows():
        tags = p['诊断']
        issues = []
        if '低库存' in tags:
            issues.append(f"库存 {p['库存']:.0f} 件，先核实补货")
        if '高曝光低点击' in tags:
            issues.append(f"曝光 {p['曝光量']:.0f}，点击率 {p['CTR']:.1%}，检查主图和标题")
        if '高点击低转化' in tags:
            issues.append(f"点击 {p['点击量']:.0f}，下单转化率 {p['CVR']:.1%}，检查详情页和价格")
        if '销售表现异常' in tags:
            issues.append(f"广告回报 {p['ROAS']:.2f}，复核广告和成本")
        if issues:
            rows.append({'类型':'优先排查', 'SKU':p['SKU'], '商品名称':p['商品名称'], '推荐理由':'；'.join(issues), '排序依据':float(p['销售额'])})
        elif '高转化商品' in tags:
            rows.append({'类型':'扩量候选', 'SKU':p['SKU'], '商品名称':p['商品名称'], '推荐理由':f"点击 {p['点击量']:.0f}，下单转化率 {p['CVR']:.1%}；可先验证库存与利润", '排序依据':float(p['销售额'])})
    return pd.DataFrame(rows, columns=['类型','SKU','商品名称','推荐理由','排序依据']).sort_values('排序依据', ascending=False, ignore_index=True)
