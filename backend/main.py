import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="RESIBO API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Item(BaseModel):
    name: str
    price: float


class ScanResult(BaseModel):
    store: str | None = None
    date: str | None = None
    total: float | None = None
    items: list[Item] = []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/scan", response_model=ScanResult)
async def scan(file: UploadFile = File(...)):
    data = await file.read()
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="Could not read the uploaded image.")

    return ScanResult(
        store="Sample Store",
        date="2026-11-29",
        total=245.00,
        items=[
            Item(name="Chickenjoy", price=99.00),
            Item(name="Spaghetti", price=70.00),
            Item(name="Iced Tea", price=76.00),
        ],
    )
