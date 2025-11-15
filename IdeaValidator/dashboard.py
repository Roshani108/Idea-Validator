import streamlit as st
import sqlite3
import pandas as pd
import matplotlib.pyplot as plt

st.title("IdeaValidator PRO Dashboard")
conn = sqlite3.connect('users.db')
df = pd.read_sql('SELECT idea, viability, demand, risk, created_at FROM reports ORDER BY created_at DESC', conn)

st.dataframe(df)

fig, ax = plt.subplots()
ax.hist(df['viability'], bins=10, color='#6366f1', alpha=0.8)
ax.set_title("Viability Distribution")
ax.set_xlabel("Viability Score")
ax.set_ylabel("Count")
st.pyplot(fig)