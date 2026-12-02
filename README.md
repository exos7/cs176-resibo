# CS 176 Final Project
 
## RESIBO (Receipt Extraction and Smart Identification for Budget Optimization)
 
**Members:**
- Manuel Lucas Bumanglag
- Dale Sealtiel Flores
- Lian Nicoli Paulo
> This is our final project for CS 176: Computer Vision. This is a computer vision project that extracts information from receipts and stores them in a database to be shown in a dashboard for budget optimization.
 
**Tech stack:** SvelteKit (frontend), FastAPI + SQLite (backend), OpenCV and PaddleOCR (receipt reading).
 
## Installation Instructions
 
### Frontend
```bash
cd frontend
pnpm install
```
 
### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
 
The first run downloads the OCR models, so the first scan is slow.
 
## Usage Guide
 
1. Start the backend (from `backend/`, with the virtual environment active):
```bash
uvicorn main:app --reload --port 8000
```
2. Start the frontend (from `frontend/`):
```bash
pnpm dev
```
3. Open `http://localhost:5173`, upload or take a photo of a receipt, and click **Scan receipt**.
4. The app shows the extracted store, date, category, total and items, and saves the receipt.
5. Open the **Receipts** page (`/receipts`) to view saved receipts, edit any wrong details, or delete them.
Receipts and images are stored in a local SQLite file (`backend/resibo.db`), which is created automatically.
 
If the backend runs somewhere other than `http://localhost:8000`, set `PUBLIC_API_URL` in the frontend's `.env` file.
 
## Model details
 
- **Preprocessing:** OpenCV resizes large photos (longest side capped at 2000 px) before OCR.
- **OCR:** pre-trained PaddleOCR text detection and recognition models, with no additional training.
- **Parsing:** detected text is grouped into lines by position, then regex rules pick out the store, date, total and items. Payment methods and bank names (for example GCash or BPI) are excluded from the items.
- **Categories:** keyword matching on the store name and receipt text (Groceries, Dining, Pharmacy, Fuel, Retail, Utilities). Categories can be corrected in the edit form.
## Limitations and Future Improvements
 
**Limitations**
- The OCR isn't always able to get the correct information from receipt images.
- The spending categories are currently hard-coded.
- Scanning is fairly slow.

**Future improvements**
- Improve parsing of the detected text.
- Do additional training for the pre-trained OCR model.
- Implement the app as a phone app.
 
