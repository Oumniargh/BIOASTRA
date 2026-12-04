from app.services.preprocessing import prepare_hourly_data

hourly = prepare_hourly_data("data/clean/biometrics_clean.csv")
print(hourly.shape)
print(hourly.head())
print(hourly.isna().sum())