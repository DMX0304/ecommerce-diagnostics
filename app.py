import logging
import pandas as pd
import plotly.express as px
import streamlit as st
from core import clean, analyze, funnel
from report import generate

logging.basicConfig(level=logging.INFO)
st.set_page_config(page_title='商品经营诊断助手', layout='wide')
st.title('商品经营诊断助手')
st.caption('电商经营分析演示 · 发现问题、追踪漏斗、生成行动建议')
with st.sidebar:
    st.header('数据与诊断设置')
    upload = st.file_uploader('上传 CSV 或 Excel', type=['csv','xlsx'])
    exposure = st.number_input('高曝光门槛', min_value=0, value=1000)
    ctr = st.slider('低 CTR 阈值', 0.0, 1.0, 0.03, 0.01)
    clicks = st.number_input('点击量门槛', min_value=0, value=100)
    cvr = st.slider('低 CVR 阈值', 0.0, 1.0, 0.03, 0.01)
    good = st.slider('高 CVR 阈值', 0.0, 1.0, 0.15, 0.01)
    stock = st.number_input('低库存阈值', min_value=0, value=20)
    roas = st.number_input('低 ROAS 阈值', min_value=0.0, value=1.0)
try:
    if upload is None:
        raw = pd.read_csv('data/demo.csv', encoding='utf-8-sig')
        st.info('当前使用模拟数据，仅用于功能演示，不能代表真实用户行为。')
    elif upload.name.lower().endswith('.csv'):
        raw = pd.read_csv(upload, encoding='utf-8-sig', dtype={'SKU':str})
    else:
        raw = pd.read_excel(upload, dtype={'SKU':str})
    df = clean(raw)
    totals, products = analyze(df, exposure, ctr, clicks, cvr, good, stock, roas)
except Exception as e:
    st.error(f'数据读取或校验失败：{e}')
    st.stop()

tabs = st.tabs(['经营数据总览','商品经营分析','用户行为分析','AI 诊断报告'])
def fmt(x, percent=False):
    return '无数据' if x is None else (f'{x:.2%}' if percent else f'{x:,.2f}')
with tabs[0]:
    st.subheader('经营概览')
    st.caption(f"分析范围：{df['日期'].min():%Y-%m-%d} 至 {df['日期'].max():%Y-%m-%d} · {len(products)} 个 SKU · {len(df)} 条记录")
    cols = st.columns(4)
    for col, key in zip(cols, ['曝光量','点击量','销售额','库存']): col.metric(key, fmt(totals[key]))
    cols = st.columns(4)
    for col, key in zip(cols, ['CTR','加购率','CVR','ROAS']): col.metric(key, fmt(totals[key], key != 'ROAS'))
    st.caption('库存取每个 SKU 最后一天的库存；其余数量、金额按日期累加。')
    st.subheader('值得关注')
    flags = [('低库存', '库存风险'), ('高曝光低点击', '流量吸引力'), ('高点击低转化', '购买转化'), ('销售表现异常', '广告回报')]
    cols = st.columns(4)
    for col, (flag, label) in zip(cols, flags):
        col.metric(label, f"{products['诊断'].str.contains(flag, regex=False).sum()} 个商品")
    st.caption('以上为可解释规则识别的线索，具体原因需结合实际业务核实。')
with tabs[1]:
    st.subheader('商品诊断明细')
    st.caption('根据左侧阈值自动识别商品，以下百分比为小数形式：0.03 代表 3%。')
    st.dataframe(products, use_container_width=True, hide_index=True)
    st.caption('低 ROAS 仅代表广告回报低于阈值，不代表亏损。')
with tabs[2]:
    st.subheader('从曝光到下单')
    f = pd.DataFrame(funnel(totals))
    st.plotly_chart(px.funnel(f, x='数量', y='环节'), use_container_width=True)
    st.dataframe(f.style.format({'环节转化率':'{:.2%}','流失率':'{:.2%}'}, na_rep='无数据'), use_container_width=True, hide_index=True)
    st.caption('漏斗基于汇总事件数量，并非独立用户追踪；模拟数据不能代表真实用户行为。')
with tabs[3]:
    st.subheader('生成经营诊断')
    st.caption('先由程序计算指标和识别异常，再整理为经营总结与行动清单。')
    st.caption('AI 分析基于当前汇总数据；上传真实数据并配置 API Key 时，数据会发送给 DeepSeek。')
    if st.button('一键生成分析报告', type='primary'):
        with st.spinner('正在生成报告……'):
            result, mode = generate(totals, products)
        st.info(mode)
        st.markdown(result)
