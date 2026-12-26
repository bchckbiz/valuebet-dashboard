import streamlit as st
import pandas as pd
import numpy as np
import urllib.request
import urllib.parse
import json
from io import StringIO
from zoneinfo import ZoneInfo
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --- KONFIGURACJA STRONY ---
st.set_page_config(page_title="ValueBet Bot Dashboard", page_icon="📈", layout="wide")

# --- KONFIGURACJA SUPABASE I FALLBACKU GITHUB ---
DEFAULT_SUPABASE_URL = "https://jfkxdumtrxxddxicotmo.supabase.co"
SUPABASE_URL = str(st.secrets.get("supabase_url", DEFAULT_SUPABASE_URL)).strip().rstrip("/")
SUPABASE_ANON_KEY = str(st.secrets.get("supabase_anon_key", "")).strip()

REPO_OWNER = "bchckbiz"
PLAYERS_REPO_NAME = "valuebet-players"
PLAYERS_REPO_BRANCH = "main"
PL_TZ = ZoneInfo("Europe/Warsaw")

# --- DEFINICJE SPORTÓW I RYNKÓW (SKALOWALNE POD PIŁKĘ, NHL, NBA) ---
SPORT_CONFIG = {
    "football": {
        "label": "⚽ Piłka nożna",
        "short": "Piłka nożna",
        "icon": "⚽",
        "markets": ["1X2", "TOTAL_GOALS", "BTTS", "SPREAD", "CORNERS", "CARDS"],
        "subtitle": (
            "Silnik piłkarski (**Dixon-Coles + xG + Time Decay + Negative Binomial**): "
            "5 topowych lig Europy, 6 rynków meczowych oraz moduł *Player Props* na potwierdzonych składach."
        ),
        "players_header": "🎯 Prognozy Zawodników — Piłka Nożna (Faule & Celne Strzały)",
        "xmins_label": "xMins",
        "ref_factor_label": "Wsp. sędziego",
    },
    "nhl": {
        "label": "🏒 Hokej (NHL)",
        "short": "NHL",
        "icon": "🏒",
        "markets": ["MONEYLINE", "TOTAL_GOALS", "SPREAD"],
        "subtitle": (
            "Silnik hokejowy (**Dixon-Coles 60 min + korekta OT/SO + MoneyPuck xG & GSAx/60 + Back-to-Back**): "
            "Moneyline, Totals, Puck Line ±1.5 oraz *Shots on Goal* (Negative Binomial) w trybie Shadow."
        ),
        "players_header": "🎯 Prognozy Zawodników — NHL (Shots on Goal • SOG)",
        "xmins_label": "Śr. TOI (min)",
        "ref_factor_label": "Wsp. strz. rywala",
    },
    "nba": {
        "label": "🏀 Koszykówka (NBA)",
        "short": "NBA",
        "icon": "🏀",
        "markets": ["MONEYLINE", "SPREAD", "TOTAL_POINTS"],
        "subtitle": (
            "Moduł koszykarski (**Rozkład Normalny • Pace / OffRtg / DefRtg + Usage Rate**): "
            "w przygotowaniu pod handicapy, sumy punktów i *Player Props* (PTS/REB/AST/3PM)."
        ),
        "players_header": "🎯 Prognozy Zawodników — NBA (PTS / REB / AST / 3PM)",
        "xmins_label": "xMins",
        "ref_factor_label": "Wsp. tempa",
    },
    "all": {
        "label": "🌐 Wszystkie sporty",
        "short": "Wszystkie sporty",
        "icon": "🌐",
        "markets": ["1X2", "MONEYLINE", "TOTAL_GOALS", "TOTAL_POINTS", "BTTS", "SPREAD", "CORNERS", "CARDS"],
        "subtitle": (
            "Zbiorczy widok platformy analitycznej **ValueBet (v3.0 • Multi-Sport SQL)** — "
            "łączne wyniki, krzywa kapitału i porównanie efektywności wszystkich obsługiwanych dyscyplin."
        ),
        "players_header": "🎯 Prognozy Statystyk Zawodników (Wszystkie Sporty)",
        "xmins_label": "xMins / TOI",
        "ref_factor_label": "Wsp. meczu",
    },
}

SPORT_OPTIONS = ["football", "nhl", "nba", "all"]

MARKET_LABELS = {
    "1X2": "1X2",
    "MONEYLINE": "Moneyline (OT/SO)",
    "TOTAL_GOALS": "Gole (O/U)",
    "TOTAL_POINTS": "Suma punktów (O/U)",
    "BTTS": "BTTS (Obie strzelą)",
    "SPREAD": "Handicapy / Puck Line",
    "CORNERS": "Rzuty rożne",
    "CARDS": "Kartki drużynowe",
}


# --- WARSTWA POBIERANIA DANYCH Z SUPABASE (REST API / IPv4) ---
def _supabase_fetch_all(endpoint: str, query_params: dict = None, page_size: int = 1000) -> list:
    """
    Pobiera wszystkie rekordy z tabeli lub widoku Supabase (z automatyczną paginacją
    powyżej limitu 1000 wierszy PostgREST). Korzysta wyłącznie ze stdlib urllib.
    """
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        return []

    base_url = f"{SUPABASE_URL}/rest/v1/{endpoint}"
    qs = urllib.parse.urlencode(query_params or {})
    full_url = f"{base_url}?{qs}" if qs else base_url

    all_rows = []
    offset = 0
    while True:
        headers = {
            "apikey": SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
            "Accept": "application/json",
            "Range": f"{offset}-{offset + page_size - 1}",
        }
        req = urllib.request.Request(full_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            chunk = json.loads(resp.read().decode("utf-8"))
        if not isinstance(chunk, list) or not chunk:
            break
        all_rows.extend(chunk)
        if len(chunk) < page_size:
            break
        offset += page_size
    return all_rows


@st.cache_data(ttl=900)
def load_predictions_from_supabase() -> pd.DataFrame:
    if not SUPABASE_ANON_KEY:
        return pd.DataFrame()
    try:
        rows = _supabase_fetch_all(
            "v_dashboard_predictions",
            {"select": "*", "order": "round_date.desc,kickoff_at.asc"},
        )
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows)
        if "sport" not in df.columns:
            df["sport"] = "football"
        df["sport"] = df["sport"].fillna("football").astype(str).str.strip().str.lower()
        return df
    except Exception as e:
        st.error(f"Błąd połączenia z Supabase (v_dashboard_predictions): {e}")
        return pd.DataFrame()


@st.cache_data(ttl=900)
def load_players_and_impact() -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """
    Pobiera `player_predictions` i `squad_impact` ze wszystkich sportów z Supabase.
    W razie pustych tabel w Supabase robi bezpieczny fallback do GitHuba (dla piłki).
    """
    df_players = pd.DataFrame()
    df_impact = pd.DataFrame()
    source_label = "Supabase"

    if SUPABASE_ANON_KEY:
        try:
            p_rows = _supabase_fetch_all("player_predictions", {"select": "*", "order": "match_date.desc"})
            if p_rows:
                df_players = pd.DataFrame(p_rows)
        except Exception:
            pass
        try:
            i_rows = _supabase_fetch_all("squad_impact", {"select": "*"})
            if i_rows:
                df_impact = pd.DataFrame(i_rows)
        except Exception:
            pass

    if df_players.empty or df_impact.empty:
        gh_headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/vnd.github.v3+json",
        }
        gh_token = st.secrets.get("players_github_token") or st.secrets.get("github_token")
        if gh_token:
            gh_headers["Authorization"] = f"token {gh_token}"

        if df_players.empty:
            try:
                api_url = f"https://api.github.com/repos/{REPO_OWNER}/{PLAYERS_REPO_NAME}/contents/?ref={PLAYERS_REPO_BRANCH}"
                req = urllib.request.Request(api_url, headers=gh_headers)
                with urllib.request.urlopen(req, timeout=10) as resp:
                    files = json.loads(resp.read().decode("utf-8"))
                player_files = sorted([
                    f["name"] for f in files
                    if f.get("type") == "file"
                    and f["name"].startswith("prognozy_zawodnicy_")
                    and f["name"].endswith(".csv")
                ])
                p_list = []
                for fname in player_files:
                    raw_url = f"https://raw.githubusercontent.com/{REPO_OWNER}/{PLAYERS_REPO_NAME}/{PLAYERS_REPO_BRANCH}/{fname}"
                    try:
                        req_csv = urllib.request.Request(raw_url, headers=gh_headers)
                        with urllib.request.urlopen(req_csv, timeout=10) as resp_csv:
                            txt = resp_csv.read().decode("utf-8")
                            if len(txt.strip()) > 5:
                                p_list.append(pd.read_csv(StringIO(txt), sep=";", decimal=","))
                    except Exception:
                        pass
                if p_list:
                    df_players = pd.concat(p_list, ignore_index=True)
                    df_players["sport"] = "football"
                    source_label = "GitHub (fallback)"
            except Exception:
                pass

        if df_impact.empty:
            try:
                imp_url = f"https://raw.githubusercontent.com/{REPO_OWNER}/{PLAYERS_REPO_NAME}/{PLAYERS_REPO_BRANCH}/data/team_squad_impact.csv"
                req_imp = urllib.request.Request(imp_url, headers=gh_headers)
                with urllib.request.urlopen(req_imp, timeout=10) as resp_imp:
                    txt = resp_imp.read().decode("utf-8")
                    if len(txt.strip()) > 5:
                        df_impact = pd.read_csv(StringIO(txt), sep=";", decimal=",")
                        df_impact["sport"] = "football"
                        source_label = "GitHub (fallback)"
            except Exception:
                pass

    if not df_players.empty:
        if "sport" not in df_players.columns:
            df_players["sport"] = "football"
        df_players["sport"] = df_players["sport"].fillna("football").astype(str).str.strip().str.lower()

    if not df_impact.empty:
        if "sport" not in df_impact.columns:
            df_impact["sport"] = "football"
        df_impact["sport"] = df_impact["sport"].fillna("football").astype(str).str.strip().str.lower()

    return df_players, df_impact, source_label


# --- FUNKCJE FORMATOWANIA I WYKRESÓW ---
def format_sport_badge(sport_code: str) -> str:
    s = str(sport_code or "football").strip().lower()
    cfg = SPORT_CONFIG.get(s)
    return cfg["label"] if cfg else s.upper()


def format_kickoff_pl(kickoff_val, round_date_val=None) -> str:
    if pd.notna(kickoff_val) and str(kickoff_val).strip() != "":
        txt = str(kickoff_val).strip()
        # Jeśli data jest już sformatowana po polsku (np. z fallbacku CSV '11.12.2026 21:00')
        if len(txt) == 16 and txt[2] == "." and txt[5] == ".":
            return txt
        try:
            dt = pd.to_datetime(txt, utc=True)
            if pd.notna(dt):
                return dt.tz_convert(PL_TZ).strftime("%d.%m.%Y %H:%M")
        except Exception:
            pass
    return str(round_date_val) if pd.notna(round_date_val) else "-"


def format_score(row) -> str:
    hs, as_ = row.get("home_score"), row.get("away_score")
    if pd.notna(hs) and pd.notna(as_):
        try:
            return f"{int(float(hs))}:{int(float(as_))}"
        except Exception:
            return "-"
    return "-"


def format_settlement_badge(val: str) -> str:
    s = str(val or "").strip().upper()
    if "WYGRANA" in s:
        return "✅ WYGRANA"
    if "PRZEGRANA" in s:
        return "❌ PRZEGRANA"
    if "ZWROT" in s:
        return "↩️ ZWROT"
    return str(val or "Oczekuje")


def build_market_comparison_chart(df_settled_priced: pd.DataFrame, market_order: list):
    df_m = df_settled_priced.copy()
    present_markets = [m for m in market_order if m in df_m["market"].unique()]
    extra_markets = [m for m in sorted(df_m["market"].dropna().unique().tolist()) if m not in present_markets]
    ordered_markets = present_markets + extra_markets

    rows = []
    for m in ordered_markets:
        sub = df_m[df_m["market"] == m]
        n = len(sub)
        wins = int((sub["settlement"] == "WYGRANA").sum())
        decided = int(sub["settlement"].isin(["WYGRANA", "PRZEGRANA"]).sum())
        wr = (wins / decided * 100.0) if decided > 0 else 0.0
        zysk_netto = float(sub["profit_netto"].sum())
        zysk_brutto = float(sub["profit_brutto"].sum())
        clv_valid = sub["clv"].dropna()
        avg_clv = float(clv_valid.mean() * 100.0) if not clv_valid.empty else 0.0

        rows.append({
            "Rynek": MARKET_LABELS.get(m, m),
            "Liczba": n,
            "Skutecznosc": wr,
            "Zysk_Netto": zysk_netto,
            "Zysk_Brutto": zysk_brutto,
            "Avg_CLV": avg_clv,
            "CLV_N": len(clv_valid),
        })

    summary_df = pd.DataFrame(rows)

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Zysk Netto 12% wg Rynku (j)", "Średnie CLV wg Rynku (%)"),
        horizontal_spacing=0.12,
    )

    colors_zysk = ["#27ae60" if v >= 0 else "#e74c3c" for v in summary_df["Zysk_Netto"]]
    colors_clv = ["#2980b9" if v >= 0 else "#e67e22" for v in summary_df["Avg_CLV"]]

    fig.add_trace(
        go.Bar(
            x=summary_df["Rynek"],
            y=summary_df["Zysk_Netto"],
            marker_color=colors_zysk,
            text=[f"{v:+.2f} j" for v in summary_df["Zysk_Netto"]],
            textposition="outside",
            customdata=np.stack([summary_df["Liczba"], summary_df["Skutecznosc"], summary_df["Zysk_Brutto"]], axis=-1),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Zysk Netto (12%): %{y:+.2f} j<br>"
                "Zysk Brutto: %{customdata[2]:+.2f} j<br>"
                "Skuteczność: %{customdata[1]:.1f}% (n=%{customdata[0]})<extra></extra>"
            ),
            showlegend=False,
        ),
        row=1, col=1,
    )

    fig.add_trace(
        go.Bar(
            x=summary_df["Rynek"],
            y=summary_df["Avg_CLV"],
            marker_color=colors_clv,
            text=[f"{v:+.2f}%" if cn > 0 else "b/d" for v, cn in zip(summary_df["Avg_CLV"], summary_df["CLV_N"])],
            textposition="outside",
            customdata=np.stack([summary_df["CLV_N"], summary_df["Skutecznosc"]], axis=-1),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Średnie CLV: %{y:+.2f}% (n=%{customdata[0]})<br>"
                "Skuteczność rynku: %{customdata[1]:.1f}%<extra></extra>"
            ),
            showlegend=False,
        ),
        row=1, col=2,
    )

    fig.add_hline(y=0, line_width=1, line_dash="dash", line_color="gray", row=1, col=1)
    fig.add_hline(y=0, line_width=1, line_dash="dash", line_color="gray", row=1, col=2)

    max_z = max(summary_df["Zysk_Netto"].max(), 0.5)
    min_z = min(summary_df["Zysk_Netto"].min(), 0.0)
    pad_z = max((max_z - min_z) * 0.22, 0.5)
    fig.update_yaxes(title_text="Zysk Netto (j)", range=[min_z - pad_z if min_z < 0 else 0, max_z + pad_z], row=1, col=1)

    max_c = max(summary_df["Avg_CLV"].max(), 1.0)
    min_c = min(summary_df["Avg_CLV"].min(), 0.0)
    pad_c = max((max_c - min_c) * 0.22, 1.0)
    fig.update_yaxes(title_text="Średnie CLV (%)", range=[min_c - pad_c if min_c < 0 else 0, max_c + pad_c], row=1, col=2)

    fig.update_layout(height=400, margin=dict(t=50, b=30, l=40, r=20))
    return fig


def render_predictions_tab(
    df_subset: pd.DataFrame,
    label_prefix: str,
    selected_sport: str,
    engine_mode_label: str,
    market_order: list,
    is_shadow_tab: bool = False,
):
    if df_subset.empty:
        if selected_sport == "nhl" and not is_shadow_tab:
            st.info(
                "🏒 **NHL działa obecnie w trybie kalibracyjnym Shadow.** "
                "Przejdź do zakładki **👻 Tryb Shadow & Nowe Rynki** (mecze) lub **🏃 Statystyki Zawodników & Kontuzje** (Shots on Goal), "
                "aby zobaczyć bieżące typy hokejowe."
            )
        elif selected_sport == "nba":
            st.info(
                "🏀 **Moduł NBA jest w przygotowaniu.** "
                "Gdy uruchomimy silnik Pace/OffRtg/DefRtg oraz redystrybucję Usage Rate, typy NBA pojawią się automatycznie w tym widoku."
            )
        else:
            st.info(f"Brak typów dla widoku „{label_prefix}” przy wybranych filtrach sportu, rynków i progu EV.")
        return

    df_sub = df_subset.copy()

    # W zakładce Shadow przełącznik: zakłady z kursem rynkowym vs rynki kalibracyjne Fair Odds
    if is_shadow_tab:
        shadow_view = st.radio(
            "Zakres danych Shadow",
            options=[
                "Wszystkie typy Shadow (z kursem + kalibracja Fair Odds)",
                "Tylko typy z kursem bukmacherskim",
                "Tylko kalibracja Fair Odds (bez kursu bukmacherskiego)",
            ],
            horizontal=True,
            key=f"shadow_view_radio_{selected_sport}",
        )
        if shadow_view.startswith("Tylko typy z kursem"):
            df_sub = df_sub[df_sub["bookie_odds"].notna() & (df_sub["bookie_odds"] > 1.0)]
        elif shadow_view.startswith("Tylko kalibracja"):
            df_sub = df_sub[df_sub["bookie_odds"].isna() | (df_sub["bookie_odds"] <= 1.0)]

        if df_sub.empty:
            st.info("Brak rekordów dla wybranego podwidoku Shadow.")
            return

    df_settled = df_sub[df_sub["settlement"].isin(["WYGRANA", "PRZEGRANA", "ZWROT"])].copy()
    df_decided = df_settled[df_settled["settlement"].isin(["WYGRANA", "PRZEGRANA"])].copy()
    df_settled_priced = df_settled[df_settled["bookie_odds"].notna() & (df_settled["bookie_odds"] > 1.0)].copy()

    # --- KPI ---
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric(label="Łącznie Typów", value=len(df_sub))
    with col2:
        wins = int((df_decided["settlement"] == "WYGRANA").sum())
        decided_cnt = len(df_decided)
        wr = (wins / decided_cnt * 100.0) if decided_cnt > 0 else 0.0
        pushes = int((df_settled["settlement"] == "ZWROT").sum())
        delta_txt = f"{wins}/{decided_cnt} rozl." + (f" ({pushes} zwr.)" if pushes > 0 else "")
        st.metric(label="Skuteczność", value=f"{wr:.1f}%", delta=delta_txt)
    with col3:
        zysk_netto = float(df_settled_priced["profit_netto"].sum()) if not df_settled_priced.empty else 0.0
        total_stake = float(df_settled_priced["stake"].fillna(1.0).sum()) if (not df_settled_priced.empty and "stake" in df_settled_priced.columns) else float(len(df_settled_priced))
        yield_netto = (zysk_netto / total_stake * 100.0) if total_stake > 0 else 0.0
        st.metric(label="Zysk Netto (12%)", value=f"{zysk_netto:+.2f} j", delta=f"Yield {yield_netto:+.1f}%")
    with col4:
        valid_odds = df_sub[df_sub["bookie_odds"].notna() & (df_sub["bookie_odds"] > 1.0)]["bookie_odds"]
        avg_odds = float(valid_odds.mean()) if not valid_odds.empty else 0.0
        st.metric(label="Średni Kurs", value=f"{avg_odds:.2f}" if avg_odds > 0 else "Fair Only")
    with col5:
        clv_s = df_sub["clv"].dropna()
        if not clv_s.empty:
            st.metric(label="Średnie CLV", value=f"{clv_s.mean() * 100:+.2f}%", delta=f"n={len(clv_s)}")
        else:
            st.metric(label="Średnie CLV", value="Brak danych")

    st.markdown("---")

    # --- WYKRESY ---
    if not df_settled_priced.empty:
        if selected_sport == "football":
            if engine_mode_label.startswith("Tylko v2.6"):
                st.success("🚀 **Filtr: Tylko silnik v2.6** — stawkowanie 0.25 Kelly, filtr Pinnacle No-Vig i parametry kalibrowane per liga.")
            elif engine_mode_label.startswith("Tylko v2.5"):
                st.success("🚀 **Filtr: Silnik v2.5–v2.6** — wyniki wielorynkowego silnika zapisującego bezpośrednio do Supabase.")
            elif engine_mode_label.startswith("Silnik z xG"):
                st.success("🚀 **Filtr: Silnik z xG (v2.4–v2.6)** — kolejki oparte na danych xG, Time Decay i filtrze EV >= 5%.")
            else:
                st.info(
                    "ℹ️ **Pełne archiwum piłkarskie (v1.0–v2.6):** Kolejki przed `2026-12-04` pochodzą ze starszych wersji bez xG. "
                    "W panelu bocznym możesz odfiltrować generację **v2.4–v2.6** oraz konkretne rynki."
                )

        zysk_kol = (
            df_settled_priced.groupby("round_date")[["profit_brutto", "profit_netto"]]
            .sum()
            .reset_index()
            .sort_values("round_date")
        )
        zysk_kol["cum_netto"] = zysk_kol["profit_netto"].cumsum()

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Krzywa Kapitału (Netto 12%)")
            fig_eq = px.line(
                zysk_kol,
                x="round_date",
                y="cum_netto",
                markers=True,
                title="Skumulowany Zysk (j)",
                labels={"round_date": "Data / Kolejka", "cum_netto": "Zysk (j)"},
            )
            fig_eq.update_traces(line_color="#27ae60")
            st.plotly_chart(fig_eq, use_container_width=True)

        with c2:
            if selected_sport == "all" and df_settled_priced["sport"].nunique() > 1:
                st.subheader("Zysk z podziałem na Sporty")
                zysk_sport = df_settled_priced.groupby("sport")["profit_netto"].sum().reset_index()
                zysk_sport["Sport"] = zysk_sport["sport"].apply(format_sport_badge)
                fig_grp = px.bar(
                    zysk_sport,
                    x="Sport",
                    y="profit_netto",
                    color="Sport",
                    title="Profit Netto na Dyscyplinę (j)",
                    labels={"Sport": "Sport", "profit_netto": "Zysk Netto (j)"},
                    text_auto=".2f",
                )
                st.plotly_chart(fig_grp, use_container_width=True)
            else:
                st.subheader("Zysk z podziałem na Ligi")
                zysk_liga = df_settled_priced.groupby("league")["profit_netto"].sum().reset_index()
                fig_liga = px.bar(
                    zysk_liga,
                    x="league",
                    y="profit_netto",
                    color="league",
                    title="Profit Netto na Ligę (j)",
                    labels={"league": "Liga", "profit_netto": "Zysk Netto (j)"},
                    text_auto=".2f",
                )
                st.plotly_chart(fig_liga, use_container_width=True)

        st.subheader("📊 Porównanie Rynków: Zysk Netto (12%) vs Średnie CLV")
        fig_markets = build_market_comparison_chart(df_settled_priced, market_order)
        st.plotly_chart(fig_markets, use_container_width=True)

    elif is_shadow_tab and not df_decided.empty:
        st.subheader("📐 Kalibracja Modelu Fair Odds (Skuteczność rzeczywista vs Średnia szansa modelu)")
        cal_rows = []
        for m, grp in df_decided.groupby("market"):
            actual_wr = (grp["settlement"] == "WYGRANA").mean() * 100.0
            exp_wr = grp["model_prob"].dropna().mean() * 100.0
            cal_rows.append({
                "Rynek": MARKET_LABELS.get(m, m),
                "Rozliczone": len(grp),
                "Trafione (%)": f"{actual_wr:.1f}%",
                "Śr. szansa modelu (%)": f"{exp_wr:.1f}%",
                "Odchylenie (pp)": f"{actual_wr - exp_wr:+.1f} pp",
            })
        st.dataframe(pd.DataFrame(cal_rows), use_container_width=True, hide_index=True)
    else:
        st.info("Brak rozliczonych typów z kursem do wygenerowania wykresów — pojawią się po rozliczeniu najbliższych spotkań.")

    st.markdown("---")

    # --- TABELA 1: OCZEKUJĄCE ---
    st.subheader("🗓️ Typy Oczekujące (Nadchodzące Mecze)")
    df_pending = df_sub[df_sub["settlement"] == "Oczekuje"].copy()

    if not df_pending.empty:
        df_pending = df_pending.sort_values(by=["kickoff_at", "league", "market"], ascending=[True, True, True])
        p_cols = {}
        if selected_sport == "all":
            p_cols["Sport"] = df_pending["sport"].apply(format_sport_badge)
        p_cols.update({
            "Data meczu (PL)": [format_kickoff_pl(k, r) for k, r in zip(df_pending["kickoff_at"], df_pending["round_date"])],
            "Liga": df_pending["league"],
            "Spotkanie": df_pending["match_name"],
            "Rynek": df_pending["market"].map(lambda m: MARKET_LABELS.get(m, m)),
            "Nasz Typ": df_pending["selection"],
            "Kurs": df_pending["bookie_odds"].apply(lambda v: f"{v:.2f}" if pd.notna(v) and v > 1.0 else "Fair"),
            "Fair Kurs": df_pending["fair_odds"].apply(lambda v: f"{v:.2f}" if pd.notna(v) else "-"),
            "Bukmacher": df_pending["bookie_name"].fillna("-"),
            "Szansa": df_pending["model_prob"].apply(lambda v: f"{v * 100:.1f}%" if pd.notna(v) else "-"),
            "Value (EV)": df_pending.apply(
                lambda r: f"+{r['ev'] * 100:.2f}%" if (pd.notna(r["bookie_odds"]) and r["bookie_odds"] > 1.0 and pd.notna(r["ev"])) else "Kalibracja",
                axis=1,
            ),
            "Stawka": df_pending["stake"].fillna(1.0).apply(lambda v: f"{v:.2f} j") if "stake" in df_pending.columns else "1.00 j",
            "Wersja": df_pending["model_version"],
        })
        st.dataframe(pd.DataFrame(p_cols), use_container_width=True, hide_index=True)
    else:
        st.info("Brak oczekujących typów spełniających wybrane filtry.")

    st.markdown("---")

    # --- TABELA 2: ARCHIWUM ROZLICZONYCH ---
    st.subheader("📜 Archiwum Rozliczonych Typów")
    st.caption("Pełny rejestr rozliczonych predykcji bezpośrednio z PostgreSQL (sortowanie od najnowszych).")

    if not df_settled.empty:
        df_hist = df_settled.sort_values(by=["round_date", "kickoff_at"], ascending=[False, False]).copy()
        h_cols = {}
        if selected_sport == "all":
            h_cols["Sport"] = df_hist["sport"].apply(format_sport_badge)
        h_cols.update({
            "Data (PL)": [format_kickoff_pl(k, r) for k, r in zip(df_hist["kickoff_at"], df_hist["round_date"])],
            "Liga": df_hist["league"],
            "Spotkanie": df_hist["match_name"],
            "Wynik": df_hist.apply(format_score, axis=1),
            "Rynek": df_hist["market"].map(lambda m: MARKET_LABELS.get(m, m)),
            "Nasz Typ": df_hist["selection"],
            "Kurs": df_hist["bookie_odds"].apply(lambda v: f"{v:.2f}" if pd.notna(v) and v > 1.0 else "Fair"),
            "Bukmacher": df_hist["bookie_name"].fillna("-"),
            "Value (EV)": df_hist.apply(
                lambda r: f"+{r['ev'] * 100:.2f}%" if (pd.notna(r["bookie_odds"]) and r["bookie_odds"] > 1.0 and pd.notna(r["ev"])) else "-",
                axis=1,
            ),
            "CLV": df_hist["clv"].apply(lambda v: f"{v * 100:+.2f}%" if pd.notna(v) else "-"),
            "Rozliczenie": df_hist["settlement"].apply(format_settlement_badge),
            "Stawka": df_hist["stake"].fillna(1.0).apply(lambda v: f"{v:.2f} j") if "stake" in df_hist.columns else "1.00 j",
            "Bilans (12%)": df_hist["profit_netto"].apply(lambda v: f"{v:+.2f} j" if pd.notna(v) else "-"),
            "Wersja": df_hist["model_version"],
        })
        st.dataframe(pd.DataFrame(h_cols), use_container_width=True, hide_index=True)
    else:
        st.info("Brak rozliczonych typów historycznych spełniających wybrane filtry.")


def render_players_and_injuries_tab(
    df_players: pd.DataFrame,
    df_impact: pd.DataFrame,
    source_label: str,
    selected_sport: str,
):
    cfg = SPORT_CONFIG[selected_sport]
    st.caption(
        f"Moduł Player Props & Symbiozy Kadrowej — **{cfg['label']}** (źródło: **{source_label}**): "
        "wyceny statystyk zawodników oraz raport kontuzji korygujący parametry λ w głównym silniku meczowym."
    )

    p_df = df_players.copy()
    if not p_df.empty and selected_sport != "all":
        p_df = p_df[p_df["sport"] == selected_sport].copy()

    i_df = df_impact.copy()
    if not i_df.empty and selected_sport != "all":
        i_df = i_df[i_df["sport"] == selected_sport].copy()

    # Normalizacja nazw kolumn (obsługuje zarówno schemat SQL z Supabase, jak i CSV z GitHuba)
    if not p_df.empty and "player_name" in p_df.columns:
        p_df = p_df.rename(columns={
            "match_date": "Data_Meczu",
            "league": "Liga",
            "match_name": "Mecz",
            "team": "Druzyna",
            "player_name": "Zawodnik",
            "position": "Pozycja",
            "xmins": "xMins",
            "market": "Rynek",
            "expected_value_stat": "Oczekiwana_Wartosc",
            "model_prob": "Szansa_Modelu",
            "fair_odds": "Fair_Kurs",
            "bookie_name": "Bukmacher",
            "actual_stat": "Rzeczywisty_Wynik",
            "status": "Status",
            "settlement": "Rozliczenie",
        })

    if not i_df.empty and "lambda_att_mult" in i_df.columns:
        i_df = i_df.rename(columns={
            "updated_date": "data_aktualizacji",
            "league": "liga",
            "team": "druzyna",
            "missing_players": "brakujacy_kluczowi",
            "attack_loss_pct": "strata_ofensywna_pct",
            "defense_loss_pct": "strata_defensywna_pct",
            "lambda_att_mult": "korekta_lambda_att",
            "lambda_def_leak_mult": "korekta_lambda_def_rywala",
        })

    p_total = len(p_df)
    p_settled = p_df[p_df["Status"] == "Rozegrany"].copy() if (not p_df.empty and "Status" in p_df.columns) else pd.DataFrame()
    p_wins = int(p_settled["Rozliczenie"].astype(str).str.contains("WYGRANA", case=False).sum()) if not p_settled.empty else 0
    p_losses = int(p_settled["Rozliczenie"].astype(str).str.contains("PRZEGRANA", case=False).sum()) if not p_settled.empty else 0
    p_graded = p_wins + p_losses
    p_wr = (p_wins / p_graded * 100.0) if p_graded > 0 else 0.0

    weakened_teams = 0
    if not i_df.empty and "korekta_lambda_att" in i_df.columns:
        att_s = pd.to_numeric(i_df["korekta_lambda_att"], errors="coerce").fillna(1.0)
        def_s = pd.to_numeric(i_df["korekta_lambda_def_rywala"], errors="coerce").fillna(1.0)
        weakened_teams = int(((att_s < 1.0) | (def_s > 1.0)).sum())

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.metric(label="Prognozy Zawodników", value=p_total)
    with k2:
        st.metric(label="Skuteczność Player Props", value=f"{p_wr:.1f}%", delta=f"{p_wins}/{p_graded} rozl.")
    with k3:
        p_pending = int((p_df["Status"] == "Oczekuje").sum()) if (not p_df.empty and "Status" in p_df.columns) else 0
        st.metric(label="Oczekujące na mecz", value=p_pending)
    with k4:
        st.metric(label="Drużyny z korektą kontuzji", value=weakened_teams, delta=f"z {len(i_df)} monitorowanych")

    st.markdown("---")

    st.subheader(cfg["players_header"])
    if not p_df.empty:
        cols_map = {}
        if selected_sport == "all":
            cols_map["sport"] = "Sport"
        cols_map.update({
            "Data_Meczu": "Data meczu (PL)",
            "Liga": "Liga",
            "Mecz": "Spotkanie",
            "Druzyna": "Drużyna",
            "Zawodnik": "Zawodnik",
            "Pozycja": "Poz.",
            "xMins": cfg["xmins_label"],
            "Rynek": "Rynek",
            "Oczekiwana_Wartosc": "Projekcja",
            "Szansa_Modelu": "Szansa",
            "Fair_Kurs": "Fair Kurs",
            "Bukmacher": "Źródło kursu",
            "Rzeczywisty_Wynik": "Wynik",
            "Rozliczenie": "Status",
        })
        avail = [c for c in cols_map if c in p_df.columns]
        df_view = p_df[avail].copy()
        if "sport" in df_view.columns:
            df_view["sport"] = df_view["sport"].apply(format_sport_badge)
        if "Data_Meczu" in df_view.columns:
            df_view["Data_Meczu"] = df_view["Data_Meczu"].apply(lambda v: format_kickoff_pl(v))
        if "Szansa_Modelu" in df_view.columns:
            df_view["Szansa_Modelu"] = pd.to_numeric(df_view["Szansa_Modelu"], errors="coerce").apply(
                lambda x: f"{x * 100:.1f}%" if pd.notna(x) else "-"
            )
        if "Rozliczenie" in df_view.columns:
            df_view["Rozliczenie"] = df_view["Rozliczenie"].apply(format_settlement_badge)
        df_view.columns = [cols_map[c] for c in avail]
        st.dataframe(df_view, use_container_width=True, hide_index=True)
    else:
        if selected_sport == "nba":
            st.info("🏀 Prognozy zawodników NBA pojawią się po uruchomieniu modułu NBA.")
        else:
            st.info(f"Brak jeszcze zapisanych prognoz zawodników dla: {cfg['short']}.")

    st.markdown("---")

    st.subheader(f"🩺 Raport Osłabień Kadrowych i Korekt λ ({cfg['short']})")
    if not i_df.empty:
        i_df["strata_ofensywna_pct"] = pd.to_numeric(i_df["strata_ofensywna_pct"], errors="coerce").fillna(0.0)
        i_df["strata_defensywna_pct"] = pd.to_numeric(i_df["strata_defensywna_pct"], errors="coerce").fillna(0.0)
        i_df["korekta_lambda_att"] = pd.to_numeric(i_df["korekta_lambda_att"], errors="coerce").fillna(1.0)
        i_df["korekta_lambda_def_rywala"] = pd.to_numeric(i_df["korekta_lambda_def_rywala"], errors="coerce").fillna(1.0)

        col_f1, col_f2 = st.columns([1, 2])
        with col_f1:
            only_weakened = st.checkbox(
                "Pokaż tylko drużyny z aktywną korektą kontuzji",
                value=True,
                key=f"only_weakened_{selected_sport}",
            )
        with col_f2:
            ligi_avail = ["Wszystkie"] + sorted(i_df["liga"].dropna().unique().tolist())
            selected_liga = st.selectbox(
                "Filtruj ligę",
                options=ligi_avail,
                index=0,
                key=f"impact_liga_{selected_sport}",
            )

        if only_weakened:
            i_df = i_df[(i_df["korekta_lambda_att"] < 1.0) | (i_df["korekta_lambda_def_rywala"] > 1.0)]
        if selected_liga != "Wszystkie":
            i_df = i_df[i_df["liga"] == selected_liga]

        i_df = i_df.sort_values(by=["strata_ofensywna_pct", "strata_defensywna_pct"], ascending=False)
        if not i_df.empty:
            imp_cols = {}
            if selected_sport == "all":
                imp_cols["Sport"] = i_df["sport"].apply(format_sport_badge)
            imp_cols.update({
                "Aktualizacja": i_df["data_aktualizacji"],
                "Liga": i_df["liga"],
                "Drużyna": i_df["druzyna"],
                "Brakujący kluczowi gracze": i_df["brakujacy_kluczowi"],
                "Strata ataku (%)": i_df["strata_ofensywna_pct"].apply(lambda v: f"{v:.1f}%"),
                "Strata obrony (%)": i_df["strata_defensywna_pct"].apply(lambda v: f"{v:.1f}%"),
                "Korekta λ Ataku": i_df["korekta_lambda_att"].apply(lambda v: f"×{v:.3f}"),
                "Korekta λ Obrony Rywala": i_df["korekta_lambda_def_rywala"].apply(lambda v: f"×{v:.3f}"),
            })
            st.dataframe(pd.DataFrame(imp_cols), use_container_width=True, hide_index=True)
        else:
            st.success("Brak istotnych osłabień kadrowych spełniających wybrane filtry.")
    else:
        st.info(f"Brak danych w raporcie `squad_impact` dla: {cfg['short']}.")


# =====================================================================
# ŁADOWANIE DANYCH Z SUPABASE (RAZ DLA WSZYSTKICH SPORTÓW — CACHE 15 MIN)
# =====================================================================
df_all = load_predictions_from_supabase()
df_players_all, df_impact_all, players_src = load_players_and_impact()


# =====================================================================
# PANEL BOCZNY: NAWIGACJA PO SPORTACH I FILTRY KONTEKSTOWE
# =====================================================================
st.sidebar.header("🏟️ Wybierz Dyscyplinę")

selected_sport = st.sidebar.radio(
    "Aktywny widok sportowy",
    options=SPORT_OPTIONS,
    index=0,
    format_func=lambda s: SPORT_CONFIG[s]["label"],
    label_visibility="collapsed",
)

sport_cfg = SPORT_CONFIG[selected_sport]
st.sidebar.markdown("---")
st.sidebar.header("⚙️ Filtry Analityczne")

# Filtr wersji silnika dopasowany do wybranego sportu
if selected_sport == "football":
    engine_filter = st.sidebar.radio(
        "Wersja silnika modelu",
        options=[
            "Wszystkie kolejki (v1.0–v2.6)",
            "Silnik z xG (v2.4–v2.6, od 2026-12-04)",
            "Tylko v2.5–v2.6 (Multi-Market SQL)",
            "Tylko v2.6 (Kelly + Pinnacle Guard)",
        ],
        index=0,
        key="engine_filter_football",
        help="Przełącza widok między pełnym archiwum piłkarskim a nowszymi generacjami modelu.",
    )
elif selected_sport == "all":
    engine_filter = st.sidebar.radio(
        "Zakres wersji modeli",
        options=[
            "Wszystkie generacje (pełne archiwum)",
            "Tylko aktualne silniki (v2.4+, nhl-v1.0, nba-v1.0)",
        ],
        index=0,
        key="engine_filter_all",
    )
elif selected_sport == "nhl":
    engine_filter = "nhl-v1.2"
    st.sidebar.caption("Silnik: **nhl-v1.2** (Dixon-Coles 60m + OT/SO + MoneyPuck xG/GSAx + B2B)")
else:
    engine_filter = "nba-v1.0"
    st.sidebar.caption("Silnik: **nba-v1.0** (Planowany: Pace / OffRtg / DefRtg + Usage Rate)")

# Rynki dopasowane wyłącznie do wybranego sportu (nie zaśmiecają widoku)
sport_markets = sport_cfg["markets"]
selected_markets = st.sidebar.multiselect(
    "Rynki do analizy",
    options=sport_markets,
    default=sport_markets,
    format_func=lambda m: MARKET_LABELS.get(m, m),
    key=f"markets_{selected_sport}",
    help="Lista rynków automatycznie dopasowuje się do wybranej dyscypliny.",
)

min_ev_pct = st.sidebar.slider(
    "Minimalny próg EV (%) — zakłady z kursem",
    min_value=0.0,
    max_value=20.0,
    value=5.0 if selected_sport == "football" else 3.0,
    step=0.5,
    key=f"min_ev_{selected_sport}",
    help="Filtruje zakłady posiadające kurs bukmacherski według minimalnej przewagi EV.",
)
min_ev = min_ev_pct / 100.0

st.sidebar.markdown("---")
if not df_all.empty:
    counts_by_sport = df_all["sport"].value_counts().to_dict()
    sport_summary = " • ".join(
        f"{SPORT_CONFIG[s]['icon']} {counts_by_sport.get(s, 0)}"
        for s in ["football", "nhl", "nba"]
        if counts_by_sport.get(s, 0) > 0
    )
    st.sidebar.success(f"SQL Supabase: {len(df_all)} typów ({sport_summary})")
elif not SUPABASE_ANON_KEY:
    st.sidebar.error("Brak klucza `supabase_anon_key` w Streamlit Secrets.")
st.sidebar.caption("Odczyt z PostgreSQL (Supabase, klucz anon, cache 15 min).")


# =====================================================================
# NAGŁÓWEK GŁÓWNY I OPIS PROJEKTU
# =====================================================================
st.title(f"📈 ValueBet Bot — {sport_cfg['label']}")
st.markdown(sport_cfg["subtitle"])

with st.expander("ℹ️ O projekcie: Misja, Metodologia i Plan Rozwoju", expanded=False):
    col_m1, col_m2, col_m3 = st.columns(3)

    with col_m1:
        st.markdown("### 🎯 Nasza Misja")
        st.markdown(
            "Koniec z „typowaniem na czuja” i kasowaniem przegranych kuponów. "
            "Budujemy wielosportowy, w pełni jawny system oparty na danych, w którym każda predykcja trafia do "
            "bazy PostgreSQL przed pierwszym gwizdkiem. Jakość modeli weryfikujemy przez **Yield (netto 12%)** "
            "oraz **CLV (Closing Line Value)**."
        )

    with col_m2:
        st.markdown("### ⚙️ Architektura Silników")
        st.markdown(
            "- **Piłka nożna (v2.5):** Dixon-Coles + xG + Time Decay (1X2, Gole, BTTS, Handicapy) oraz Negative Binomial (Rożne, Kartki, Player Props).\n"
            "- **Hokej NHL (v1.0 Shadow):** Dixon-Coles 60 min + korekta OT/SO + MoneyPuck xG/GSAx + zmęczenie Back-to-Back + *Shots on Goal*.\n"
            "- **NBA (W przygotowaniu):** Rozkład Normalny (Pace, OffRtg/DefRtg) + redystrybucja Usage Rate po kontuzjach."
        )

    with col_m3:
        st.markdown("### 🗺️ Plan Rozwoju")
        st.markdown(
            "- **Etap 1 (Gotowe):** Piłka nożna (Anglia, Hiszpania, Włochy) + live dashboard z CLV.\n"
            "- **Etap 2 (Gotowe / W kalibracji):** Relacyjna baza **PostgreSQL (Supabase)**, nowe rynki piłkarskie, **Player Props** oraz start modułu **NHL Shadow**.\n"
            "- **Etap 3 (Wkrótce):** Przeniesienie harmonogramu na serwer Oracle, start **NBA Shadow** i strefa subskrybentów."
        )

    st.caption(
        "⚠️ *Nota: Projekt ma charakter analityczno-badawczy i nie stanowi porady inwestycyjnej. "
        "Zakłady bukmacherskie wiążą się z ryzykiem utraty kapitału — graj odpowiedzialnie (18+).*"
    )

st.markdown("---")


# =====================================================================
# ZAKŁADKI GŁÓWNE (DANE IZOLOWANE WG WYBRANEGO SPORTU)
# =====================================================================
tab1, tab2, tab3 = st.tabs([
    "🏆 Typy Aktywne",
    "👻 Tryb Shadow & Nowe Rynki",
    "🏃 Statystyki Zawodników & Kontuzje",
])

if not df_all.empty:
    df_work = df_all.copy()
    for num_col in ["model_prob", "fair_odds", "bookie_odds", "ev", "stake", "clv", "profit_brutto", "profit_netto"]:
        if num_col in df_work.columns:
            df_work[num_col] = pd.to_numeric(df_work[num_col], errors="coerce")

    df_work["is_shadow"] = df_work["is_shadow"].fillna(False).astype(bool)

    # 1. Izolacja po wybranym sporcie
    if selected_sport != "all":
        df_filtered = df_work[df_work["sport"] == selected_sport].copy()
    else:
        df_filtered = df_work.copy()

    # 2. Filtr wersji silnika
    if selected_sport == "football":
        if engine_filter.startswith("Tylko v2.6"):
            df_filtered = df_filtered[df_filtered["model_version"].astype(str).str.startswith("v2.6")].copy()
        elif engine_filter.startswith("Tylko v2.5"):
            df_filtered = df_filtered[df_filtered["model_version"].astype(str).str.startswith(("v2.5", "v2.6"))].copy()
        elif engine_filter.startswith("Silnik z xG"):
            df_filtered = df_filtered[df_filtered["model_version"].astype(str).str.startswith(("v2.4", "v2.5", "v2.6"))].copy()
    elif selected_sport == "all":
        if engine_filter.startswith("Tylko aktualne"):
            df_filtered = df_filtered[df_filtered["model_version"] != "v1.0-v2.3"].copy()

    # 3. Filtr wybranych rynków
    if selected_markets:
        df_filtered = df_filtered[df_filtered["market"].isin(selected_markets)].copy()

    # 4. Filtr EV (dotyczy wyłącznie zakładów z kursem bukmacherskim)
    has_odds = df_filtered["bookie_odds"].notna() & (df_filtered["bookie_odds"] > 1.0)
    ev_ok = df_filtered["ev"].fillna(0.0) >= min_ev

    df_aktywne = df_filtered[(~df_filtered["is_shadow"]) & has_odds & ev_ok].copy()
    df_shadow = df_filtered[df_filtered["is_shadow"] & ((~has_odds) | ev_ok)].copy()

    with tab1:
        render_predictions_tab(
            df_aktywne,
            f"Typy Aktywne ({sport_cfg['short']})",
            selected_sport,
            engine_filter,
            sport_markets,
            is_shadow_tab=False,
        )

    with tab2:
        st.caption(
            f"Strefa testowa i kalibracji dla: **{sport_cfg['label']}** — "
            "nowe rynki i dyscypliny weryfikowane przed promocją na kanał główny."
        )
        render_predictions_tab(
            df_shadow,
            f"Tryb Shadow ({sport_cfg['short']})",
            selected_sport,
            engine_filter,
            sport_markets,
            is_shadow_tab=True,
        )
else:
    msg = (
        "Dodaj `supabase_url` i `supabase_anon_key` w **Streamlit Cloud → Settings → Secrets**, "
        "aby połączyć dashboard z Twoją bazą PostgreSQL."
        if not SUPABASE_ANON_KEY
        else "Brak danych w widoku `v_dashboard_predictions` w Supabase."
    )
    with tab1:
        st.warning(msg)
    with tab2:
        st.warning(msg)

with tab3:
    render_players_and_injuries_tab(df_players_all, df_impact_all, players_src, selected_sport)
