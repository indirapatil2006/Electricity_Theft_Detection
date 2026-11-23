
import pandas as pd
import matplotlib.pyplot as plt

# Step 1: Read the electricity dataset
data = pd.read_csv("dataset/electricity_data.csv")

# Step 2: Display the dataset
print("Electricity Consumption Data:")
print(data)

# Step 3: Calculate average electricity consumption
average = data["Electricity_Consumption"].mean()

print("\nAverage Electricity Consumption:", average, "kWh")

# Step 4: Calculate the detection threshold (70% of average)
threshold = average * 0.70

print("Detection Threshold:", round(threshold, 2), "kWh")

# Step 5: Identify unusual electricity consumption
data["Status"] = data["Electricity_Consumption"].apply(
    lambda x: "Unusual" if x < threshold else "Normal"
)

# Step 6: Display detection results
print("\nElectricity Theft Detection Results:")
print(data)

# Step 7: Separate unusual consumption records
unusual = data[data["Status"] == "Unusual"]

print("\nUnusual Electricity Consumption Records:")
print(unusual)

# Step 8: Create a graph
plt.figure(figsize=(10, 5))

# Plot daily electricity consumption
plt.plot(
    data["Date"],
    data["Electricity_Consumption"],
    marker="o",
    label="Electricity Consumption"
)

# Highlight unusual consumption in red
plt.scatter(
    unusual["Date"],
    unusual["Electricity_Consumption"],
    color="red",
    s=100,
    label="Unusual Consumption"
)

# Add graph title and labels
plt.title("Daily Electricity Consumption - Store A")
plt.xlabel("Date")
plt.ylabel("Electricity Consumption (kWh)")

# Rotate date labels
plt.xticks(rotation=45)

# Display legend and grid
plt.legend()
plt.grid(True)

# Adjust graph layout
plt.tight_layout()

# Display the graph
plt.show()
