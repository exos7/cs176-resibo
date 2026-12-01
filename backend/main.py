# import cv2
# import numpy as np
# from fastapi import FastAPI, File, HTTPException, UploadFile
# from fastapi.middleware.cors import CORSMiddleware
# from pydantic import BaseModel

# app = FastAPI(title="RESIBO API")

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
#     allow_methods=["*"],
#     allow_headers=["*"],
# )


# class Item(BaseModel):
#     name: str
#     price: float


# class ScanResult(BaseModel):
#     store: str | None = None
#     date: str | None = None
#     total: float | None = None
#     items: list[Item] = []


# @app.get("/health")
# def health():
#     return {"status": "ok"}


# @app.post("/scan", response_model=ScanResult)
# async def scan(file: UploadFile = File(...)):
#     data = await file.read()
#     image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
#     if image is None:
#         raise HTTPException(status_code=400, detail="Could not read the uploaded image.")

#     return ScanResult(
#         store="Sample Store",
#         date="2026-11-29",
#         total=245.00,
#         items=[
#             Item(name="Chickenjoy", price=99.00),
#             Item(name="Spaghetti", price=70.00),
#             Item(name="Iced Tea", price=76.00),
#         ],
#     )

import re
from contextlib import asynccontextmanager

import cv2
import numpy as np
import db
from fastapi import FastAPI, File, HTTPException, UploadFile, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from paddleocr import PaddleOCR
from pydantic import BaseModel

ocr: PaddleOCR | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ocr
    db.init_db()
    ocr = PaddleOCR(
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        enable_mkldnn=False,
    )
    yield


app = FastAPI(title="RESIBO API", lifespan=lifespan)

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
    id: int | None = None
    store: str | None = None
    date: str | None = None
    total: float | None = None
    category: str | None = None
    items: list[Item] = []


class ScanRecord(ScanResult):
    created_at: str
    raw_lines: list[str]

# ---------- OCR ----------
def run_ocr(image: np.ndarray) -> list[str]:
    """Return receipt text as rows, merging text on the same visual line."""
    res = ocr.predict(image)[0]
    texts, boxes = res["rec_texts"], res["rec_boxes"]  # boxes: [x1, y1, x2, y2]

    words = []
    for text, (x1, y1, x2, y2) in zip(texts, boxes):
        words.append({"text": text, "x": x1, "y": (y1 + y2) / 2, "h": y2 - y1})
    words.sort(key=lambda w: w["y"])

    rows: list[list[dict]] = []
    for w in words:
        if rows and abs(w["y"] - rows[-1][0]["y"]) < w["h"] * 0.6:
            rows[-1].append(w)
        else:
            rows.append([w])

    return [" ".join(w["text"] for w in sorted(r, key=lambda w: w["x"])) for r in rows]


# ---------- Parsing ----------
PRICE_RE = re.compile(r"(\d{1,3}(?:,\d{3})*(?:\.\d{2}))\s*$")
DATE_RE = re.compile(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})")
SKIP = ("subtotal", "change", "cash", "vat", "tax", "discount", "tendered")

CATEGORY_KEYWORDS = {
    "Groceries": ("grocery", "supermarket", "market", "produce", "bakery", "deli"),
    "Dining": ("restaurant", "cafe", "coffee", "fast food", "diner", "pizza", "burger"),
    "Pharmacy": ("pharmacy", "drugstore", "medicine", "drugs"),
    "Fuel": ("gas", "fuel", "petrol", "diesel", "station"),
    "Retail": ("mall", "department store", "retail", "shop", "store"),
    "Utilities": ("electric", "water", "internet", "phone", "utility", "bill"),
}


def detect_category(lines: list[str]) -> str | None:
    joined = " ".join(lines).lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(k in joined for k in keywords):
            return category
    return None


def parse_receipt(lines: list[str], category: str | None = None) -> ScanResult:
    store = lines[0] if lines else None
    date = None
    total = None
    items: list[Item] = []
    category_value = category

    for line in lines:
        low = line.lower()

        if date is None and (m := DATE_RE.search(line)):
            date = m.group(1)

        price_match = PRICE_RE.search(line)
        if not price_match:
            continue
        price = float(price_match.group(1).replace(",", ""))

        if "total" in low and "subtotal" not in low:
            total = price
        elif not any(k in low for k in SKIP):
            name = line[: price_match.start()].strip(" .:-x")
            if name:
                items.append(Item(name=name, price=price))

    return ScanResult(store=store, date=date, total=total, category=category_value, items=items)


# ---------- Routes ----------


@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/scan", response_model=ScanResult)
async def scan(file: UploadFile = File(...)):
    data = await file.read()
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="Could not read the uploaded image.")

    lines = await run_in_threadpool(run_ocr, image)
    result = parse_receipt(lines)
    category = detect_category(lines) or result.category
    result.category = category
    result.id = await run_in_threadpool(
        db.save_scan,
        file.filename,
        file.content_type,
        data,  # original uploaded bytes
        lines,
        result.model_dump(),
    )
    return result


@app.get("/scans")
def list_scans():
    return db.list_scans()


@app.delete("/scans/{scan_id}", status_code=204)
def delete_scan(scan_id: int):
    if not db.delete_scan(scan_id):
        raise HTTPException(status_code=404, detail="Scan not found.")
    return Response(status_code=204)


@app.put("/scans/{scan_id}", response_model=ScanRecord)
def update_scan(scan_id: int, result: ScanResult):
    if not db.update_scan(scan_id, result.model_dump(exclude={"id"})):
        raise HTTPException(status_code=404, detail="Scan not found.")
    record = db.get_scan(scan_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Scan not found.")
    return record


@app.get("/scans/{scan_id}", response_model=ScanRecord)
def get_scan(scan_id: int):
    rec = db.get_scan(scan_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Scan not found.")
    return rec


@app.get("/scans/{scan_id}/image")
def get_scan_image(scan_id: int):
    row = db.get_image(scan_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Scan not found.")
    return Response(content=row["image"], media_type=row["content_type"] or "image/jpeg")