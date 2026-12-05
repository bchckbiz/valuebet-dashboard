import streamlit as st
import pandas as pd
import glob
import urllib.request
from io import StringIO
import plotly.express as px
import plotly.graph_objects as go

# --- KONFIGURACJA STRONY ---
st.set_page_config(page_title="ValueBet Bot Dashboard", page_icon="📈", layout="wide")
st.title("📈 ValueBet Bot - Analityka & Typy (v2.4)")

# --- POBIERANIE DANYCH Z GITHUBA ---
# W praktyce podmieniłbyś te URL-e na linki 'raw' ze swojego repozytorium
# Np. "https://raw.githubusercontent.com/TwojLogin/valuebet-bot/main/prognozy_kolejka_2026-12-04.csv"
@st.cache_data(ttl=3600) # Cache'owanie danych na godzinę, żeby nie obciążać GitHuba
def load_data(urls):
    df_list = []
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            response = urllib.request.urlopen(req)
            csv_data = response.read().decode('utf-8')
            df = pd.read_csv(StringIO(csv_data), sep=';', decimal=',')
            # Wyciągnięcie daty kolejki z URL-a (zakładając strukturę nazwy pliku)
            data_kol = url.split('_')[-1].replace('.csv', '')
            df['Kolejka'] = data_kol
            df_list.append(df)
        except Exception as e:
            st.error(f"Nie udało się pobrać pliku: {url}. Błąd: {e}")
            
    if df_list:
        return pd.concat(df_list, ignore_index=True)
    return pd.DataFrame()

# Zastąp te linki swoimi rzeczywistymi adresami URL do plików CSV na GitHubie
GITHUB_URLS = [
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/refs/heads/main/prognozy_kolejka_2026-11-06.csv?token=GHSAT0AAAAAAETE2SFS3GF7HHZOTXZQYWCG2YT7BAQ",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/refs/heads/main/prognozy_kolejka_2026-11-20.csv?token=GHSAT0AAAAAAETE2SFSZTTMZ25ALPE6T4IG2YT7ARA",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/refs/heads/main/prognozy_kolejka_2026-11-27.csv?token=GHSAT0AAAAAAETE2SFT5UAKIDB6ALRWZAOE2YT676A",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/refs/heads/main/prognozy_kolejka_2026-12-04.csv?token=GHSAT0AAAAAAETE2SFSZKC5XT34SK5BVFX62YT663Q"
]

# Dla celów demonstracyjnych użyjemy pustego DataFrame'u, jeśli URL-e nie są zdefiniowane
df_all = pd.DataFrame() 
df_all = load_data(GITHUB_URLS) # Odkomentuj to, gdy podmienisz linki

# --- OBLICZENIA I PRZETWARZANIE ---
if not df_all.empty:
    # Filtrujemy tylko aktywne typy (odrzucamy te bez zaleconego typu i tryb Shadow)
    df_active = df_all[(~df_all['Zalecany_Typ'].astype(str).str.startswith('Brak')) & (df_all['Tryb_Ligi'] == 'Aktywna')].copy()
    
    # Obliczamy zyski/straty (przykład z podatkiem 12%)
    df_active['Zysk_Netto_12%'] = df_active.apply(
        lambda row: (row['Kurs_' + row['Zalecany_Typ'].replace(' ','')] * 0.88 - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA' 
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )
    df_active['Zysk_Brutto'] = df_active.apply(
        lambda row: (row['Kurs_' + row['Zalecany_Typ'].replace(' ','')] - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA' 
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )

    # Obliczanie agregatów dla kolejek
    zysk_kolejka = df_active.groupby('Kolejka')[['Zysk_Brutto', 'Zysk_Netto_12%']].sum().reset_index()
    zysk_kolejka['Zysk_Skumulowany_Netto'] = zysk_kolejka['Zysk_Netto_12%'].cumsum()

    # --- KARTY ZE WSKAŹNIKAMI (KPI) ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(label="Łącznie Typów (v2)", value=len(df_active))
    with col2:
        trafione = len(df_active[df_active['Rozliczenie_Kuponu'] == '✅ WYGRANA'])
        rozliczone = len(df_active[df_active['Rozliczenie_Kuponu'].isin(['✅ WYGRANA', '❌ PRZEGRANA'])])
        skutecznosc = (trafione / rozliczone * 100) if rozliczone > 0 else 0
        st.metric(label="Skuteczność", value=f"{skutecznosc:.1f}%")
    with col3:
        zysk_calkowity = df_active['Zysk_Netto_12%'].sum()
        st.metric(label="Zysk Netto (1j = 100 zł)", value=f"{zysk_calkowity:.2f} j")
    with col4:
         st.metric(label="Średni Kurs", value=f"{df_active.apply(lambda row: row['Kurs_' + row['Zalecany_Typ'].replace(' ','')], axis=1).mean():.2f}")

    st.markdown("---")

    # --- WYKRESY (Plotly) ---
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Krzywa Kapitału (Netto)")
        fig_equity = px.line(zysk_kolejka, x="Kolejka", y="Zysk_Skumulowany_Netto", markers=True, 
                             title="Skumulowany Zysk (j)", labels={"Zysk_Skumulowany_Netto": "Zysk (j)"})
        fig_equity.update_traces(line_color='#27ae60')
        st.plotly_chart(fig_equity, use_container_width=True)

    with col2:
        st.subheader("Zysk z podziałem na Ligi")
        zysk_liga = df_active.groupby('Liga')['Zysk_Netto_12%'].sum().reset_index()
        fig_liga = px.bar(zysk_liga, x="Liga", y="Zysk_Netto_12%", color="Liga",
                          title="Profit Netto na Ligę (j)", text_auto='.2f')
        st.plotly_chart(fig_liga, use_container_width=True)

    st.markdown("---")

    # --- TABELA Z TYPAMI NA BIEŻĄCĄ KOLEJKĘ ---
    st.subheader("🗓️ Typy na Bieżącą Kolejkę (Oczekujące)")
    
    # Wybieramy tylko mecze nierozliczone
    df_oczekujace = df_active[df_active['Status'] == 'Oczekuje'].copy()
    
    if not df_oczekujace.empty:
        # Formatujemy tabelę do wyświetlenia
        df_display = df_oczekujace[['Liga', 'Mecz', 'Zalecany_Typ', 'Przewaga_EV']].copy()
        
        # Ekstrakcja kursów (bo nazwy kolumn są dynamiczne)
        kursy = []
        szanse = []
        buki = []
        for idx, row in df_oczekujace.iterrows():
            typ = row['Zalecany_Typ']
            kursy.append(row['Kurs_' + typ.replace(' ','')])
            szanse.append(f"{row['Szansa_' + typ.replace(' ','')] * 100:.1f}%")
            buki.append(row['Buk_' + typ.replace(' ','')])
            
        df_display['Kurs'] = kursy
        df_display['Bukmacher'] = buki
        df_display['Szansa Modelu'] = szanse
        df_display['EV'] = df_display['Przewaga_EV'].apply(lambda ev: f"+{ev*100:.2f}%")
        
        # Zmiana kolejności i nazw kolumn
        df_display = df_display[['Liga', 'Mecz', 'Zalecany_Typ', 'Kurs', 'Bukmacher', 'Szansa Modelu', 'EV']]
        df_display.columns = ['Liga', 'Spotkanie', 'Nasz Typ', 'Kurs', 'Bukmacher', 'Szansa', 'Value (EV)']
        
        st.dataframe(df_display, use_container_width=True, hide_index=True)
    else:
        st.info("Brak oczekujących typów na najbliższy weekend.")

else:
    st.warning("Oczekiwanie na podpięcie danych (Skonfiguruj linki GITHUB_URLS w kodzie).")
