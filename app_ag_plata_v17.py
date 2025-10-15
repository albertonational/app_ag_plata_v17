#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import math, json
import pandas as pd
import numpy as np
import streamlit as st

# ─────────────────────────────────────────────────────────────────────
# Estrategias Cardona: Caída Normal (CN) y Caída Fuerte (CF)
# Heurísticas basadas en indicadores disponibles (RSI y BB_%b).
# - CF: RSI <= 30 y BB_%b <= 0.05  (sobreventa extrema y pegado a banda inferior)
# - CN: 30 < RSI <= 40 y 0.05 < BB_%b <= 0.25 (caída controlada)
# Si no cumple, conserva etiqueta previa.

def classify_cardona(row):
    # Leer valores dinámicos (con defaults por si no están en session_state)
    cn_rsi_low  = st.session_state.get("cn_rsi_low", 31)
    cn_rsi_high = st.session_state.get("cn_rsi_high", 40)
    cn_bbp_low  = st.session_state.get("cn_bbp_low", 0.06)
    cn_bbp_high = st.session_state.get("cn_bbp_high", 0.25)
    cn_rec_min  = st.session_state.get("cn_rec", 0.3)

    cf_rsi_max  = st.session_state.get("cf_rsi_max", 30)
    cf_bbp_max  = st.session_state.get("cf_bbp_max", 0.05)
    cf_rec_min  = st.session_state.get("cf_rec", 0.2)

    try:
        rsi = float(row.get("RSI", float("nan")))
    except Exception:
        rsi = float("nan")
    try:
        bbp = float(row.get("BB_%b", float("nan")))
    except Exception:
        bbp = float("nan")
    side = str(row.get("side","")).upper()

    # Recuperación (si hay low/close); de lo contrario, considerar recuperacion_ok=True
    rec_ok = True
    try:
        low = float(row.get("low", float("nan")))
        close = float(row.get("close", float("nan")))
        if np.isfinite(low) and np.isfinite(close) and close > 0 and low <= close:
            rec_pct = (close - low) / close * 100.0
        else:
            rec_pct = float("nan")
        # Si no es finito, mantener rec_ok=True (no restringir).
        if np.isfinite(rec_pct):
            # Usaremos el umbral según estrategia evaluada más abajo
            pass
    except Exception:
        pass

    if not np.isfinite(rsi) or not np.isfinite(bbp):
        return row.get("Estrategia","Ruptura Brake")

    # CF — fuerte sobreventa y pegado a banda inferior + recuperación mínima si se puede medir
    rec_cond_cf = True
    try:
        if np.isfinite(rec_pct):
            rec_cond_cf = rec_pct >= cf_rec_min
    except Exception:
        pass
    if (rsi <= cf_rsi_max) and (bbp <= cf_bbp_max) and rec_cond_cf:
        return "CF - Caída Fuerte"

    # CN — caída controlada en rangos configurables + recuperación mínima si se puede medir
    rec_cond_cn = True
    try:
        if np.isfinite(rec_pct):
            rec_cond_cn = rec_pct >= cn_rec_min
    except Exception:
        pass
    if (cn_rsi_low < rsi <= cn_rsi_high) and (cn_bbp_low < bbp <= cn_bbp_high) and rec_cond_cn:
        return "CN - Caída Normal"

    return row.get("Estrategia","Ruptura Brake")
    if rsi <= 30 and bbp <= 0.05 and side == "CALL":
        return "CF - Caída Fuerte"
    if (30 < rsi <= 40) and (0.05 < bbp <= 0.25) and side == "CALL":
        return "CN - Caída Normal"
    return row.get("Estrategia","Ruptura Brake")


try:
    import yfinance as yf
except Exception:
    yf = None

ET_TZ = "America/New_York"
TARGET_0P5 = {"SPY","QQQ","GLD"}
ALL_TICKERS = ["SPY","QQQ","AAPL","TSLA","NVDA","AMZN","META","PLTR","BAC","SLV","USO","TNA","GLD","XOM","CVX","NFLX","MRNA",
               "BABA","MSFT","CMG","GOOGL","POWI","SMCI","AVGO","AMD","RKLB","IREN","APLD","LAC","PLUG","SOUN","RR","TIGO","CORZ","BBAI","CRWV"]

# ------------------------ Helpers de datos ------------------------
def flatten_columns(df: pd.DataFrame)->pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy(); df.columns = ["_".join([str(x) for x in tup if str(x)!="None"]) for tup in df.columns.values]
    else:
        newcols=[]; changed=False
        for c in df.columns:
            if isinstance(c, tuple):
                newcols.append("_".join([str(x) for x in c if str(x)!="None"])); changed=True
            else:
                newcols.append(c)
        if changed:
            df=df.copy(); df.columns=newcols
    return df

def map_ohlcv(df: pd.DataFrame)->pd.DataFrame:
    d = flatten_columns(df); cols = [str(c).lower() for c in d.columns]
    def pick(target:str):
        for i,c in enumerate(cols):
            if c == target: return d.columns[i]
        for i,c in enumerate(cols):
            if target in c: return d.columns[i]
        if target=="close":
            for i,c in enumerate(cols):
                if "adj close" in c.replace("-"," ").replace("_"," "): return d.columns[i]
        return None
    o = pick("open"); h = pick("high"); l = pick("low"); c = pick("close"); v = pick("volume")
    if any(x is None for x in [o,h,l,c]): raise ValueError("Faltan columnas OHLC")
    out = d.rename(columns={o:"Open",h:"High",l:"Low",c:"Close"})
    if v is not None: out = out.rename(columns={v:"Volume"})
    return out

def ensure_dt_index(df: pd.DataFrame):
    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index, errors="coerce", utc=True)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    return df[~df.index.isna()]

def to_et(df: pd.DataFrame):
    return ensure_dt_index(df).tz_convert(ET_TZ)

def filter_rth(df: pd.DataFrame):
    idx = df.index
    mask = ((idx.hour > 9) | ((idx.hour==9) & (idx.minute>=30))) & ((idx.hour < 16) | ((idx.hour==16) & (idx.minute==0)))
    return df.loc[mask]

def fetch_ohlc_period(ticker: str, interval="30m", period="60d")->pd.DataFrame:
    df = yf.download(ticker, interval=interval, period=period, auto_adjust=False, progress=False, threads=False, group_by='column')
    if df is None or df.empty: return pd.DataFrame()
    df = to_et(ensure_dt_index(map_ohlcv(df)))
    return filter_rth(df)

# ------------------------ Indicadores ------------------------
def rsi(series: pd.Series, length=14)->pd.Series:
    delta = series.diff()
    up = (delta.clip(lower=0)).ewm(alpha=1/length, adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1/length, adjust=False).mean()
    rs = up / down.replace(0, np.nan)
    out = 100 - (100/(1+rs))
    return out

def bollinger(series: pd.Series, length=20, mult=2.0):
    ma = series.rolling(length, min_periods=max(3, length//3)).mean()
    sd = series.rolling(length, min_periods=max(3, length//3)).std(ddof=0)
    upper = ma + mult*sd
    lower = ma - mult*sd
    pb = (series - lower) / (upper - lower)
    return ma, upper, lower, pb

def vwap_df(df: pd.DataFrame)->pd.Series:
    tp = (df["High"]+df["Low"]+df["Close"])/3.0
    if "Volume" in df.columns and df["Volume"].notna().any():
        return (tp*df["Volume"]).cumsum()/df["Volume"].replace(0,np.nan).cumsum()
    return tp.expanding().mean()

def compute_trama(src: pd.Series, trama_len: int)->pd.Series:
    high_L = src.rolling(trama_len, min_periods=2).max()
    low_L  = src.rolling(trama_len, min_periods=2).min()
    hh = (high_L.diff().fillna(0).apply(np.sign) > 0).astype(int)
    ll = (low_L.diff().fillna(0).apply(np.sign) < 0).astype(int)
    cond = ((hh==1) | (ll==1)).astype(int)
    tc = cond.rolling(trama_len, min_periods=2).mean() ** 2
    ama = pd.Series(index=src.index, dtype=float)
    prev = src.iloc[0]
    for i, (idx, x) in enumerate(src.items()):
        k = tc.iloc[i] if not math.isnan(tc.iloc[i]) else 0.0
        prev = prev + k*(x - prev)
        ama.iloc[i] = prev
    return ama

def pivot_channels(df: pd.DataFrame, length: int, slope_mult: float):
    atr = (df["High"] - df["Low"]).ewm(span=length, adjust=False).mean()
    slope = atr/length * slope_mult
    upper = pd.Series(index=df.index, dtype=float)
    lower = pd.Series(index=df.index, dtype=float)
    slope_ph = 0.0; slope_pl = 0.0
    for i in range(len(df)):
        i0=max(0, i-length); i1=min(len(df)-1, i+length)
        window=df.iloc[i0:i1+1]
        is_ph = df["High"].iloc[i] == window["High"].max()
        is_pl = df["Low"].iloc[i]  == window["Low"].min()
        if is_ph:
            slope_ph = slope.iloc[i]; upper.iloc[i] = df["High"].iloc[i]
        else:
            upper.iloc[i] = (upper.iloc[i-1] - slope_ph) if i>0 and not math.isnan(upper.iloc[i-1]) else df["High"].iloc[i]
        if is_pl:
            slope_pl = slope.iloc[i]; lower.iloc[i] = df["Low"].iloc[i]
        else:
            lower.iloc[i] = (lower.iloc[i-1] + slope_pl) if i>0 and not math.isnan(lower.iloc[i-1]) else df["Low"].iloc[i]
    return upper, lower, slope

def detect_signals(df_in: pd.DataFrame, length:int, slope_mult:float, trama_len:int):
    df = df_in.copy()
    df["first_open"] = df.groupby(df.index.date)["Open"].transform("first")
    df["RSI"] = rsi(df["Close"], 14)
    _, _, _, pb = bollinger(df["Close"], 20, 2.0)
    df["BB_%b"]=pb
    df["TRAMA"]=compute_trama(df["Close"], trama_len)
    up, lo, slope = pivot_channels(df, length, slope_mult)
    df["upper"]=up; df["lower"]=lo; df["slope"]=slope
    df["breakUp_evt"] = (df["Close"] > df["upper"]) & (df["Close"].shift(1) <= df["upper"].shift(1))
    df["breakDown_evt"] = (df["Close"] < df["lower"]) & (df["Close"].shift(1) >= df["lower"].shift(1))
    df["bodyCrossUp"] = (df["Open"] <= df["TRAMA"]) & (df["Close"] > df["TRAMA"])
    df["bodyCrossDown"] = (df["Open"] >= df["TRAMA"]) & (df["Close"] < df["TRAMA"])
    df["sig_CALL"] = df["breakUp_evt"] & df["bodyCrossUp"]
    df["sig_PUT"]  = df["breakDown_evt"] & df["bodyCrossDown"]
    idx_et = df.index.tz_convert(ET_TZ)
    df["date"]=idx_et.date; df["hora"]=idx_et.strftime("%H:%M"); df["bar_close_et"]=idx_et
    return df

def target_threshold(ticker: str)->float:
    return 0.5 if ticker.upper() in TARGET_0P5 else 2.0

def forward_outcomes(df: pd.DataFrame, ticker: str, look_ahead=6):
    thr = target_threshold(ticker)
    hi_fwd = df["High"].shift(-1).rolling(look_ahead, min_periods=1).max()
    lo_fwd = df["Low"].shift(-1).rolling(look_ahead, min_periods=1).min()
    call_ret = (hi_fwd - df["Close"]) / df["Close"] * 100.0
    put_ret  = (df["Close"] - lo_fwd) / df["Close"] * 100.0
    df["succ_CALL"] = (call_ret >= thr).astype(int)
    df["succ_PUT"]  = (put_ret  >= thr).astype(int)
    return df

def compute_vix(interval="30m", period="60d")->pd.DataFrame:
    vix = fetch_ohlc_period("^VIX", interval=interval, period=period)
    if vix.empty: return vix
    vix["first_open"] = vix.groupby(vix.index.date)["Open"].transform("first")
    vix["vwap"] = vwap_df(vix)
    vix["vix_pct_from_open_%"] = (vix["Close"]-vix["first_open"])/vix["first_open"]*100.0
    vix["vix_above_vwap"] = (vix["Close"]>vix["vwap"]).astype(int)
    vix["hora"] = vix.index.tz_convert(ET_TZ).strftime("%H:%M")
    vix["date"] = vix.index.tz_convert(ET_TZ).date
    return vix[["vix_pct_from_open_%","vix_above_vwap","hora","date"]].copy()

def join_vix(df_sig: pd.DataFrame, vix_small: pd.DataFrame)->pd.DataFrame:
    if vix_small is None or vix_small.empty:
        x = df_sig.copy(); x["vix_dir"]="neutral"; x["vix_pct_from_open_%"]=np.nan; x["vix_above_vwap"]=np.nan
        return x
    x = df_sig.merge(vix_small, left_on=["date","hora"], right_on=["date","hora"], how="left")
    cond_up = (x["vix_pct_from_open_%"]>0) | (x["vix_above_vwap"]==1)
    cond_dn = (x["vix_pct_from_open_%"]<0) & (x["vix_above_vwap"]==0)
    x["vix_dir"]=np.where(cond_up, "alcista", np.where(cond_dn, "bajista", "neutral"))
    return x

def minutes_since_open(ts_et):
    t = ts_et.tz_convert(ET_TZ)
    open_t = t.normalize() + pd.Timedelta(hours=9, minutes=30)
    return max(0, int((t - open_t).total_seconds() // 60))

# ------------------------ Lógica histórica real ------------------------
def bin_rsi(x):
    if pd.isna(x): return "na"
    if x<30: return "<30"
    if x<45: return "30-45"
    if x<55: return "45-55"
    if x<70: return "55-70"
    return ">70"

def bin_bbp(x):
    if pd.isna(x): return "na"
    if x<0.2: return "<0.2"
    if x<0.5: return "0.2-0.5"
    if x<0.8: return "0.5-0.8"
    return ">=0.8"

def vix_bucket(dir_str):
    d = (dir_str or "neutral")
    return d  # 'alcista' | 'bajista' | 'neutral'

def calc_prob_side(base: pd.DataFrame, side: str, rsi_b=None, bb_b=None, vix_b=None,
                   use_rsi=True, use_bb=True, use_vix=True, min_samples=8,
                   prior_ticker=None, prior_global=None, mix_prior=True, alpha=20.0):
    # Filtrado por lado + bins activos
    succ_col = f"succ_{side}"
    F = base[(base["side"]==side)].copy()
    if use_rsi: F = F[F["rsi_bin"]==rsi_b]
    if use_bb:  F = F[F["bb_bin"]==bb_b]
    if use_vix: F = F[F["vix_bin"]==vix_b]

    n = int(F.shape[0])
    if n >= min_samples and succ_col in F.columns:
        p_hat = float(F[succ_col].mean())
        n_eff = n
    else:
        # Fallback escalonado: relax bins
        F2 = base[base["side"]==side].copy(); n_eff=0
        if use_rsi and use_bb and use_vix:
            # probar combinaciones 2 a 2
            for comb in [(True,True,False),(True,False,True),(False,True,True)]:
                F2 = base[base["side"]==side].copy()
                if comb[0]: F2=F2[F2["rsi_bin"]==rsi_b]
                if comb[1]: F2=F2[F2["bb_bin"]==bb_b]
                if comb[2]: F2=F2[F2["vix_bin"]==vix_b]
                if F2.shape[0] >= min_samples:
                    n_eff = int(F2.shape[0]); break
            if n_eff==0:
                F2 = base[base["side"]==side]
        elif use_rsi and use_bb and not use_vix:
            for comb in [(True,False,False),(False,True,False)]:
                F2 = base[base["side"]==side].copy()
                if comb[0]: F2=F2[F2["rsi_bin"]==rsi_b]
                if comb[1]: F2=F2[F2["bb_bin"]==bb_b]
                if F2.shape[0] >= min_samples:
                    n_eff = int(F2.shape[0]); break
            if n_eff==0: F2 = base[base["side"]==side]
        elif use_rsi and not use_bb and use_vix:
            for comb in [(True,False,True),(False,False,True)]:
                F2 = base[base["side"]==side].copy()
                if comb[0]: F2=F2[F2["rsi_bin"]==rsi_b]
                if comb[1]: F2=F2[F2["vix_bin"]==vix_b]
                if F2.shape[0] >= min_samples:
                    n_eff = int(F2.shape[0]); break
            if n_eff==0: F2 = base[base["side"]==side]
        elif not use_rsi and use_bb and use_vix:
            for comb in [(False,True,True),(False,False,True)]:
                F2 = base[base["side"]==side].copy()
                if comb[0]: F2=F2[F2["bb_bin"]==bb_b]
                if comb[1]: F2=F2[F2["vix_bin"]==vix_b]
                if F2.shape[0] >= min_samples:
                    n_eff = int(F2.shape[0]); break
            if n_eff==0: F2 = base[base["side"]==side]
        else:
            F2 = base[base["side"]==side]

        p_raw = float(F2[succ_col].mean()) if succ_col in F2.columns and F2.shape[0] else 0.5
        # Mezcla con prior
        if not mix_prior or (prior_ticker is None and prior_global is None):
            p_hat = p_raw
        else:
            pg = 0.5 if prior_global is None or np.isnan(prior_global) else float(prior_global)
            pt = pg if (prior_ticker is None or np.isnan(prior_ticker)) else float(prior_ticker)
            prior = 0.6*pt + 0.4*pg
            p_hat = ((F2.shape[0]*p_raw) + (alpha*prior)) / (F2.shape[0]+alpha)
        n_eff = int(F2.shape[0])

    return p_hat, n_eff

def predict_row(row, hist, cfg):
    # prior global y por ticker
    for side in ["CALL","PUT"]:
        col = f"succ_{side}"
        hist[col] = pd.to_numeric(hist[col], errors="coerce")

    pg_call = hist.loc[hist["side"]=="CALL","succ_CALL"].mean()
    pg_put  = hist.loc[hist["side"]=="PUT" ,"succ_PUT" ].mean()
    pt_call = hist.loc[(hist["side"]=="CALL") & (hist["ticker"]==row["ticker"]),"succ_CALL"].mean()
    pt_put  = hist.loc[(hist["side"]=="PUT" ) & (hist["ticker"]==row["ticker"]),"succ_PUT" ].mean()

    p_call, n_call = calc_prob_side(
        base=hist, side="CALL",
        rsi_b=row["rsi_bin"], bb_b=row["bb_bin"], vix_b=row["vix_bin"],
        use_rsi=cfg["use_rsi"], use_bb=cfg["use_bb"], use_vix=cfg["use_vix"],
        min_samples=cfg["min_samples"],
        prior_ticker=pt_call, prior_global=pg_call, mix_prior=cfg["use_prior"], alpha=cfg["alpha"]
    )

    p_put, n_put = calc_prob_side(
        base=hist, side="PUT",
        rsi_b=row["rsi_bin"], bb_b=row["bb_bin"], vix_b=row["vix_bin"],
        use_rsi=cfg["use_rsi"], use_bb=cfg["use_bb"], use_vix=cfg["use_vix"],
        min_samples=cfg["min_samples"],
        prior_ticker=pt_put, prior_global=pg_put, mix_prior=cfg["use_prior"], alpha=cfg["alpha"]
    )

    # Construcción multiclase normalizada
    eps=1e-6
    s_call = max(eps, p_call)
    s_put  = max(eps, p_put)
    # neutral alto cuando ambos son bajos y parecidos
    s_neu  = max(eps, 1.0 - max(p_call, p_put))

    S = s_call + s_put + s_neu
    probs = {"CALL": s_call/S, "PUT": s_put/S, "NEUTRAL": s_neu/S}
    pred = max(probs, key=probs.get)
    conf_pct = round(probs[pred]*100.0, 2)
    return probs, pred, conf_pct, n_call, n_put, pg_call, pg_put, pt_call, pt_put

# ------------------------ UI ------------------------
st.set_page_config(page_title="AG PLATA V17 (histórico real)", layout="wide")

# ---- Modern UI theming ----
st.markdown(
    """
    <style>
      .stApp {background: linear-gradient(135deg,#0f172a 0%, #111827 100%); color:#e5e7eb;}
      .block-container{max-width:1200px;padding-top:1rem;padding-bottom:3rem;}
      #MainMenu, footer {visibility:hidden;}
      header {background: transparent;}
      .hero{
        background: linear-gradient(135deg, rgba(59,130,246,.15), rgba(236,72,153,.12));
        border:1px solid rgba(148,163,184,.2);
        padding:18px 22px; border-radius:18px; box-shadow:0 10px 30px rgba(0,0,0,.25);
        backdrop-filter: blur(6px);
      }
      .pill{display:inline-block;padding:4px 10px;border-radius:999px;
            background:rgba(148,163,184,.18); border:1px solid rgba(148,163,184,.25); font-size:12px}
      .card{background:rgba(2,6,23,.55); border:1px solid rgba(148,163,184,.18); padding:14px 16px; border-radius:16px;}
      .stDataFrame {border-radius:14px; overflow:hidden; box-shadow:0 8px 24px rgba(0,0,0,.35);}
      .stCheckbox, .stSelectbox, .stMultiSelect, .stDateInput {color:#e5e7eb !important;}
    </style>
    """, unsafe_allow_html=True
)

# V12_1: Forzar NEGRO en chips/opciones del multiselect y estado disabled del botón
st.markdown("""
<style>
  /* Multiselect: CHIPS seleccionados (texto negro) */
  .stMultiSelect div[data-baseweb="tag"] span,
  .stMultiSelect div[data-baseweb="tag"] div { color:#000 !important; }

  /* Multiselect: OPCIONES del dropdown + texto que escribes */
  .stMultiSelect div[data-baseweb="select"] div,
  .stMultiSelect div[role="listbox"] *,
  .stMultiSelect input { color:#000 !important; }

  /* Etiqueta "Filtrar por estrategia" en negro para evitar contraste pobre */
  .stMultiSelect label { color:#000 !important; }

  /* Botón Calcular: activo y DESHABILITADO en negro */
  .stButton > button { color:#000 !important; background:#e5e7eb !important; border:1px solid rgba(0,0,0,.45) !important; }
  .stButton > button:hover { filter:brightness(0.95); }
  .stButton > button:disabled { color:#000 !important; background:#e5e7eb !important; opacity:1 !important; }

  /* Date input permanece negro con fondo claro */
  .stDateInput input { color:#000 !important; background:#fff !important; }
  .stDateInput label, .stDateInput span { color:#000 !important; }
</style>
""", unsafe_allow_html=True)



# V12: Forzar texto negro en Estrategias (opciones/tags/etiqueta) y en el botón Calcular
st.markdown("""
<style>
  /* Label "Estrategias" en negro */
  .stMultiSelect label { color:#000 !important; }

  /* Tags seleccionados del multiselect en negro */
  .stMultiSelect div[data-baseweb="tag"] div { color:#000 !important; }

  /* Input del multiselect y opciones del dropdown en negro */
  .stMultiSelect input { color:#000 !important; }
  .stMultiSelect div[data-baseweb="select"] div { color:#000 !important; }
  .stMultiSelect div[aria-haspopup="listbox"] * { color:#000 !important; }

  /* Asegurar botón Calcular en negro con contraste alto */
  .stButton > button {
    color:#000 !important;
    background:#e5e7eb !important;
    border:1px solid rgba(0,0,0,.45) !important;
    box-shadow:0 2px 6px rgba(0,0,0,.25);
  }
  .stButton > button:hover { filter:brightness(0.95); box-shadow:0 4px 10px rgba(0,0,0,.35); }

  /* Campo Fecha: ya en negro, lo reforzamos */
  .stDateInput input { color:#000 !important; background:#fff !important; }
  .stDateInput label, .stDateInput span { color:#000 !important; }
</style>
""", unsafe_allow_html=True)



# V11: visibilidad de controles (fecha, multiselect, botón) + legibilidad
st.markdown("""
<style>
  /* Fecha: input en negro con fondo claro */
  .stDateInput input { color:#000 !important; background:#fff !important; }
  .stDateInput label, .stDateInput span { color:#fff !important; }

  /* MultiSelect: tags y opciones visibles en negro; etiqueta en blanco */
  .stMultiSelect div[data-baseweb="tag"] div { color:#000 !important; }
  .stMultiSelect div[data-baseweb="select"] div { color:#000 !important; }
  .stMultiSelect input { color:#000 !important; }
  .stMultiSelect label { color:#fff !important; }

  /* Botón Calcular: contraste alto y borde */
  .stButton > button {
    color:#000 !important;
    background: #e5e7eb !important;
    border: 1px solid rgba(0,0,0,.45) !important;
    box-shadow: 0 2px 6px rgba(0,0,0,.25);
  }
  .stButton > button:hover { filter:brightness(0.95); box-shadow:0 4px 10px rgba(0,0,0,.35); }

  /* Selector Intervalo (texto negro en valor mostrado si aplica) */
  .stSelectbox div[role="combobox"] div { color:#000 !important; }
</style>
""", unsafe_allow_html=True)



# V6 fix: force all text to white for readability
st.markdown(
    """
    <style>
      * { color:#ffffff !important; }
      .stDataFrame div, .stDataFrame span, .stDataFrame svg text { color:#ffffff !important; }
      .stMarkdown, .stCheckbox, .stRadio, .stSelectbox, .stMultiSelect, .stDateInput, .stSlider { color:#ffffff !important; }
      .css-1dp5vir, .css-1d391kg, .e1f1d6gn3, .e1nzilvr5 { color:#ffffff !important; }
    </style>
    """, unsafe_allow_html=True
)

st.markdown(
    """
    <div class="hero">
      <div class="pill">⚡ AG PLATA</div>
      <h1 style="margin:6px 0 4px 0;">AG PLATA V17 — Predicción basada en histórico real</h1>
      <div style="opacity:.85">Tabla reducida optimizada para intradía (intervalo fijo <b>30m</b>)</div>
    </div>
    """, unsafe_allow_html=True
)

# V15: Fix definitivo — dropdown del multiselect en NEGRO (todas las opciones)
st.markdown("""
<style>
  /* POPUP/POPOVER del multiselect (menú abierto) */
  .stApp [data-baseweb="popover"] { background:#ffffff !important; }
  .stApp [data-baseweb="popover"] * { color:#000000 !important; }

  /* Lista de opciones */
  .stApp [data-baseweb="popover"] [role="listbox"] { background:#ffffff !important; }
  .stApp [data-baseweb="popover"] [role="listbox"] * { color:#000000 !important; }
  .stApp [data-baseweb="option"] { color:#000000 !important; }
  .stApp [data-baseweb="option"] * { color:#000000 !important; }

  /* Para Chrome/Safari: fuerza también en el contenedor de menú */
  .stApp [data-baseweb="menu"] { background:#ffffff !important; }
  .stApp [data-baseweb="menu"] * { color:#000000 !important; }

  /* Input/placeholder del multiselect (cerrado y abierto) */
  .stApp .stMultiSelect input { color:#000000 !important; }
  .stApp .stMultiSelect input::placeholder { color:#000000 !important; opacity:1 !important; }
  .stApp .stMultiSelect [data-baseweb="select"] div { color:#000000 !important; }

  /* Chips seleccionados */
  .stApp .stMultiSelect [data-baseweb="tag"] span, 
  .stApp .stMultiSelect [data-baseweb="tag"] div { color:#000000 !important; }

  /* Etiqueta */
  .stApp .stMultiSelect label { color:#000000 !important; }

  /* Botón Calcular (por si navegadores cambian estilos) */
  .stApp .stButton > button,
  .stApp .stButton > button * { color:#000000 !important; fill:#000000 !important; }
</style>
""", unsafe_allow_html=True)



# V14: Forzar NEGRO claro en dropdown, input y botón (todos los estados)
st.markdown("""
<style>
  /* ===== Multiselect INPUT (cerrado) ===== */
  .stApp .stMultiSelect [data-baseweb="select"] input { color:#000 !important; }
  .stApp .stMultiSelect [data-baseweb="select"] input::placeholder { color:#000 !important; opacity:1 !important; }
  .stApp .stMultiSelect [data-baseweb="select"] div { color:#000 !important; }

  /* Caja del multiselect (fondo claro para mejor contraste) */
  .stApp .stMultiSelect [data-baseweb="select"] { background:#f8fafc !important; }

  /* ===== Dropdown (abierto) ===== */
  .stApp [data-baseweb="popover"] [role="listbox"] { background:#ffffff !important; }
  .stApp [data-baseweb="popover"] [role="listbox"] * { color:#000 !important; }
  .stApp [data-baseweb="option"] *, .stApp [data-baseweb="menu"] * { color:#000 !important; }

  /* Chips seleccionados */
  .stApp .stMultiSelect [data-baseweb="tag"] span, 
  .stApp .stMultiSelect [data-baseweb="tag"] div { color:#000 !important; }

  /* Label "Filtrar por estrategia" */
  .stApp .stMultiSelect label { color:#000 !important; }

  /* ===== Botón Calcular ===== */
  .stApp .stButton > button,
  .stApp .stButton > button * { color:#000 !important; fill:#000 !important; }
  .stApp .stButton > button {
      background:#e5e7eb !important;
      border:1px solid rgba(0,0,0,.45) !important;
      box-shadow:0 2px 6px rgba(0,0,0,.25);
  }
  .stApp .stButton > button:disabled { opacity:1 !important; }

  /* Fecha: por si algún navegador la resetea */
  .stApp .stDateInput input { color:#000 !important; background:#fff !important; }
  .stApp .stDateInput input::placeholder { color:#000 !important; opacity:1 !important; }
  .stApp .stDateInput label, .stApp .stDateInput span { color:#000 !important; }
</style>
""", unsafe_allow_html=True)



# V13: NEGRO explícito en dropdown del multiselect y texto del botón Calcular
st.markdown("""
<style>
  /* DROPDOWN del MultiSelect (lista desplegable): cualquier opción y subelemento en negro */
  .stApp .stMultiSelect [role="listbox"] *,
  .stApp .stMultiSelect [data-baseweb="select"] [role="listbox"] *,
  .stApp [data-baseweb="popover"] [role="listbox"] *,
  .stApp [data-baseweb="menu"] *,
  .stApp [data-baseweb="option"] * {
      color:#000 !important;
  }
  /* Input/placeholder del multiselect */
  .stApp .stMultiSelect input { color:#000 !important; }

  /* Texto del botón Calcular (incluye hijos/spans/svg) en negro */
  .stApp .stButton > button,
  .stApp .stButton > button * {
      color:#000 !important;
      fill:#000 !important;
  }
  .stApp .stButton > button {
      background:#e5e7eb !important;
      border:1px solid rgba(0,0,0,.45) !important;
  }
  .stApp .stButton > button:disabled {
      opacity:1 !important;
  }
</style>
""", unsafe_allow_html=True)



# V12 (re-emit): Forzar NEGRO en chips seleccionados (texto), placeholder y botón (habilitado/disabled)
st.markdown("""
<style>
  /* MULTISELECT — chips YA SELECCIONADOS (texto negro) */
  .stApp .stMultiSelect [data-baseweb="tag"] span,
  .stApp .stMultiSelect [data-baseweb="tag"] div {
      color:#000 !important;
  }

  /* MULTISELECT — input/placeholder y dropdown options en negro */
  .stApp .stMultiSelect input,
  .stApp .stMultiSelect [data-baseweb="select"] *,
  .stApp .stMultiSelect [role="listbox"] * {
      color:#000 !important;
  }

  /* MULTISELECT — label "Filtrar por estrategia" en negro */
  .stApp .stMultiSelect label { color:#000 !important; }

  /* BOTÓN CALCULAR — texto negro en todos los estados */
  .stApp .stButton > button { color:#000 !important; background:#e5e7eb !important; border:1px solid rgba(0,0,0,.45) !important; }
  .stApp .stButton > button:hover { filter:brightness(0.95); }
  .stApp .stButton > button:disabled { color:#000 !important; background:#e5e7eb !important; opacity:1 !important; }
</style>
""", unsafe_allow_html=True)



st.write("")
st.caption("Comparadores por RSI / Bollinger %b / VIX (dirección), priors por ticker, exclusión de día actual, y probabilidad multiclase normalizada.")

today_et = pd.Timestamp.now(tz=ET_TZ).date()
colA, colB = st.columns([2,1])
with colA:
    _labels = [f"🔴 {t}" for t in ALL_TICKERS]
    _default = _labels
    _chosen = st.multiselect("Tickers", _labels, default=_default)
    tickers = [s.replace("🔴 ","") for s in _chosen]
with colB:
    st.markdown("**Intervalo: 30m (fijo)**")
    interval = "30m"
sel_date = st.date_input("📅 Fecha (ET)", value=today_et)
if not isinstance(sel_date, (pd.Timestamp,)):
    sel_date = pd.to_datetime(sel_date).date()

st.markdown("#### ⚙️ Comparadores")
c1,c2,c3,c4 = st.columns(4)
with c1: use_rsi = st.checkbox("Comparar por RSI (bins)", value=False)
with c2: use_bb  = st.checkbox("Comparar por Bollinger %b (bins)", value=True)  # ON por default (único encendido)
with c3: use_vix = st.checkbox("Comparar por VIX (dirección)", value=False)
with c4: use_prior = st.checkbox("Usar prior por ticker (mezcla)", value=False)

st.markdown("#### 🧭 Estrategias")

# --- Parámetros de estrategia (V16) ---
with st.expander("⚙️ Parámetros de estrategias (modificables)", expanded=False):
    st.markdown("**Caída Normal (CN)**")
    cn_rsi = st.slider("RSI entre (CN)", min_value=0, max_value=100, value=(25, 50), step=1)
    cn_bbp = st.slider("BB %b entre (CN)", min_value=0.0, max_value=1.0, value=(0.00, 0.40), step=0.01)
    cn_rec = st.slider("Recuperación mínima % (CN)", min_value=0.0, max_value=5.0, value=0.0, step=0.1,
                       help="Si existen columnas de precios (low/close), se exige que el cierre haya recuperado al menos este % desde el mínimo intrabarra. Si no existen, se ignora.")
    st.markdown("---")
    st.markdown("**Caída Fuerte (CF)**")
    cf_rsi = st.slider("RSI máximo (CF) — <= X", min_value=0, max_value=100, value=35, step=1)
    cf_bbp = st.slider("BB %b máximo (CF) — <= X", min_value=0.0, max_value=1.0, value=0.15, step=0.01)
    cf_rec = st.slider("Recuperación mínima % (CF)", min_value=0.0, max_value=5.0, value=0.0, step=0.1,
                       help="Si hay low/close, se exige recuperación mínima; si no, se ignora.")
# Guardar en session_state para que el clasificador pueda leer
st.session_state.update(dict(cn_rsi_low=cn_rsi[0], cn_rsi_high=cn_rsi[1],
                             cn_bbp_low=cn_bbp[0], cn_bbp_high=cn_bbp[1],
                             cn_rec=cn_rec, cf_rsi_max=cf_rsi, cf_bbp_max=cf_bbp, cf_rec=cf_rec))

opt_strats = ["Ruptura Brake","CN - Caída Normal","CF - Caída Fuerte"]
sel_strats = st.multiselect("Filtrar por estrategia", options=opt_strats, default=["Ruptura Brake"])


c5,c6,c7 = st.columns(3)
with c5: min_samples = st.slider("Muestras mínimas por bucket", 2, 50, 8, 1)
with c6: alpha = st.slider("α prior (fuerza)", 0, 100, 20, 5)
with c7: exclude_today = st.checkbox("Excluir día actual del histórico", value=False)

st.markdown("### ⏱️ Filtros por horario (ET)")
colW1, colW2 = st.columns(2)
with colW1:
    only_first = st.checkbox("Solo 9:30–10:00 (primera vela)")
with colW2:
    only_close = st.checkbox("Solo 15:30–16:00 (última media hora)")

look_ahead = st.slider("Velas para medir éxito (look‑ahead)", min_value=3, max_value=24, value=6, step=1)

btn = st.button("🧮 Calcular")

def period_for_date(interval: str, target_date: pd.Timestamp)->str:
    today = pd.Timestamp.now(tz=ET_TZ).normalize()
    dd = int((today.date() - target_date.date()).days) + 2
    dd = max(dd, 2)
    cap = 60 if interval in {"30m","15m"} else 365
    dd = min(dd, cap)
    return f"{dd}d"
if btn:
    status_box = st.empty()
    status_box.info("⚙️ Calculando… por favor espera")
    per_hint = period_for_date(interval, pd.Timestamp(sel_date, tz=ET_TZ))
    vix = compute_vix(interval=interval, period=per_hint)

    hist_rows=[]; day_rows=[]
    prog = st.progress(0)
    total = max(1, len(tickers))
    for i, t in enumerate(tickers):
        prog.progress(int((i/total)*100))
        try:
            df = fetch_ohlc_period(t, interval=interval, period=per_hint)
        except Exception:
            continue
        if df.empty: 
            continue
        sig = detect_signals(df, length=14, slope_mult=1.0, trama_len=99)
        sig = forward_outcomes(sig, t, look_ahead=look_ahead)
        sig = join_vix(sig, vix)

        if only_first:
            sig = sig[sig["hora"].between("09:30","10:00")]
        if only_close:
            sig = sig[sig["hora"].between("15:30","16:00")]

        # Historial de ese ticker con bins
        for _, r in sig.iterrows():
            side = "CALL" if r["sig_CALL"] else ("PUT" if r["sig_PUT"] else None)
            if side is None: 
                continue
            row = {
                "datetime": r["bar_close_et"],
                "date": r["date"],
                "hora": r["hora"],
                "ticker": t,
                "side": side,
                "RSI": float(r["RSI"]) if not pd.isna(r["RSI"]) else np.nan,
                "BB_%b": float(r["BB_%b"]) if not pd.isna(r["BB_%b"]) else np.nan,
                "vix_dir": r.get("vix_dir","neutral"),
                "succ_CALL": int(r["succ_CALL"]) if not pd.isna(r["succ_CALL"]) else np.nan,
                "succ_PUT":  int(r["succ_PUT"])  if not pd.isna(r["succ_PUT"])  else np.nan,
            }
            row["rsi_bin"] = bin_rsi(row["RSI"])
            row["bb_bin"]  = bin_bbp(row["BB_%b"])
            row["vix_bin"] = vix_bucket(row["vix_dir"])
            if row["date"] <= sel_date:  # recolecta histórico hasta la fecha
                hist_rows.append(row)
            if row["date"] == sel_date:  # filas del día para predecir
                day_rows.append(row)

    prog.progress(100)
    hist = pd.DataFrame(hist_rows)
    try:
        status_box.success("✅ Cálculo terminado")
    except Exception:
        pass
    tbl  = pd.DataFrame(day_rows)
    tbl["Estrategia"] = "Ruptura Brake"
    # Auto-etiquetar CN/CF si aplica
    tbl["Estrategia"] = tbl.apply(classify_cardona, axis=1)
    if tbl.empty:
        st.warning("No hubo señales para la fecha seleccionada.")
    else:
        # aplica exclusión de hoy
        H = hist.copy()
        if exclude_today:
            H = H[H["date"] < sel_date]

        cfg = dict(use_rsi=use_rsi, use_bb=use_bb, use_vix=use_vix,
                   use_prior=use_prior, min_samples=min_samples, alpha=alpha)

        preds=[]; confs=[]; pC=[]; pP=[]; pN=[]; nC=[]; nP=[]; pgC=[]; pgP=[]; ptC=[]; ptP=[]
        for _, r in tbl.iterrows():
            probs, pred, conf_pct, n_call, n_put, gC, gP, tC, tP = predict_row(r, H, cfg)
            preds.append(pred); confs.append(conf_pct)
            pC.append(round(probs["CALL"]*100.0,2)); pP.append(round(probs["PUT"]*100.0,2)); pN.append(round(probs["NEUTRAL"]*100.0,2))
            nC.append(int(n_call)); nP.append(int(n_put))
            pgC.append(round((0 if pd.isna(gC) else gC)*100.0,1))
            pgP.append(round((0 if pd.isna(gP) else gP)*100.0,1))
            ptC.append(round((0 if pd.isna(tC) else tC)*100.0,1))
            ptP.append(round((0 if pd.isna(tP) else tP)*100.0,1))

        tbl["pred"] = preds; tbl["conf_%"] = confs
        tbl["prob_CALL_%"]=pC; tbl["prob_PUT_%"]=pP; tbl["prob_NEUTRAL_%"]=pN
        tbl["n_CALL"]=nC; tbl["n_PUT"]=nP
        tbl["priorG_CALL_%"]=pgC; tbl["priorG_PUT_%"]=pgP
        tbl["priorT_CALL_%"]=ptC; tbl["priorT_PUT_%"]=ptP
        # Confirmación por VIX
        def vix_conf(side, dirv):
            if dirv=="alcista" and side=="PUT": return "✅ PUT confirmado por VIX"
            if dirv=="bajista" and side=="CALL": return "✅ CALL confirmado por VIX"
            if dirv=="neutral": return "• Neutral"
            return "⚠️ Opuesto al VIX"
        tbl["VIX_conf"] = [vix_conf(r["side"], r.get("vix_dir","neutral")) for _, r in tbl.iterrows()]

        st.markdown("#### 📅 Señales al cierre de vela (predicción real por histórico)")

        # --- Filtrado por estrategia (V9) ---
        view = tbl.copy()
        if len(sel_strats) > 0:
            view = view[view["Estrategia"].isin(sel_strats)]
            if view.empty:
                st.info("No hubo coincidencias con el filtro de Estrategia seleccionado. Mostrando todas las señales para la fecha.")
                view = tbl.copy()

        show = ["date","hora","ticker","side","conf_%","Estrategia"]
        st.dataframe(view[show].sort_values(["date","hora","ticker"]).reset_index(drop=True), use_container_width=True)

        st.markdown("#### 📥 Descargas")
        st.download_button("CSV — señales del día", data=view[show].to_csv(index=False).encode("utf-8"), file_name="ag_v1_7_hist_senales.csv", mime="text/csv")

else:
    st.info("Selecciona tickers, fecha y comparadores. Pulsa **Calcular**. La probabilidad final es multiclase (CALL/PUT/NEUTRAL con suma=1) y la confianza es `probs[pred]*100`.")
