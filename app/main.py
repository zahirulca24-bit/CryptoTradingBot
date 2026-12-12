from fastapi import FastAPI

app = FastAPI(title="CryptoTradingBot")


@app.get("/")
def root():
    return {"status": "ok", "service": "CryptoTradingBot"}


@app.get("/health")
def health():
    return {"status": "healthy"}
