import logging
import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from core import clean, analyze, funnel, recommend
from report import generate

logging.basicConfig(level=logging.INFO)
st.set_page_config(page_title='商品经营诊断助手', layout='wide')
# Streamlit 惰性加载 secrets；读取一次后顶层键才会进入环境变量。
try:
    st.secrets.get('DEEPSEEK_API_KEY')
except StreamlitSecretNotFoundError:
    pass  # 未配置 secrets 时仍可使用规则报告
st.title('商品经营诊断助手')
st.caption('电商经营分析演示 · 发现问题、追踪漏斗、生成行动建议')
with st.sidebar:
    st.header('选择数据')
    upload = st.file_uploader('上传 CSV 或 Excel', type=['csv','xlsx'], help='未上传时使用内置模拟数据。')
    source_kind = st.radio('数据来源', ['模拟数据','实际业务数据'], help='请根据上传文件的真实来源选择。') if upload else '模拟数据'
    with st.expander('高级设置：调整诊断标准'):
        st.caption('默认值仅用于演示；阈值针对选定时间内每个 SKU 的汇总数据。')
        exposure = st.number_input('高曝光门槛（次）', min_value=0, value=1000, help='达到此曝光量后，才判断是否高曝光低点击。')
        ctr = st.slider('点击率低于（%）', 0, 100, 3, 1, help='点击量 ÷ 曝光量。') / 100
        clicks = st.number_input('最低点击量（次）', min_value=0, value=100, help='达到此点击量后，才判断高低转化。')
        cvr = st.slider('下单转化率低于（%）', 0, 100, 3, 1, help='订单量 ÷ 点击量。') / 100
        good = st.slider('下单转化率达到（%）', 0, 100, 15, 1, help='达到该比例可标记为高转化商品。') / 100
        stock = st.number_input('库存不超过（件）', min_value=0, value=20, help='取每个 SKU 最新日期的库存。')
        roas = st.number_input('广告回报低于', min_value=0.0, value=1.0, help='销售额 ÷ 广告花费；不代表利润。')
    if cvr >= good:
        st.warning('低转化标准应小于高转化标准，请调整。')
        st.stop()
try:
    if upload is None:
        raw = pd.read_csv('data/demo.csv', encoding='utf-8-sig')
    elif upload.name.lower().endswith('.csv'):
        raw = pd.read_csv(upload, encoding='utf-8-sig', dtype={'SKU':str})
    else:
        raw = pd.read_excel(upload, dtype={'SKU':str})
    df = clean(raw)
    totals, products = analyze(df, exposure, ctr, clicks, cvr, good, stock, roas)
    if source_kind == '模拟数据':
        st.info('当前数据标记为模拟数据，仅用于功能演示，不能代表真实经营或用户行为。')
    else:
        st.info('当前使用上传的业务数据。建议先确认数据口径及使用授权。')
except Exception as e:
    st.error(f'数据读取或校验失败：{e}')
    st.stop()

tabs = st.tabs(['经营数据总览','商品经营分析','关注商品推荐','用户行为分析','诊断报告'])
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
    st.caption('手机查看：选择商品即可查看摘要；如果下方表格加载缓慢，仍可使用此处。')
    product_ids = products['SKU'].astype(str).tolist()
    chosen = st.selectbox('选择商品', product_ids, format_func=lambda sku: f"{sku} | {products.loc[products['SKU'].astype(str) == sku, '商品名称'].iloc[0]}")
    item = products.loc[products['SKU'].astype(str) == chosen].iloc[0]
    st.write(f"**诊断：** {item['诊断']}")
    st.write(f"曝光：{item['曝光量']:,.0f} | 点击：{item['点击量']:,.0f} | 订单：{item['订单量']:,.0f} | 库存：{item['库存']:,.0f}")
    st.write(f"CTR：{fmt(item['CTR'], True)} | CVR：{fmt(item['CVR'], True)} | ROAS：{fmt(item['ROAS'])}")
    st.dataframe(products, use_container_width=True, hide_index=True)
    st.caption('低 ROAS 仅代表广告回报低于阈值，不代表亏损。')
with tabs[2]:
    st.subheader('推荐优先关注的商品')
    st.caption('基于当前诊断规则推荐运营人员关注的商品，不是面向消费者的个性化推荐。各组按销售额从高到低排列；建议需结合实际情况验证。')
    candidates = recommend(products)
    for group in ['优先排查', '扩量候选']:
        selected = candidates[candidates['类型'] == group].drop(columns=['类型','排序依据'])
        st.markdown(f'**{group} · {len(selected)} 个商品**')
        if selected.empty:
            st.caption('当前没有符合条件的商品。')
        else:
            st.dataframe(selected, use_container_width=True, hide_index=True)
    st.caption('同时存在风险和高转化的商品优先进入排查，避免忽略库存或广告风险。')
with tabs[3]:
    st.subheader('从曝光到下单')
    f = pd.DataFrame(funnel(totals))
    st.plotly_chart(px.funnel(f, x='数量', y='环节'), use_container_width=True)
    st.dataframe(f.style.format({'环节转化率':'{:.2%}','流失率':'{:.2%}'}, na_rep='无数据'), use_container_width=True, hide_index=True)
    st.caption('漏斗基于汇总事件数量，并非独立用户追踪；模拟数据不能代表真实用户行为。')
with tabs[4]:
    st.subheader('生成经营诊断')
    st.caption('先由程序计算指标和识别异常，再整理为经营总结与行动清单。')
    if st.button('生成规则报告', type='primary'):
        with st.spinner('正在生成报告……'):
            result, mode = generate(totals, products)
        st.info(mode)
        st.markdown(result)
    st.divider()
    st.subheader('DeepSeek AI 分析（受限使用）')
    st.caption('需输入授权访问码。调用时会将经营汇总指标和最多 30 个商品的名称、SKU 与指标发送至 DeepSeek；请勿上传无权分享的数据。AI 结果需要对照原始指标核验。')
    with st.form('ai_report'):
        code = st.text_input('AI 访问码', type='password', max_chars=128)
        consent = st.checkbox('我了解所选数据将发送给 DeepSeek，并确认有权分享')
        submitted = st.form_submit_button('生成 DeepSeek 报告')
    if submitted:
        if not consent:
            st.warning('请先确认数据发送说明。')
        elif not code:
            st.warning('请输入 AI 访问码。')
        else:
            with st.spinner('正在生成报告……'):
                result, mode = generate(totals, products, access_code=code)
            st.info(mode)
            st.markdown(result)
