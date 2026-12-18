import pandas as pd

df = pd.read_csv("data/sample/transactions.csv")

print(df)
print(df.head())
print(df.tail())
print(df.shape)
print(df.columns)
print(df.dtypes)
df.info()