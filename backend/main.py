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

MAX_OCR_SIDE = 4000  # longest side in pixels; larger images are shrunk


def resize_for_ocr(image: np.ndarray, max_side: int = MAX_OCR_SIDE) -> np.ndarray:
    """Shrink very large photos so OCR runs faster. Smaller images are left as is."""
    h, w = image.shape[:2]
    longest = max(h, w)
    if longest <= max_side:
        return image
    scale = max_side / longest
    return cv2.resize(
        image,
        (round(w * scale), round(h * scale)),
        interpolation=cv2.INTER_AREA,  # best choice for shrinking
    )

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
# Lookarounds stop OCR noise like "11/06/264" from being read as a date
DATE_RE = re.compile(
    r"(?<!\d)(\d{1,2}[/-]\d{1,2}[/-](?:\d{4}|\d{2})|\d{4}[/-]\d{1,2}[/-]\d{1,2})(?!\d)"
)

# exclude lines with these keywords
EXCLUDE_KEYWORDS = (
    # totals and adjustments
    "subtotal", "amount due", "amount paid", "change", "tendered",
    "vat", "vatable", "vat-exempt", "tax", "discount", "disc", "sales", "rated",
    # payment methods
    "cash", "card", "debit", "credit", "visa", "mastercard", "jcb", "amex",
    "cheque", "online payment", "e-wallet", "ewallet",
    # e-wallets and payment apps
    "gcash", "g-cash", "g cash", "maya", "paymaya", "grabpay", "shopeepay",
    "coins.ph", "paypal",
    # banks
    "bpi", "bdo", "metrobank", "unionbank", "landbank", "pnb", "rcbc",
    "security bank", "chinabank", "eastwest", "bank",
    # delivery platforms
    "foodpanda", "grabfood",
)
EXCLUDE_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(k) for k in EXCLUDE_KEYWORDS) + r")\b",
    re.IGNORECASE,
)

# The frontend reads these category names from GET /categories.
# Order matters: the first category with a match wins.
CATEGORY_KEYWORDS = {
    "Groceries": (
        "grocery", "groceries", "supermarket", "puregold", "savemore",
        "walter mart", "sm supermarket", "sm hypermarket", "robinsons supermarket",
        "7-eleven", "7 eleven", "ministop", "uncle john's", "alfamart",
        "bakery", "produce", "vegetables", "fruits", "meat", "seafood",
        "rice", "poultry", "dairy", "canned goods", "market", "wet market",
    ),

    "Dining": (
        "restaurant", "cafe", "coffee", "jollibee", "mcdonald", "mcdonald's",
        "chowking", "mang inasal", "kfc", "greenwich", "starbucks",
        "pizza", "burger", "fast food", "diner", "foodpanda",
        "grabfood", "takeout", "takeaway", "food delivery",
        "milktea", "milk tea", "bakery", "dunkin", "bonchon",
        "taco bell", "subway", "wendy's", "pancake house",
        "restaurant bill", "food and beverage",
    ),

    "Housing": (
        "rent", "rental", "apartment", "condominium", "condo",
        "boarding house", "dormitory", "dorm", "landlord",
        "house payment", "mortgage", "property tax",
        "association dues", "condo dues", "maintenance fee",
        "home repair", "plumbing", "electrical repair",
        "carpentry", "hardware", "construction materials",
        "paint", "cement", "home improvement", "furniture",
        "appliance repair", "cleaning service",
    ),

    "Utilities": (
        "meralco", "maynilad", "manila water", "primewater",
        "pldt", "converge", "globe at home", "smart broadband",
        "electric", "electricity", "water bill", "water service",
        "internet", "wifi", "broadband", "utility bill",
        "electric bill", "monthly bill", "power bill",
        "internet bill", "water district", "electric cooperative",
        "cable tv", "subscription bill",
    ),

    "Transportation": (
        "petron", "shell", "caltex", "phoenix", "seaoil",
        "gasoline", "diesel", "unleaded", "fuel", "gas station",
        "grab", "joyride", "angkas", "move it", "taxi",
        "jeepney", "bus", "train", "lrt", "mrt", "p2p",
        "commute", "fare", "toll fee", "tollway", "autosweep",
        "easytrip", "parking fee", "parking", "transport",
        "tricycle", "uv express", "motorcycle taxi",
        "car wash", "vehicle repair", "automotive",
        "oil change", "tire", "car maintenance",
    ),

    "Leisure": (
        "movie", "cinema", "sm cinema", "ayala cinemas",
        "concert", "event ticket", "ticket", "karaoke",
        "videoke", "bowling", "arcade", "gaming",
        "steam", "playstation", "xbox", "nintendo",
        "netflix", "spotify", "disney+", "youtube premium",
        "subscription", "hobby", "sports", "badminton",
        "gym", "fitness", "travel", "hotel", "resort",
        "vacation", "theme park", "museum", "recreation",
        "shopping", "toys", "books", "entertainment",
        "recreational activity",
    ),

    "Health": (
        "pharmacy", "drugstore", "mercury drug", "watsons",
        "southstar", "rose pharmacy", "medicine", "medication",
        "prescription", "vitamins", "supplements",
        "hospital", "clinic", "doctor", "consultation",
        "medical", "dental", "dentist", "laboratory",
        "diagnostic", "blood test", "checkup", "check-up",
        "healthcare", "medical supplies", "first aid",
        "eyeglasses", "optical", "vision care",
        "therapy", "physical therapy",
    ),

    "Savings": (
        "savings", "deposit", "bank deposit", "time deposit",
        "emergency fund", "investment", "mutual fund",
        "stocks", "bonds", "mp2", "pag-ibig savings",
        "sss contribution", "retirement fund",
        "money transfer to savings", "fund transfer",
        "personal savings",
    ),

    "Retail": (
        "department store", "national book store", "uniqlo",
        "retail", "mall", "sm store", "robinsons department store",
        "miniso", "mr diy", "daiso", "h&m", "zara",
        "penshoppe", "bench", "watsons", "hardware store",
        "appliance store", "electronics", "gadgets",
        "clothing", "apparel", "shoes", "accessories",
        "school supplies", "office supplies",
    ),
}

def _has_keyword(text: str, keywords: tuple[str, ...]) -> bool:
    # Whole-word match so "shell" doesn't match "shellfish"
    return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keywords)


def detect_category(lines: list[str]) -> str | None:
    header = " ".join(lines[:5]).lower()  # store name and branch are near the top
    full = " ".join(lines).lower()
    for text in (header, full):
        for category, keywords in CATEGORY_KEYWORDS.items():
            if _has_keyword(text, keywords):
                return category
    return None


def parse_receipt(lines: list[str]) -> ScanResult:
    store = lines[0] if lines else None
    date = None
    total = None
    items: list[Item] = []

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
        elif not EXCLUDE_RE.search(line):
            name = line[: price_match.start()].strip(" .:-x")
            if name:
                items.append(Item(name=name, price=price))

    return ScanResult(
        store=store,
        date=date,
        total=total,
        category=detect_category(lines),
        items=items,
    )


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

    lines = await run_in_threadpool(run_ocr, resize_for_ocr(image))
    result = parse_receipt(lines)
    result.id = await run_in_threadpool(
        db.save_scan,
        file.filename,
        file.content_type,
        data,  # original uploaded bytes
        lines,
        result.model_dump(),
    )
    return result


@app.get("/categories")
def list_categories() -> list[str]:
    return list(CATEGORY_KEYWORDS)


@app.get("/budgets")
def get_budgets() -> dict[str, float]:
    return db.get_budgets()


@app.put("/budgets")
def set_budgets(budgets: dict[str, float | None]) -> dict[str, float]:
    if any(v is not None and v < 0 for v in budgets.values()):
        raise HTTPException(status_code=422, detail="Budgets cannot be negative.")
    return db.set_budgets(budgets)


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