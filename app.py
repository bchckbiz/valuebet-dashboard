import streamlit as st
import pandas as pd
import urllib.request
from io import StringIO
import plotly.express as px

# --- KONFIGURACJA STRONY ---
st.set_page_config(page_title="ValueBet Bot Dashboard", page_icon="📈", layout="wide")
st.title("📈 ValueBet Bot - Analityka & Typy (v2.4)")

# --- PANEL BOCZNY (FILTRY) ---
st.sidebar.header("⚙️ Filtry Analityczne")
min_ev_pct = st.sidebar.slider(
    "Minimalny próg EV (%)",
    min_value=0.0,
    max_value=20.0,
    value=5.0,
    step=0.5,
    help="Filtruje wszystkie wykresy, statystyki i tabele typów według minimalnej przewagi EV."
)
min_ev = min_ev_pct / 100.0

st.sidebar.markdown("---")
st.sidebar.caption("Dane pobierane automatycznie z repozytorium GitHub (odświeżanie co 1h).")

# --- POBIERANIE DANYCH Z GITHUBA ---
@st.cache_data(ttl=3600)
def load_data(urls):
    df_list = []
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            if "github_token" in st.secrets:
                req.add_header("Authorization", f"token {st.secrets['github_token']}")
            response = urllib.request.urlopen(req)
            csv_data = response.read().decode('utf-8')
            df = pd.read_csv(StringIO(csv_data), sep=';', decimal=',')
            data_kol = url.split('_')[-1].replace('.csv', '')
            df['Kolejka'] = data_kol
            df_list.append(df)
        except Exception as e:
            st.warning(f"Nie udało się pobrać pliku: {url.split('/')[-1]} ({e})")
            
    if df_list:
        return pd.concat(df_list, ignore_index=True)
    return pd.DataFrame()

GITHUB_URLS = [
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-09-18.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-09.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-16.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-23.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-30.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-11-06.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-11-20.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-11-27.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-12-04.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-12-11.csv"
]

df_all = load_data(GITHUB_URLS)

# --- FUNKCJE POMOCNICZE ---
def get_kurs(row):
    klucz = 'Kurs_' + str(row['Zalecany_Typ']).replace(' ', '')
    if klucz in row.index and pd.notna(row[klucz]):
        try:
            return float(row[klucz])
        except Exception:
            return 0.0
    return 0.0

def render_dashboard_tab(df_subset, label_prefix):
    if df_subset.empty:
        st.info(f"Brak typów dla widoku '{label_prefix}' przy wybranym progu EV >= {min_ev_pct:.1f}%.")
        return

    df_sub = df_subset.copy()

    # Obliczanie zysków/strat
    df_sub['Zysk_Netto_12%'] = df_sub.apply(
        lambda row: (get_kurs(row) * 0.88 - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA'
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )
    df_sub['Zysk_Brutto'] = df_sub.apply(
        lambda row: (get_kurs(row) - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA'
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )

    # Tylko rozliczone mecze do statystyk zysku i krzywej kapitału
    df_settled = df_sub[df_sub['Rozliczenie_Kuponu'].isin(['✅ WYGRANA', '❌ PRZEGRANA'])].copy()
    
    # --- KARTY ZE WSKAŹNIKAMI (KPI) ---
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric(label="Łącznie Typów", value=len(df_sub))
    with col2:
        trafione = len(df_settled[df_settled['Rozliczenie_Kuponu'] == '✅ WYGRANA'])
        rozliczone = len(df_settled)
        skutecznosc = (trafione / rozliczone * 100) if rozliczone > 0 else 0.0
        st.metric(label="Skuteczność", value=f"{skutecznosc:.1f}%", delta=f"{trafione}/{rozliczone} rozl.")
    with col3:
        zysk_netto = df_settled['Zysk_Netto_12%'].sum()
        yield_netto = (zysk_netto / rozliczone * 100) if rozliczone > 0 else 0.0
        st.metric(label="Zysk Netto (12%)", value=f"{zysk_netto:+.2f} j", delta=f"Yield {yield_netto:+.1f}%")
    with col4:
        sredni_kurs = df_sub.apply(get_kurs, axis=1).mean()
        st.metric(label="Średni Kurs", value=f"{sredni_kurs:.2f}")
    with col5:
        if 'CLV' in df_sub.columns:
            clv_series = pd.to_numeric(df_sub['CLV'], errors='coerce').dropna()
            if not clv_series.empty:
                avg_clv = clv_series.mean() * 100
                st.metric(label="Średnie CLV", value=f"{avg_clv:+.2f}%", delta=f"n={len(clv_series)}")
            else:
                st.metric(label="Średnie CLV", value="Brak danych")
        else:
            st.metric(label="Średnie CLV", value="Brak danych")

    st.markdown("---")

    # --- WYKRESY (Plotly) ---
    if not df_settled.empty:
        zysk_kolejka = df_settled.groupby('Kolejka')[['Zysk_Brutto', 'Zysk_Netto_12%']].sum().reset_index()
        zysk_kolejka = zysk_kolejka.sort_values('Kolejka')
        zysk_kolejka['Zysk_Skumulowany_Netto'] = zysk_kolejka['Zysk_Netto_12%'].cumsum()

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Krzywa Kapitału (Netto 12%)")
            fig_equity = px.line(
                zysk_kolejka, x="Kolejka", y="Zysk_Skumulowany_Netto", markers=True,
                title="Skumulowany Zysk (j)", labels={"Zysk_Skumulowany_Netto": "Zysk (j)"}
            )
            fig_equity.update_traces(line_color='#27ae60')
            st.plotly_chart(fig_equity, use_container_width=True)

        with c2:
            st.subheader("Zysk z podziałem na Ligi")
            zysk_liga = df_settled.groupby('Liga')['Zysk_Netto_12%'].sum().reset_index()
            fig_liga = px.bar(
                zysk_liga, x="Liga", y="Zysk_Netto_12%", color="Liga",
                title="Profit Netto na Ligę (j)", text_auto='.2f'
            )
            st.plotly_chart(fig_liga, use_container_width=True)
    else:
        st.info("Brak rozliczonych typów do wygenerowania wykresów.")

    st.markdown("---")

    # --- TABELA Z TYPAMI NA BIEŻĄCĄ KOLEJKĘ ---
    st.subheader("🗓️ Typy na Bieżącą Kolejkę (Oczekujące)")
    df_oczekujace = df_sub[df_sub['Status'] == 'Oczekuje'].copy()
    
    if not df_oczekujace.empty:
        df_display = df_oczekujace[['Kolejka', 'Liga', 'Mecz', 'Zalecany_Typ', 'Przewaga_EV']].copy()
        kursy, szanse, buki = [], [], []
        for _, row in df_oczekujace.iterrows():
            typ = str(row['Zalecany_Typ'])
            kursy.append(get_kurs(row))
            
            klucz_szansa = 'Szansa_' + typ.replace(' ', '')
            if klucz_szansa in row.index and pd.notna(row[klucz_szansa]):
                szanse.append(f"{float(row[klucz_szansa]) * 100:.1f}%")
            else:
                szanse.append("Brak")
                
            klucz_buk = 'Buk_' + typ.replace(' ', '')
            buki.append(row[klucz_buk] if klucz_buk in row.index and pd.notna(row[klucz_buk]) else "-")
            
        df_display['Kurs'] = kursy
        df_display['Bukmacher'] = buki
        df_display['Szansa Modelu'] = szanse
        df_display['EV'] = df_display['Przewaga_EV'].apply(lambda ev: f"+{ev*100:.2f}%" if pd.notna(ev) else "")
        
        df_display = df_display[['Kolejka', 'Liga', 'Mecz', 'Zalecany_Typ', 'Kurs', 'Bukmacher', 'Szansa Modelu', 'EV']]
        df_display.columns = ['Kolejka', 'Liga', 'Spotkanie', 'Nasz Typ', 'Kurs', 'Bukmacher', 'Szansa', 'Value (EV)']
        st.dataframe(df_display, use_container_width=True, hide_index=True)
    else:
        st.info("Brak oczekujących typów spełniających wybrany próg EV.")

# --- GŁÓWNE PRZETWARZANIE ---
if not df_all.empty:
    if 'Tryb_Ligi' not in df_all.columns:
        df_all['Tryb_Ligi'] = 'Aktywna'
    else:
        df_all['Tryb_Ligi'] = df_all['Tryb_Ligi'].fillna('Aktywna')

    df_all['Przewaga_EV'] = pd.to_numeric(df_all['Przewaga_EV'], errors='coerce').fillna(0.0)

    # Wspólny filtr bazowy (tylko mecze z typem + wybrany suwakiem próg EV)
    df_valid = df_all[
        (~df_all['Zalecany_Typ'].astype(str).str.startswith('Brak')) &
        (df_all['Przewaga_EV'] >= min_ev)
    ].copy()

    df_aktywne = df_valid[df_valid['Tryb_Ligi'] == 'Aktywna']
    df_shadow = df_valid[df_valid['Tryb_Ligi'] == 'Shadow']

    tab1, tab2 = st.tabs(["🏆 Ligi Aktywne (Anglia, Hiszpania, Włochy)", "👻 Tryb Shadow (Niemcy & Francja)"])

    with tab1:
        render_dashboard_tab(df_aktywne, "Ligi Aktywne")

    with tab2:
        st.caption("Tryb testowy – typy zbierane w tle bez wysyłki na Telegram. Służą do weryfikacji CLV i Yield przed aktywacją.")
        render_dashboard_tab(df_shadow, "Tryb Shadow")
else:
    st.warning("Nie udało się wczytać żadnych danych. Sprawdź konfigurację GITHUB_URLS oraz token w Streamlit Secrets.")