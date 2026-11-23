
import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt

# Configure the dashboard
st.set_page_config(
    page_title="Electricity Theft Detection",
    page_icon="⚡",
    layout="wide"
)

# Dashboard title
st.title("⚡ Electricity Theft Detection System")
st.subheader("Electricity Consumption Analysis for Supermarkets")

# Load dataset
data = pd.read_csv("dataset/electricity_data.csv")

# Calculate average consumption
average = data["Electricity_Consumption"].mean()

# Calculate detection threshold
threshold = average * 0.70

# Identify unusual consumption
data["Status"] = data["Electricity_Consumption"].apply(
    lambda x: "Unusual" if x < threshold else "Normal"
)

# Calculate dashboard values
total_consumption = data["Electricity_Consumption"].sum()
unusual_count = (data["Status"] == "Unusual").sum()
normal_count = (data["Status"] == "Normal").sum()

# Display summary metrics
st.header("Electricity Consumption Summary")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Consumption", f"{total_consumption} kWh")
col2.metric("Average Consumption", f"{average:.2f} kWh")
col3.metric("Unusual Days", unusual_count)
col4.metric("Normal Days", normal_count)

# Display detection threshold
st.info(f"Detection threshold: {threshold:.2f} kWh")

# Display dataset
st.header("Electricity Consumption Records")
st.dataframe(data, use_container_width=True)

# Display unusual records
st.header("Unusual Consumption Records")

unusual = data[data["Status"] == "Unusual"]

if not unusual.empty:
    st.warning("Unusual electricity consumption detected!")
    st.dataframe(unusual, use_container_width=True)
else:
    st.success("No unusual consumption detected.")

# Create consumption graph
st.header("Daily Electricity Consumption Graph")

fig, ax = plt.subplots(figsize=(10, 5))

ax.plot(
    data["Date"],
    data["Electricity_Consumption"],
    marker="o",
    label="Electricity Consumption"
)

ax.scatter(
    unusual["Date"],
    unusual["Electricity_Consumption"],
    color="red",
    s=100,
    label="Unusual Consumption"
)

ax.set_xlabel("Date")
ax.set_ylabel("Electricity Consumption (kWh)")
ax.set_title("Daily Electricity Consumption - Store A")
ax.tick_params(axis="x", rotation=45)
ax.legend()
ax.grid(True)

fig.tight_layout()

st.pyplot(fig)

# Footer
st.caption(
    "Note: Unusual consumption indicates a potential anomaly, "
    "not confirmed electricity theft."
)
