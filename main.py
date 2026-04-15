from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import os
from pathlib import Path
from datetime import datetime, timedelta
import json
from typing import Optional
from database import Database
from ocr_processor import OCRProcessor
from camera_handler import CameraHandler
from export_handler import ExportHandler
from analytics import Analytics
from search_advanced import AdvancedSearch

# Initialize FastAPI app
app = FastAPI(
    title="LEECTURADEPLACAS API",
    description="License Plate Reader with OCR and Database Integration",
    version="1.0.0"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/templates", StaticFiles(directory="templates"), name="templates")

# Initialize modules
db = Database()
ocr = OCRProcessor()
camera = CameraHandler()
export = ExportHandler()
analytics = Analytics(db)
search = AdvancedSearch(db)

# Initialize database
db.init_db()

# ==================== HOME ENDPOINT ====================
@app.get("/")
async def read_root():
    """Root endpoint - returns API info"""
    return {
        "name": "LEECTURADEPLACAS",
        "version": "1.0.0",
        "description": "License Plate Reader with OCR",
        "endpoints": {
            "camera": "/camera",
            "dashboard": "/analytics/dashboard",
            "search": "/search",
            "upload": "/upload",
            "export": "/export/csv"
        }
    }

# ==================== UPLOAD ENDPOINT ====================
@app.post("/upload")
async def upload_plate_image(file: UploadFile = File(...)):
    """Upload and process plate image"""
    try:
        # Save uploaded file
        upload_dir = Path("uploads")
        upload_dir.mkdir(exist_ok=True)
        
        file_path = upload_dir / file.filename
        with open(file_path, "wb") as f:
            f.write(await file.read())
        
        # Process with OCR
        result = ocr.process_image(str(file_path))
        
        if result["success"]:
            # Save to database
            db.save_plate_record(
                plate_number=result["plate"],
                confidence=result["confidence"],
                image_path=str(file_path)
            )
            return {
                "success": True,
                "plate": result["plate"],
                "confidence": result["confidence"],
                "timestamp": datetime.now().isoformat()
            }
        else:
            return {"success": False, "error": "No plate detected"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==================== CAMERA ENDPOINTS ====================
@app.get("/camera")
async def camera_page():
    """Return camera HTML page"""
    with open("templates/camera.html", "r") as f:
        return f.read()

@app.get("/video_feed")
async def video_feed():
    """Stream video feed"""
    return StreamingResponse(camera.get_frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.post("/capture")
async def capture_frame():
    """Capture frame from camera and detect plate"""
    try:
        frame = camera.capture_frame()
        result = ocr.process_image(frame)
        
        if result["success"]:
            db.save_plate_record(
                plate_number=result["plate"],
                confidence=result["confidence"],
                image_path="camera_capture"
            )
            return {
                "success": True,
                "plate": result["plate"],
                "confidence": result["confidence"]
            }
        return {"success": False, "error": "No plate detected"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==================== EXPORT ENDPOINTS ====================
@app.get("/export/csv")
async def export_csv():
    """Export all records to CSV"""
    try:
        records = db.get_all_records()
        csv_file = export.to_csv(records)
        return FileResponse(csv_file, filename=f"plates_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/export/excel")
async def export_excel():
    """Export all records to Excel"""
    try:
        records = db.get_all_records()
        excel_file = export.to_excel(records)
        return FileResponse(excel_file, filename=f"plates_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/export/pdf")
async def export_pdf():
    """Export all records to PDF"""
    try:
        records = db.get_all_records()
        pdf_file = export.to_pdf(records)
        return FileResponse(pdf_file, filename=f"plates_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ==================== ANALYTICS ENDPOINTS ====================
@app.get("/analytics/stats")
async def get_stats():
    """Get general statistics"""
    try:
        stats = analytics.get_general_stats()
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/analytics/daily")
async def get_daily_stats(days: int = 30):
    """Get daily statistics"""
    try:
        stats = analytics.get_daily_stats(days)
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/analytics/dashboard")
async def analytics_dashboard():
    """Return analytics dashboard HTML"""
    with open("templates/dashboard.html", "r") as f:
        return f.read()

# ==================== SEARCH ENDPOINTS ====================
@app.get("/search")
async def search_page():
    """Return search HTML page"""
    with open("templates/search_advanced.html", "r") as f:
        return f.read()

@app.post("/search/advanced")
async def advanced_search(
    plate_number: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    confidence_min: Optional[float] = None,
    confidence_max: Optional[float] = None
):
    """Perform advanced search with filters"""
    try:
        results = search.search(
            plate_number=plate_number,
            date_from=date_from,
            date_to=date_to,
            confidence_min=confidence_min,
            confidence_max=confidence_max
        )
        return {"success": True, "results": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/search/plate/{plate}")
async def search_by_plate(plate: str):
    """Search by plate number"""
    try:
        results = search.search_by_plate(plate)
        return {"success": True, "plate": plate, "results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/records")
async def get_all_records():
    """Get all plate records"""
    try:
        records = db.get_all_records()
        return {"success": True, "records": records, "count": len(records)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/record/{record_id}")
async def delete_record(record_id: int):
    """Delete a plate record"""
    try:
        db.delete_record(record_id)
        return {"success": True, "message": "Record deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)