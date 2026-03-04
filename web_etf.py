import streamlit as st
import pandas as pd
import requests
import akshare as ak
import urllib3
import datetime

# 消除安全警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ================= 网页界面设置 =================
st.set_page_config(page_title="ETF 溢价率监控看板", page_icon="📈", layout="wide")
st.title("📈 跨境 ETF 溢价率监控看板")
st.markdown("数据双引擎抓取：腾讯财经 (价格) + 东方财富 (净值)")

# 让用户在网页上直接修改 ETF 列表
etf_input = st.text_input("🔍 请输入要监控的场内基金代码（用英文逗号隔开）:", "513310, 159687, 513870, 159655")
ETF_LIST = [code.strip() for code in etf_input.split(",")]
START_DATE = "2023-01-01"
# ===============================================

# 缓存数据功能（网页刷新时不用每次都重新去拉取数据，速度更快）
@st.cache_data(ttl=3600) 
def get_price_from_tencent(fund_code):
    prefix = 'sh' if fund_code.startswith('5') else 'sz'
    url = f"http://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={prefix}{fund_code},day,,,1000,qfq"
    try:
        headers = {'User-Agent': 'Mozilla/5.0'}
        res = requests.get(url, headers=headers, timeout=10, verify=False)
        data = res.json()
        kline_list = data['data'][f'{prefix}{fund_code}']['day']
        df = pd.DataFrame(kline_list).iloc[:, [0, 2]]
        df.columns = ['日期', '场内收盘价']
        df['日期'] = pd.to_datetime(df['日期'])
        df['场内收盘价'] = df['场内收盘价'].astype(float)
        return df
    except:
        return None

@st.cache_data(ttl=3600)
def get_etf_premium_rate(fund_code):
    df_price = get_price_from_tencent(fund_code)
    if df_price is None or df_price.empty: return None

    try:
        df_nav = ak.fund_etf_fund_info_em(fund=fund_code, start_date="20230101", end_date=datetime.datetime.now().strftime("%Y%m%d"))
        df_nav = df_nav[['净值日期', '单位净值']]
    except:
        try:
            df_nav = ak.fund_open_fund_info_em(fund=fund_code, indicator="单位净值走势")
            df_nav = df_nav[['净值日期', '单位净值']]
        except: return None
            
    try:
        df_nav['净值日期'] = pd.to_datetime(df_nav['净值日期'])
        df_merge = pd.merge(df_price, df_nav, left_on='日期', right_on='净值日期', how='inner')
        if df_merge.empty: return None
        df_merge['溢价率(%)'] = (df_merge['场内收盘价'] - df_merge['单位净值']) / df_merge['单位净值'] * 100
        df_merge = df_merge[df_merge['日期'] >= pd.to_datetime(START_DATE)]
        return df_merge[['日期', '场内收盘价', '单位净值', '溢价率(%)']].sort_values('日期')
    except: return None

# ================= 核心渲染逻辑 =================
# 添加一个运行按钮
if st.button("🚀 开始获取最新数据"):
    summary_data = []
    chart_data_dict = {}
    
    # 在网页上显示一个漂亮的加载进度条
    progress_text = "正在全网抓取数据，请稍候..."
    my_bar = st.progress(0, text=progress_text)
    
    for i, code in enumerate(ETF_LIST):
        df = get_etf_premium_rate(code)
        if df is not None and not df.empty:
            latest = df.iloc[-1]
            summary_data.append({
                "基金代码": code,
                "最新日期": latest['日期'].strftime('%Y-%m-%d'),
                "场内价格": round(latest['场内收盘价'], 3),
                "单位净值": round(latest['单位净值'], 3),
                "最新溢价率(%)": round(latest['溢价率(%)'], 2)
            })
            
            # 把数据整理成 Streamlit 折线图喜欢的格式
            temp_df = df[['日期', '溢价率(%)']].set_index('日期')
            temp_df.columns = [code]
            chart_data_dict[code] = temp_df
        
        # 更新进度条
        my_bar.progress((i + 1) / len(ETF_LIST), text=f"已完成 {code} 的数据加载...")
    
    my_bar.empty() # 加载完毕后清空进度条

    if summary_data:
        # 1. 渲染数据表格
        st.subheader("📊 今日数据速览 (按溢价率排序)")
        summary_df = pd.DataFrame(summary_data).sort_values(by="最新溢价率(%)", ascending=False)
        st.dataframe(summary_df, use_container_width=True, hide_index=True)
        
        # 2. 渲染走势图
        st.subheader("📈 历史折溢价率多线对比")
        # 把所有基金的数据横向拼接到一起，然后直接用 Streamlit 原生画图
        if chart_data_dict:
            final_chart_data = pd.concat(chart_data_dict.values(), axis=1)
            st.line_chart(final_chart_data)
    else:
        st.error("❌ 数据获取失败，请检查网络或基金代码。")