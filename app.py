import os
import platform
import re
from collections import Counter
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from wordcloud import WordCloud

from convert import parse

REQUIRED_COLUMNS = ["Date", "User", "Message"]
ENCODINGS = ["utf-8-sig", "utf-8", "cp949"]
# 파일을 업로드하지 않았을 때 기본으로 분석할 대화 파일 (app.py와 같은 폴더)
DEFAULT_FILE = Path(__file__).parent / "KakaoTalk_20261214_0941_30_181_group.txt"

st.set_page_config(page_title="카카오톡 대화 분석기", page_icon="💬", layout="wide")



def decode(raw: bytes) -> str:
    """여러 인코딩을 시도하며 바이트를 문자열로 변환한다."""
    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("파일 인코딩을 확인할 수 없습니다. (UTF-8 또는 CP949만 지원)")


def load_file(name: str, raw: bytes) -> pd.DataFrame:
    """txt(카카오톡 대화) 또는 csv 파일 내용을 DataFrame으로 변환한다."""
    text = decode(raw)
    if name.lower().endswith(".csv"):
        from io import StringIO

        return pd.read_csv(StringIO(text))
    return parse(text)


# ---------------------------------------------------------------------------
# 사이드바: 제목, 설명, 파일 업로드, 기본 정보, 사용 방법
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("💬 카카오톡 대화 분석기")
    st.caption("카카오톡 대화 내용을 올리면 참여자별 통계, 시간대별 패턴, 자주 쓰는 단어, 답장 속도를 분석해 줍니다.")
    st.divider()

    uploaded_file = st.file_uploader(
        "📂 대화 파일 업로드",
        type=["txt", "csv"],
        help="카카오톡 대화 내보내기 txt 파일 또는 Date, User, Message 칼럼이 있는 CSV 파일",
    )

# 업로드한 파일이 있으면 그 파일을, 없으면 서버에 있는 기본 파일(DEFAULT_FILE)을 분석한다.
using_default = False
if uploaded_file is not None:
    source_name, source_bytes = uploaded_file.name, uploaded_file.getvalue()
elif DEFAULT_FILE.exists():
    source_name, source_bytes = DEFAULT_FILE.name, DEFAULT_FILE.read_bytes()
    using_default = True
else:
    source_name = source_bytes = None

df = None
if source_bytes is not None:
    try:
        df = load_file(source_name, source_bytes)
    except Exception as e:
        st.sidebar.error(f"파일을 불러오는 중 오류가 발생했습니다: {e}")
    else:
        missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
        if missing:
            st.sidebar.error(
                f"필수 칼럼이 없습니다: {', '.join(missing)}\n\n"
                f"현재 칼럼: {', '.join(map(str, df.columns))}"
            )
            df = None
        elif df.empty:
            st.sidebar.warning(
                "메시지를 찾지 못했습니다. PC 카카오톡에서 내보낸 대화 txt 파일이 맞는지 확인해 주세요."
            )
            df = None

with st.sidebar:
    if df is not None:
        if using_default:
            st.info(f"📌 기본 파일 '{source_name}'을(를) 분석 중입니다. 다른 파일을 올리면 그 파일로 바뀝니다.")
        else:
            st.success(f"'{source_name}' 파일을 불러왔습니다.")
        st.subheader("ℹ️ 기본 정보")

        sidebar_users = df["User"].dropna().astype(str).unique().tolist()
        sidebar_dates = pd.to_datetime(df["Date"], errors="coerce").dropna()

        st.metric("💬 메시지 수", f"{len(df):,}개")
        st.markdown(f"**👥 참여자 ({len(sidebar_users)}명)**")
        st.write(", ".join(sidebar_users))
        if sidebar_dates.empty:
            st.markdown("**📅 기간**")
            st.write("날짜를 해석할 수 없습니다.")
        else:
            first, last = sidebar_dates.min(), sidebar_dates.max()
            days = (last.normalize() - first.normalize()).days + 1
            st.markdown(f"**📅 기간 ({days:,}일)**")
            st.write(f"{first:%Y-%m-%d} ~ {last:%Y-%m-%d}")

    st.divider()
    with st.expander("📖 사용 방법", expanded=df is None):
        st.markdown(
            """
1. **PC 카카오톡**에서 분석할 대화방을 엽니다.
2. 우측 상단 **메뉴(≡) → 대화 내보내기**로 대화를 txt로 저장합니다.
3. 위의 **대화 파일 업로드**에 저장한 파일을 올립니다.
4. 메인 화면의 탭에서 분석 결과를 확인합니다.

**탭 안내**
- 📊 **기본 통계**: 메시지 수, 참여자별 글자 수
- ⏰ **시간 분석**: 시간대·요일·월별 대화량
- 🔤 **단어 분석**: 자주 쓰는 단어, 워드클라우드
- ⚡ **답장 속도**: 평균 답장 시간, 읽씹 횟수

CSV 파일은 `Date`, `User`, `Message` 칼럼이 필요합니다.
"""
        )

if df is None:
    if source_bytes is None:
        st.info("👈 왼쪽 사이드바에서 카카오톡 대화 파일을 업로드해 주세요.")
    st.stop()


# ---------------------------------------------------------------------------
# 탭 구성
# ---------------------------------------------------------------------------
tab_basic, tab_time, tab_words, tab_reply = st.tabs(
    ["📊 기본 통계", "⏰ 시간 분석", "🔤 단어 분석", "⚡ 답장 속도"]
)

# 아래 블록은 위에서부터 차례로 실행되므로, 앞 탭에서 만든 변수(stats_df 등)를 뒤 탭이 사용한다.
# 화면에 보이는 탭 순서는 st.tabs()에 적은 순서를 따른다.

with tab_basic:
    # --- 대시보드 스타일 (숫자·라벨 색상) ---
    st.markdown(
        """
        <style>
        [data-testid="stMetricValue"] { color: #5B6CFF; font-weight: 700; }
        [data-testid="stMetricLabel"] p { color: #6B7280; font-size: 0.9rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # --- 집계 ---
    stats_df = df.dropna(subset=["User"]).copy()
    stats_df["User"] = stats_df["User"].astype(str)
    stats_df["Message"] = stats_df["Message"].fillna("").astype(str)
    stats_df["Length"] = stats_df["Message"].str.len()

    stats = (
        stats_df.groupby("User")
        .agg(
            메시지수=("Message", "size"),
            총글자수=("Length", "sum"),
            평균길이=("Length", "mean"),
        )
        .reset_index()
        .rename(columns={"User": "참여자"})
    )
    stats["평균길이"] = stats["평균길이"].round(1)
    stats["비율"] = (stats["메시지수"] / stats["메시지수"].sum() * 100).round(1)

    PALETTE = px.colors.qualitative.Set2
    # 메시지를 많이 보낸 순서대로 색을 배정해서, 카드와 차트의 색을 맞춘다.
    ranked = stats.sort_values("메시지수", ascending=False).reset_index(drop=True)
    USER_COLORS = {u: PALETTE[i % len(PALETTE)] for i, u in enumerate(ranked["참여자"])}

    def style_chart(fig, y_title: str, height: int = 380):
        """차트 공통 스타일."""
        fig.update_layout(
            template="plotly_white",
            height=height,
            showlegend=False,
            margin=dict(l=10, r=10, t=30, b=10),
            xaxis_title=None,
            yaxis_title=y_title,
            font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
            bargap=0.3,
        )
        fig.update_traces(marker_line_width=0, textposition="outside", cliponaxis=False)
        fig.update_yaxes(gridcolor="#eeeeee")
        return fig

    WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]
    kpi_dates = pd.to_datetime(df["Date"], errors="coerce").dropna()
    total_messages = len(df)
    total_chars = int(stats_df["Length"].sum())
    n_users = len(ranked)

    if kpi_dates.empty:
        daily = None
    else:
        day_counts = kpi_dates.dt.normalize().value_counts().sort_index()
        daily = day_counts.reindex(
            pd.date_range(day_counts.index.min(), day_counts.index.max(), freq="D"), fill_value=0
        )

    # --- 핵심 지표 카드 (1줄) ---
    st.subheader("📌 한눈에 보기")
    r1 = st.columns(4)
    r1[0].metric(
        "💬 전체 메시지 수",
        f"{total_messages:,}개",
        border=True,
        chart_data=daily.tolist() if daily is not None and len(daily) > 1 else None,
        chart_type="area",
        help="아래 작은 그래프는 날짜별 메시지 수입니다.",
    )
    if daily is not None:
        n_days = len(daily)
        active_days = int((daily > 0).sum())
        first_day, last_day = daily.index[0], daily.index[-1]
        r1[1].metric(
            "📅 대화 기간",
            f"{n_days:,}일",
            f"{first_day:%Y.%m.%d} ~ {last_day:%Y.%m.%d}",
            delta_color="off",
            delta_arrow="off",
            border=True,
        )
        r1[2].metric(
            "📈 일평균 메시지 수",
            f"{total_messages / n_days:,.1f}개",
            "매일 대화했어요"
            if active_days == n_days
            else f"대화한 날 {active_days}일 / 활동일 평균 {total_messages / active_days:,.1f}개",
            delta_color="off",
            delta_arrow="off",
            border=True,
            help="전체 메시지 수 ÷ 대화 기간(일). 메시지가 없는 날도 포함해서 나눕니다.",
        )
    else:
        r1[1].metric("📅 대화 기간", "-", border=True)
        r1[2].metric("📈 일평균 메시지 수", "-", border=True)
    r1[3].metric(
        "👥 참여자 수",
        f"{n_users}명",
        f"1인당 평균 {total_messages / n_users:,.1f}개",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )

    # --- 핵심 지표 카드 (2줄) ---
    r2 = st.columns(4)
    r2[0].metric("🔤 총 글자 수", f"{total_chars:,}자", border=True)
    r2[1].metric(
        "📏 평균 메시지 길이",
        f"{total_chars / total_messages:,.1f}자",
        border=True,
    )
    if daily is not None:
        busiest_day, busiest_cnt = daily.idxmax(), int(daily.max())
        r2[2].metric(
            "🔥 가장 활발한 날",
            f"{busiest_day:%m/%d} ({WEEKDAY_KO[busiest_day.day_of_week]})",
            f"메시지 {busiest_cnt:,}개",
            delta_color="off",
            delta_arrow="off",
            border=True,
        )
    else:
        r2[2].metric("🔥 가장 활발한 날", "-", border=True)
    top_row = ranked.iloc[0]
    r2[3].metric(
        "🏆 가장 많이 말한 사람",
        str(top_row["참여자"]),
        f"메시지 {int(top_row['메시지수']):,}개 ({top_row['비율']}%)",
        delta_color="off",
        delta_arrow="off",
        border=True,
    )

    # --- 참여자별 카드 ---
    st.subheader("👥 참여자별 통계")
    medals = ["🥇", "🥈", "🥉"]
    for start in range(0, len(ranked), 3):
        cols = st.columns(3)
        for offset, col in enumerate(cols):
            idx = start + offset
            if idx >= len(ranked):
                break
            row = ranked.iloc[idx]
            rank_label = medals[idx] if idx < 3 else f"{idx + 1}위"
            with col:
                with st.container(border=True):
                    st.markdown(
                        f"<span style='background:{USER_COLORS[row['참여자']]};color:#1f2937;"
                        f"padding:3px 14px;border-radius:14px;font-weight:700;font-size:1.05rem'>"
                        f"{rank_label} {row['참여자']}</span>",
                        unsafe_allow_html=True,
                    )
                    st.metric(
                        "메시지 수",
                        f"{int(row['메시지수']):,}개",
                        f"전체의 {row['비율']}%",
                        delta_color="off",
                        delta_arrow="off",
                    )
                    st.progress(min(float(row["비율"]) / 100, 1.0))
                    m1, m2 = st.columns(2)
                    m1.metric("총 글자 수", f"{int(row['총글자수']):,}자")
                    m2.metric("평균 길이", f"{row['평균길이']:.1f}자")

    # --- 차트 ---
    st.subheader("📊 참여자 비교")
    ch1, ch2 = st.columns([3, 2])
    with ch1:
        with st.container(border=True):
            st.markdown("**💬 메시지 개수**")
            fig_count = px.bar(
                ranked,
                x="참여자",
                y="메시지수",
                color="참여자",
                text="메시지수",
                color_discrete_map=USER_COLORS,
                custom_data=["비율"],
            )
            fig_count.update_traces(
                texttemplate="%{y:,}",
                hovertemplate="<b>%{x}</b><br>메시지 %{y:,}개 (%{customdata[0]}%)<extra></extra>",
            )
            st.plotly_chart(style_chart(fig_count, "메시지 수", height=340), width="stretch")
    with ch2:
        with st.container(border=True):
            st.markdown("**🍩 메시지 비율**")
            fig_share = px.pie(
                ranked,
                names="참여자",
                values="메시지수",
                hole=0.55,
                color="참여자",
                color_discrete_map=USER_COLORS,
            )
            fig_share.update_traces(
                textinfo="percent",
                sort=False,
                hovertemplate="<b>%{label}</b><br>메시지 %{value:,}개 (%{percent})<extra></extra>",
            )
            fig_share.update_layout(
                template="plotly_white",
                height=340,
                margin=dict(l=10, r=10, t=10, b=10),
                legend=dict(orientation="h", y=-0.05),
                font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
            )
            st.plotly_chart(fig_share, width="stretch")

    ch3, ch4 = st.columns(2)
    with ch3:
        with st.container(border=True):
            st.markdown("**🔤 총 글자 수**")
            by_total = stats.sort_values("총글자수", ascending=False)
            fig_total = px.bar(
                by_total,
                x="참여자",
                y="총글자수",
                color="참여자",
                text="총글자수",
                color_discrete_map=USER_COLORS,
            )
            fig_total.update_traces(
                texttemplate="%{y:,}",
                hovertemplate="<b>%{x}</b><br>총 %{y:,}자<extra></extra>",
            )
            st.plotly_chart(style_chart(fig_total, "글자 수", height=320), width="stretch")
    with ch4:
        with st.container(border=True):
            st.markdown("**📏 평균 메시지 길이**")
            by_avg = stats.sort_values("평균길이", ascending=False)
            fig_avg = px.bar(
                by_avg,
                x="참여자",
                y="평균길이",
                color="참여자",
                text="평균길이",
                color_discrete_map=USER_COLORS,
            )
            fig_avg.update_traces(
                texttemplate="%{y:.1f}",
                hovertemplate="<b>%{x}</b><br>평균 %{y:.1f}자<extra></extra>",
            )
            st.plotly_chart(style_chart(fig_avg, "평균 글자 수", height=320), width="stretch")

    # --- 가장 긴 메시지 ---
    st.subheader("🏆 가장 긴 메시지")
    longest = stats_df.loc[stats_df["Length"].idxmax()]
    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        c1.metric("보낸 사람", longest["User"])
        c2.metric("글자 수", f"{int(longest['Length']):,}자")
        c3.metric("보낸 시각", str(longest["Date"]))
        st.text_area("메시지 내용", longest["Message"], height=160, disabled=True)

    # --- 원본 데이터 ---
    with st.expander("🗂️ 데이터 미리보기 (처음 10개 행)"):
        st.dataframe(df.head(10), width="stretch")
    with st.expander("📋 참여자별 통계 표"):
        st.dataframe(
            ranked.rename(columns={"비율": "메시지 비율(%)", "평균길이": "평균 길이(자)"}),
            hide_index=True,
            width="stretch",
        )


with tab_words:
    # ---------------------------------------------------------------------------
    # 자주 쓰는 단어 분석
    # ---------------------------------------------------------------------------

    # --- 한글 폰트 경로 설정 (워드클라우드용) ---
    if platform.system() == "Windows":
        FONT_CANDIDATES = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "malgun.ttf"]
    elif platform.system() == "Darwin":  # Mac
        FONT_CANDIDATES = [
            Path("/System/Library/Fonts/Supplemental/AppleGothic.ttf"),
            Path("/Library/Fonts/AppleGothic.ttf"),
            Path("/System/Library/Fonts/AppleGothic.ttf"),
        ]
    else:  # Linux 등
        FONT_CANDIDATES = [
            Path("/usr/share/fonts/truetype/nanum/NanumGothic.ttf"),
            Path("/usr/share/fonts/nanum/NanumGothic.ttf"),
        ]
    FONT_PATH = next((str(p) for p in FONT_CANDIDATES if p.exists()), None)

    # --- 분석 제외 규칙 ---
    URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
    # 시스템 메시지: "사진", "사진 8장", "이모티콘", "동영상", "보이스톡 해제" 등 (메시지 전체가 일치할 때만)
    SYSTEM_RE = re.compile(
        r"^\s*(?:"
        r"(?:사진|동영상|이모티콘|파일|음성메시지|지도|연락처)(?:\s*\d+\s*(?:장|개))?"
        r"|(?:보이스톡|페이스톡)(?:\s*(?:해제|취소|종료|거절|부재중|[\d:\s]+))?"
        r"|삭제된 메시지입니다\.?"
        r")\s*$"
    )
    NUMERIC_RE = re.compile(r"^[\d\s:.,]+$")  # 숫자만 있는 메시지 (통화 시간 등)
    WORD_RE = re.compile(r"[가-힣A-Za-z]{2,}")  # 한글·영문 2글자 이상 (1글자 단어, 자음/모음, 숫자 제외)


    def clean_message(text: str) -> str:
        """시스템·숫자 메시지는 빈 문자열로, 나머지는 URL을 제거해서 돌려준다."""
        if SYSTEM_RE.match(text) or NUMERIC_RE.match(text):
            return ""
        return URL_RE.sub(" ", text).strip()


    def extract_words(text: str) -> list[str]:
        return [w.lower() for w in WORD_RE.findall(text)]


    word_df = stats_df[["User", "Message"]].copy()
    word_df["Clean"] = word_df["Message"].map(clean_message)
    word_df["Words"] = word_df["Clean"].map(extract_words)

    total_counter = Counter(w for words in word_df["Words"] for w in words)
    user_counters = {
        user: Counter(w for words in group["Words"] for w in words)
        for user, group in word_df.groupby("User")
    }

    st.caption(
        "제외: 1글자 단어, 사진·이모티콘·동영상·보이스톡 등 시스템 메시지, URL, 숫자만 있는 메시지. "
        "형태소 분석 없이 띄어쓰기 기준으로 나누므로 '밥을', '밥은'처럼 조사가 붙은 단어는 서로 다른 단어로 집계됩니다."
    )

    if not total_counter:
        st.info("분석할 수 있는 단어가 없습니다.")
    else:
        # 1) 전체 TOP 20
        st.subheader("🏅 가장 많이 쓴 단어 TOP 20")
        top20 = pd.DataFrame(total_counter.most_common(20), columns=["단어", "횟수"])
        fig_top20 = px.bar(
            top20,
            x="횟수",
            y="단어",
            orientation="h",
            text="횟수",
            color="횟수",
            color_continuous_scale="Blues",
        )
        fig_top20.update_traces(
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{x:,}회<extra></extra>",
        )
        fig_top20.update_yaxes(autorange="reversed", title=None)
        fig_top20.update_xaxes(title="사용 횟수", gridcolor="#eeeeee")
        fig_top20.update_layout(
            template="plotly_white",
            height=max(380, 28 * len(top20) + 80),
            coloraxis_showscale=False,
            margin=dict(l=10, r=30, t=30, b=10),
            font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
        )
        st.plotly_chart(fig_top20, width="stretch")

        # 2) 참여자별 TOP 10
        st.subheader("👤 참여자별 가장 많이 쓴 단어 TOP 10")
        user_list = sorted(user_counters, key=lambda u: -sum(user_counters[u].values()))
        for i in range(0, len(user_list), 3):
            cols = st.columns(3)
            for col, user in zip(cols, user_list[i : i + 3]):
                top10 = pd.DataFrame(user_counters[user].most_common(10), columns=["단어", "횟수"])
                with col:
                    if top10.empty:
                        st.markdown(f"**{user}**")
                        st.caption("분석할 단어가 없습니다.")
                        continue
                    fig_user = px.bar(top10, x="횟수", y="단어", orientation="h", text="횟수")
                    fig_user.update_traces(
                        marker_color=PALETTE[user_list.index(user) % len(PALETTE)],
                        textposition="outside",
                        cliponaxis=False,
                        hovertemplate="<b>%{y}</b><br>%{x:,}회<extra></extra>",
                    )
                    fig_user.update_yaxes(autorange="reversed", title=None)
                    fig_user.update_xaxes(title=None, gridcolor="#eeeeee")
                    fig_user.update_layout(
                        template="plotly_white",
                        title=dict(text=f"<b>{user}</b>", x=0.02, font=dict(size=16)),
                        height=380,
                        margin=dict(l=10, r=30, t=50, b=10),
                        font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=13),
                    )
                    st.plotly_chart(fig_user, width="stretch")

        # 3) 워드클라우드
        st.subheader("☁️ 워드클라우드")
        if FONT_PATH is None:
            st.warning(
                "한글 폰트를 찾지 못해 워드클라우드를 만들 수 없습니다. "
                "Windows는 malgun.ttf, Mac은 AppleGothic이 필요합니다."
            )
        else:
            wc = WordCloud(
                font_path=FONT_PATH,
                width=1000,
                height=500,
                background_color="white",
                colormap="tab10",
                max_words=100,
                prefer_horizontal=0.9,
            ).generate_from_frequencies(dict(total_counter))
            st.image(wc.to_array(), width="stretch")

    # 4) ㅋ / ㅎ 포함 메시지 횟수 비교
    st.subheader("😂 웃음 표현 비교")


    def laugh_analysis(char: str, color: str, key: str):
        """char(ㅋ 또는 ㅎ)가 포함된 메시지 횟수를 참여자별, 길이별로 비교한다."""
        run_re = re.compile(f"{char}+")
        runs = word_df["Clean"].map(lambda t: max((len(r) for r in run_re.findall(t)), default=0))
        has = word_df.assign(Run=runs)
        has = has[has["Run"] > 0].copy()

        st.markdown(f"##### '{char}' 포함 메시지: 총 {len(has):,}개")
        if has.empty:
            st.caption(f"'{char}'가 포함된 메시지가 없습니다.")
            return

        # 가장 길게 이어 쓴 횟수 기준으로 구간화 (ㅋ / ㅋㅋ / ㅋㅋㅋ / ㅋㅋㅋㅋ 이상)
        labels = [char, char * 2, char * 3, char * 4 + " 이상"]
        has["유형"] = has["Run"].map(lambda n: labels[min(n, 4) - 1])

        totals = word_df.groupby("User").size()
        by_user = has.groupby("User").size().reindex(totals.index, fill_value=0).rename("메시지수").reset_index()
        by_user = by_user.rename(columns={"User": "참여자"})
        by_user["비율"] = (by_user["메시지수"] / totals.values * 100).round(1)
        by_user = by_user.sort_values("메시지수", ascending=False)

        left, right = st.columns(2)
        with left:
            fig1 = px.bar(by_user, x="참여자", y="메시지수", text="메시지수", custom_data=["비율"])
            fig1.update_traces(
                marker_color=color,
                textposition="outside",
                cliponaxis=False,
                hovertemplate=f"<b>%{{x}}</b><br>'{char}' 포함 %{{y:,}}개 (본인 메시지의 %{{customdata[0]}}%)<extra></extra>",
            )
            fig1.update_layout(
                template="plotly_white",
                title=dict(text=f"참여자별 '{char}' 포함 메시지 수", x=0.02, font=dict(size=15)),
                height=380,
                margin=dict(l=10, r=10, t=50, b=10),
                xaxis_title=None,
                yaxis_title="메시지 수",
                font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
                bargap=0.3,
            )
            fig1.update_yaxes(gridcolor="#eeeeee")
            st.plotly_chart(fig1, width="stretch", key=f"laugh_user_{key}")

        with right:
            by_type = has.groupby(["User", "유형"]).size().reset_index(name="메시지수").rename(columns={"User": "참여자"})
            fig2 = px.bar(
                by_type,
                x="참여자",
                y="메시지수",
                color="유형",
                barmode="stack",
                category_orders={"유형": labels, "참여자": by_user["참여자"].tolist()},
                color_discrete_sequence=px.colors.sequential.Sunset_r if char == "ㅋ" else px.colors.sequential.Teal,
            )
            fig2.update_traces(hovertemplate="<b>%{x}</b><br>%{fullData.name}: %{y:,}개<extra></extra>")
            fig2.update_layout(
                template="plotly_white",
                title=dict(text=f"'{char}' 연속 길이별 비교", x=0.02, font=dict(size=15)),
                height=380,
                margin=dict(l=10, r=10, t=50, b=10),
                xaxis_title=None,
                yaxis_title="메시지 수",
                legend_title_text="길이",
                font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
                bargap=0.3,
            )
            fig2.update_yaxes(gridcolor="#eeeeee")
            st.plotly_chart(fig2, width="stretch", key=f"laugh_type_{key}")


    laugh_analysis("ㅋ", "#FFA15A", "k")
    laugh_analysis("ㅎ", "#19D3F3", "h")


with tab_reply:
    # ---------------------------------------------------------------------------
    # 답장 속도 분석
    # ---------------------------------------------------------------------------

    NEW_CONVERSATION_SEC = 6 * 3600  # 이 이상 공백이면 새로운 대화 시작으로 보고 제외
    IGNORED_SEC = 1 * 3600  # 이 이상 답장이 늦으면 '읽씹'으로 집계


    def format_duration(seconds: float) -> str:
        """초를 '1시간 5분', '3분 20초', '45초' 같은 한글 표기로 바꾼다."""
        seconds = int(round(seconds))
        if seconds < 60:
            return f"{seconds}초"
        minutes, sec = divmod(seconds, 60)
        if minutes < 60:
            return f"{minutes}분 {sec}초" if sec else f"{minutes}분"
        hours, minutes = divmod(minutes, 60)
        return f"{hours}시간 {minutes}분" if minutes else f"{hours}시간"


    reply_src = df.dropna(subset=["User"]).copy()
    reply_src["User"] = reply_src["User"].astype(str)
    reply_src["Message"] = reply_src["Message"].fillna("").astype(str)
    reply_src["Date"] = pd.to_datetime(reply_src["Date"], errors="coerce")
    reply_src = reply_src.dropna(subset=["Date"]).sort_values("Date", kind="stable").reset_index(drop=True)

    reply_src["PrevUser"] = reply_src["User"].shift()
    reply_src["PrevDate"] = reply_src["Date"].shift()

    # 직전 메시지와 보낸 사람이 바뀐 메시지만 '답장'으로 본다. (같은 사람의 연속 메시지는 제외)
    is_turn_change = reply_src["PrevUser"].notna() & (reply_src["User"] != reply_src["PrevUser"])
    same_user_count = int((reply_src["PrevUser"].notna() & ~is_turn_change).sum())

    candidates = reply_src[is_turn_change].copy()
    candidates["Gap"] = (candidates["Date"] - candidates["PrevDate"]).dt.total_seconds()

    # 6시간 이상 공백 뒤의 메시지는 새로운 대화의 시작으로 보고 제외
    new_conv_mask = candidates["Gap"] >= NEW_CONVERSATION_SEC
    new_conv_count = int(new_conv_mask.sum())
    replies = candidates[~new_conv_mask].copy()

    st.caption(
        f"같은 사람이 연속으로 보낸 메시지 {same_user_count:,}개와 "
        f"6시간 이상 공백 뒤 새로 시작된 대화 {new_conv_count:,}건은 제외했습니다. "
        f"답장 {len(replies):,}건을 분석했습니다. "
        "답장 시간은 '직전에 다른 사람이 보낸 메시지'부터 '내 첫 메시지'까지의 간격입니다."
    )

    if replies.empty:
        st.info("분석할 수 있는 답장이 없습니다. (메시지 보낸 사람이 바뀌는 구간이 필요합니다.)")
    else:
        reply_stats = (
            replies.groupby("User")["Gap"]
            .agg(평균="mean", 중앙값="median", 횟수="size")
            .reset_index()
            .rename(columns={"User": "참여자"})
        )
        ignored_counts = replies[replies["Gap"] >= IGNORED_SEC].groupby("User").size()
        reply_stats["읽씹"] = reply_stats["참여자"].map(ignored_counts).fillna(0).astype(int)
        reply_stats = reply_stats.sort_values("평균").reset_index(drop=True)

        # --- 내 답장 속도 ---
        reply_users = sorted(
            reply_stats["참여자"], key=lambda u: -int(stats_df[stats_df["User"] == u].shape[0])
        )
        me = st.selectbox("나는 누구인가요?", reply_users, key="reply_me")
        my_replies = replies[replies["User"] == me]

        if my_replies.empty:
            st.info(f"{me} 님의 답장 기록이 없습니다.")
        else:
            my_ignored = int((my_replies["Gap"] >= IGNORED_SEC).sum())
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("⏱️ 평균 답장 시간", format_duration(my_replies["Gap"].mean()))
            k2.metric("📍 중앙값", format_duration(my_replies["Gap"].median()))
            k3.metric("💬 답장 횟수", f"{len(my_replies):,}회")
            k4.metric("👀 읽씹 (1시간 이상)", f"{my_ignored:,}회")

        # --- 참여자별 평균 답장 속도 비교 ---
        st.subheader("🏃 참여자별 평균 답장 속도")
        fig_reply = go.Figure()
        fig_reply.add_bar(
            name="평균",
            x=reply_stats["참여자"],
            y=reply_stats["평균"] / 60,
            text=[format_duration(v) for v in reply_stats["평균"]],
            marker_color=["#EF553B" if u == me else "#636EFA" for u in reply_stats["참여자"]],
            customdata=reply_stats[["횟수"]],
            hovertemplate="<b>%{x}</b><br>평균 %{text}<br>답장 %{customdata[0]}회<extra></extra>",
        )
        fig_reply.add_bar(
            name="중앙값",
            x=reply_stats["참여자"],
            y=reply_stats["중앙값"] / 60,
            text=[format_duration(v) for v in reply_stats["중앙값"]],
            marker_color="#B8C4E0",
            hovertemplate="<b>%{x}</b><br>중앙값 %{text}<extra></extra>",
        )
        fig_reply.update_traces(textposition="outside", cliponaxis=False)
        fig_reply.update_layout(
            template="plotly_white",
            barmode="group",
            height=400,
            bargap=0.3,
            margin=dict(l=10, r=10, t=30, b=10),
            yaxis_title="답장 시간 (분)",
            legend=dict(orientation="h", y=1.1, x=1, xanchor="right"),
            font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
        )
        fig_reply.update_yaxes(gridcolor="#eeeeee")
        st.plotly_chart(fig_reply, width="stretch")
        st.caption("평균은 오래 걸린 몇 번의 답장에 크게 흔들리므로 중앙값도 함께 표시합니다. 빨간 막대는 선택한 '나'입니다.")

        # --- 가장 빠른 답장 TOP 5 ---
        st.subheader("🚀 가장 빠른 답장 TOP 5")
        fastest = replies.sort_values("Gap", kind="stable").head(5)
        fast_table = pd.DataFrame(
            {
                "순위": range(1, len(fastest) + 1),
                "답장한 사람": fastest["User"].values,
                "상대방": fastest["PrevUser"].values,
                "걸린 시간": [f"{int(g)}초" if g > 0 else "0초 (같은 분 안)" for g in fastest["Gap"]],
                "답장 메시지": [m if len(m) <= 40 else m[:40] + "…" for m in fastest["Message"]],
                "시각": fastest["Date"].dt.strftime("%Y-%m-%d %H:%M").values,
            }
        )
        st.dataframe(fast_table, hide_index=True, width="stretch")
        st.caption(
            "카카오톡 내보내기는 시각이 '분' 단위까지만 기록되어 있어서, 같은 분에 답장하면 0초로 표시되고 "
            "그 안에서는 순위를 가릴 수 없습니다. (같은 시간이면 대화에서 먼저 나온 순서)"
        )

        # --- 읽씹 카운트 ---
        st.subheader("👀 1시간 이상 답장하지 않은 횟수 (읽씹)")
        ignored_df = reply_stats.sort_values("읽씹", ascending=False)
        fig_ignored = px.bar(ignored_df, x="참여자", y="읽씹", text="읽씹")
        fig_ignored.update_traces(
            marker_color=["#EF553B" if u == me else "#FFA15A" for u in ignored_df["참여자"]],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{x}</b><br>1시간 이상 늦은 답장 %{y}회<extra></extra>",
        )
        fig_ignored.update_layout(
            template="plotly_white",
            height=360,
            bargap=0.3,
            margin=dict(l=10, r=10, t=30, b=10),
            xaxis_title=None,
            yaxis_title="횟수",
            font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
        )
        fig_ignored.update_yaxes(gridcolor="#eeeeee", dtick=1 if ignored_df["읽씹"].max() < 10 else None)
        st.plotly_chart(fig_ignored, width="stretch")
        st.caption(
            "상대방 메시지가 온 뒤 1시간 이상 6시간 미만 지나서 답장한 횟수입니다. "
            "6시간 이상 공백은 새로운 대화로 보아 포함하지 않으며, 끝내 답장하지 않은 경우는 알 수 없어 세지 않습니다."
        )

        with st.expander("참여자별 답장 통계 표"):
            table = reply_stats.copy()
            table["평균"] = table["평균"].map(format_duration)
            table["중앙값"] = table["중앙값"].map(format_duration)
            st.dataframe(
                table.rename(columns={"횟수": "답장 횟수", "읽씹": "읽씹(1시간+)"}),
                hide_index=True,
                width="stretch",
            )


with tab_time:
    # ---------------------------------------------------------------------------
    # 시간대별 분석
    # ---------------------------------------------------------------------------

    time_df = df.copy()
    time_df["Date"] = pd.to_datetime(time_df["Date"], errors="coerce")
    invalid_dates = int(time_df["Date"].isna().sum())
    time_df = time_df.dropna(subset=["Date"])

    if invalid_dates:
        st.warning(f"날짜를 해석할 수 없는 메시지 {invalid_dates:,}개는 시간대별 분석에서 제외했습니다.")

    if time_df.empty:
        st.info("분석할 수 있는 날짜 데이터가 없습니다.")
        st.stop()

    time_df["Hour"] = time_df["Date"].dt.hour
    time_df["Weekday"] = time_df["Date"].dt.day_of_week  # 월=0 ... 일=6
    time_df["Month"] = time_df["Date"].dt.to_period("M").dt.to_timestamp()

    WEEKDAY_NAMES = ["월", "화", "수", "목", "금", "토", "일"]
    BASE_COLOR = "#B8C4E0"
    HIGHLIGHT_COLOR = "#EF553B"

    hour_counts = (
        time_df["Hour"].value_counts().reindex(range(24), fill_value=0).rename_axis("시간").reset_index(name="메시지수")
    )
    weekday_counts = (
        time_df["Weekday"].value_counts().reindex(range(7), fill_value=0).rename_axis("요일번호").reset_index(name="메시지수")
    )
    weekday_counts["요일"] = weekday_counts["요일번호"].map(lambda i: WEEKDAY_NAMES[i])

    peak_hour = int(hour_counts.loc[hour_counts["메시지수"].idxmax(), "시간"])
    peak_hour_cnt = int(hour_counts["메시지수"].max())
    peak_weekday = weekday_counts.loc[weekday_counts["메시지수"].idxmax(), "요일"]
    peak_weekday_cnt = int(weekday_counts["메시지수"].max())

    m1, m2 = st.columns(2)
    m1.metric("🔥 가장 활발한 시간대", f"{peak_hour}시 ~ {peak_hour + 1}시", f"메시지 {peak_hour_cnt:,}개", delta_color="off")
    m2.metric("🔥 가장 활발한 요일", f"{peak_weekday}요일", f"메시지 {peak_weekday_cnt:,}개", delta_color="off")


    def style_time_chart(fig, x_title: str, height: int = 360):
        fig.update_layout(
            template="plotly_white",
            height=height,
            showlegend=False,
            margin=dict(l=10, r=10, t=30, b=10),
            xaxis_title=x_title,
            yaxis_title="메시지 수",
            font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif", size=14),
            hovermode="x unified",
        )
        fig.update_yaxes(gridcolor="#eeeeee")
        return fig


    # 1) 시간대별 메시지 분포
    st.subheader("🕐 시간대별 메시지 분포")
    hour_counts["색"] = [HIGHLIGHT_COLOR if h == peak_hour else BASE_COLOR for h in hour_counts["시간"]]
    fig_hour = px.bar(hour_counts, x="시간", y="메시지수")
    fig_hour.update_traces(
        marker_color=hour_counts["색"],
        hovertemplate="<b>%{x}시</b><br>메시지 %{y:,}개<extra></extra>",
    )
    fig_hour.update_xaxes(tickmode="linear", dtick=1, ticksuffix="시", range=[-0.6, 23.6])
    fig_hour.update_layout(bargap=0.2)
    st.plotly_chart(style_time_chart(fig_hour, "시간대"), width="stretch")

    # 2) 요일별 메시지 분포
    st.subheader("📅 요일별 메시지 분포")
    weekday_counts["색"] = [HIGHLIGHT_COLOR if w == peak_weekday else BASE_COLOR for w in weekday_counts["요일"]]
    fig_weekday = px.bar(weekday_counts, x="요일", y="메시지수", text="메시지수")
    fig_weekday.update_traces(
        marker_color=weekday_counts["색"],
        texttemplate="%{y:,}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="<b>%{x}요일</b><br>메시지 %{y:,}개<extra></extra>",
    )
    fig_weekday.update_xaxes(categoryorder="array", categoryarray=WEEKDAY_NAMES)
    fig_weekday.update_layout(bargap=0.3)
    st.plotly_chart(style_time_chart(fig_weekday, "요일"), width="stretch")

    # 3) 월별 메시지 추이
    st.subheader("📈 월별 메시지 추이")
    month_counts = time_df.groupby("Month").size().reset_index(name="메시지수")
    month_counts["월"] = month_counts["Month"].dt.strftime("%Y-%m")
    fig_month = px.line(month_counts, x="월", y="메시지수", markers=True)
    fig_month.update_traces(
        line=dict(color="#636EFA", width=3),
        marker=dict(size=10),
        hovertemplate="<b>%{x}</b><br>메시지 %{y:,}개<extra></extra>",
    )
    fig_month.update_xaxes(type="category")
    st.plotly_chart(style_time_chart(fig_month, "월"), width="stretch")
    if len(month_counts) < 2:
        st.caption("ℹ️ 대화 기간이 한 달 이내라 추이 선은 한 점으로만 표시됩니다.")
