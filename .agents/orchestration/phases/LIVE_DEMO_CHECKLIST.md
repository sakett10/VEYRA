# LIVE DEMO CHECKLIST (SNH'26 SenseFusion)

- [ ] **Pre-Flight Environment:** Confirm `C:\Python314\python.exe`, `streamlit`, `plotly`, `scikit-learn`, `pandas`, `numpy` are available.
- [ ] **Cold Start Timing:** Launch `python -m streamlit run dashboard/app.py` **2 minutes before** presenting so `@st.cache_resource` finishes the ~95–107s `train`/`val` pipeline fit.
- [ ] **Clean State Check:** Confirm `Guided Demonstration` starts at `Step 1 of 10` (click `Restart Demo` if previously advanced).
- [ ] **Sample CSV Ready:** Have a test CSV (e.g., 1 Hz UCI cycle with custom column names + `PS1 = NaN`) ready if demonstrating live `CSV Upload` + `Column Mapping`.
- [ ] **Honest Framing:** Explicitly state:
  - Sensor faults are **software-simulated** on real UCI Hydraulic measurements.
  - Native `profile.txt` labels are **equipment-condition** states, not sensor-fault labels.
  - `CE, CP, SE` virtual channels are excluded (`D012`).
  - Paderborn external validation is **schema-compatible synthetic testing**, not real `.mat` bearing data.
  - VEYRA is a **research prototype**, not safety-certified for industrial deployment.
- [ ] **Offline Backup:** Keep `experiments/results/p29/final_demo_rehearsal.json` and `experiments/results/p27/p27_demo_stages.json` open as backup evidence if needed.
