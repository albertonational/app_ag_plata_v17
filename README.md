# AG PLATA v17.5 — Trading Analyzer

Aplicación basada en **Streamlit** que analiza estrategias técnicas y calcula probabilidades históricas usando datos de Yahoo Finance y reglas del sistema AG/Cardona.

## 🚀 Cómo correr localmente
1. Clona el repositorio:
   ```bash
   git clone https://github.com/albertonational/app_ag_plata_v17.git
   cd app_ag_plata_v17
   ```
2. Instala dependencias:
   ```bash
   pip install -r requirements.txt
   ```
3. Ejecuta la aplicación:
   ```bash
   streamlit run app_ag_plata_v17_5.py
   ```

## 🌐 Despliegue en Streamlit Cloud
Solo sube los tres archivos:
- `app_ag_plata_v17_5.py`
- `requirements.txt`
- `README.md`

y configura:
- **Repository:** `albertonational/app_ag_plata_v17`
- **Branch:** `main`
- **Main file path:** `app_ag_plata_v17_5.py`

## ⚙️ Funcionalidades
- Predicciones por histórico real.
- Filtros por horario (9:30–10:00 y 15:30–16:00 ET).
- Comparadores por Bollinger %b, RSI y VIX.
- Exportación de resultados a CSV.
- Compatible con vista móvil.
