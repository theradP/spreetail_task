from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from datetime import datetime
import json
import os
import shutil
from typing import Dict, Any, List

from data_loader import DataLoader
from analyzer import ProductAnalyzer
from file_validator import FileValidator
from database import init_database
from models import Product

app = FastAPI(title="GMV Product Analysis Dashboard", version="1.0.0")

# Configuration from environment variables
DATA_DIR = os.getenv("DATA_DIR", "data")
UPLOADS_DIR = os.getenv("UPLOADS_DIR", "data")
REPORTS_DIR = os.getenv("REPORTS_DIR", "data")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

# Initialize components
data_loader = DataLoader(DATA_DIR)
analyzer = ProductAnalyzer()
validator = FileValidator()

# Initialize database
init_database()

# Load data on startup
data_result = data_loader.load_all_data()
if not data_result['success']:
    print(f"Warning: Failed to load data: {data_result['error']}")
    products_data = []
else:
    # Use database data instead of JSON data
    products_data = data_loader.get_products_from_db()
    print(f"Loaded {len(products_data)} products from database on startup")

# Setup templates
templates = Jinja2Templates(directory="templates")

# Mount static files
if not os.path.exists("static"):
    os.makedirs("static")
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main dashboard page"""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/analysis")
async def get_complete_analysis():
    """Get complete analysis of all products with issues ranked"""
    if products_data:
        analysis_result = analyzer.analyze_all_products(products_data)
    else:
        analysis_result = []
    return analysis_result

@app.get("/api/charts/gmv-trends")
async def get_gmv_trends():
    """Get GMV trends data for all products"""
    trends_data = []
    
    for product in products_data:
        sales_data = sorted(product['sales'], key=lambda x: x['week'])
        weeks = [s['week'] for s in sales_data]
        gmv_values = [s['gmv'] for s in sales_data]
        
        trends_data.append({
            'asin': product['asin'],
            'product': product['product'],
            'weeks': weeks,
            'gmv': gmv_values
        })
    
    return {"trends": trends_data}

@app.get("/api/charts/comparison")
async def get_comparison_data():
    """Get product comparison metrics"""
    comparison_data = []
    
    for product in products_data:
        analysis = analyzer.analyze_product(product)
        metrics = analysis['metrics']
        
        comparison_data.append({
            'asin': product['asin'],
            'product': product['product'],
            'avg_rating': metrics['avg_rating'],
            'return_rate': metrics['return_rate'],
            'refund_rate': metrics['refund_rate'],
            'performance_score': analysis['performance_score'],
            'total_gmv': metrics['total_gmv'],
            'total_units_sold': metrics['total_units_sold']
        })
    
    return {"comparison": comparison_data}

@app.get("/api/charts/returns")
async def get_returns_data():
    """Get return reasons aggregated data"""
    returns_data = []
    
    for product in products_data:
        analysis = analyzer.analyze_product(product)
        return_reasons = analysis['metrics']['return_reasons']
        
        for reason, count in return_reasons.items():
            returns_data.append({
                'asin': product['asin'],
                'product': product['product'],
                'reason': reason,
                'count': count
            })
    
    return {"returns": returns_data}

@app.get("/api/charts/sentiment")
async def get_sentiment_data():
    """Get sentiment analysis data for all products"""
    sentiment_data = []
    
    for product in products_data:
        analysis = analyzer.analyze_product(product)
        sentiment = analysis['sentiment_analysis']
        
        sentiment_data.append({
            'asin': product['asin'],
            'product': product['product'],
            'positive': sentiment['positive'],
            'neutral': sentiment['neutral'],
            'negative': sentiment['negative'],
            'avg_sentiment': sentiment['avg_sentiment']
        })
    
    return {"sentiment": sentiment_data}

@app.get("/report", response_class=HTMLResponse)
async def generate_report(request: Request):
    """Generate and serve HTML report"""
    analysis_result = analyzer.analyze_all_products(products_data)
    
    # Generate chart data
    chart_data = {
        'gmv_trends': await get_gmv_trends(),
        'comparison': await get_comparison_data(),
        'returns': await get_returns_data(),
        'sentiment': await get_sentiment_data()
    }
    
    return templates.TemplateResponse("report.html", {
        "request": request,
        "analysis": analysis_result,
        "chart_data": chart_data,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })

@app.get("/report/download")
async def download_json_report():
    """Download JSON report"""
    analysis_result = analyzer.analyze_all_products(products_data)
    
    # Save to reports directory
    report_file = os.path.join(REPORTS_DIR, "gmv_analysis_report.json")
    with open(report_file, 'w') as f:
        json.dump(analysis_result, f, indent=2, default=str)
    
    return FileResponse(
        path=report_file,
        filename="gmv_analysis_report.json",
        media_type="application/json"
    )

@app.post("/api/upload")
async def upload_file(file_type: str = Form(...), file: UploadFile = File(...)):
    """Upload and validate a data file"""
# try:
    # Validate file type
    valid_types = ['sales_csv', 'returns_csv', 'reviews_csv', 'dataset_json']
    if file_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid file type. Must be one of: {', '.join(valid_types)}")
    
    # Validate file extension
    file_extension = file.filename.split('.')[-1].lower()
    expected_extensions = {
        'sales_csv': ['csv'],
        'returns_csv': ['csv'], 
        'reviews_csv': ['csv'],
        'dataset_json': ['json', 'txt']
    }
    
    if file_extension not in  expected_extensions[file_type]:
        raise HTTPException(status_code=400, detail=f"Invalid file extension. Expected .{expected_extensions[file_type]}")
    
    # Save uploaded file temporarily for validation
    temp_path = f"temp_{file.filename}"
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # Validate file
    validation_result = validator.validate_file(temp_path, file_type)
    
    if not validation_result['valid']:
        os.remove(temp_path)  # Clean up temp file
        return {
            'success': False,
            'error': validation_result['error'],
            'suggestions': validation_result.get('suggestions', {})
        }
    
    # Build timestamped filename and move uploaded file
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    base_names = {
        'sales_csv': 'sde2_sales',
        'returns_csv': 'sde2_returns',
        'reviews_csv': 'sde2_reviews',
        'dataset_json': 'sde2_merchtech_dataset'
    }
    prefix = base_names[file_type]
    # Preserve original extension
    ext = os.path.splitext(file.filename)[1].lower()
    final_name = f"{prefix}_{ts}{ext}"
    final_path = os.path.join(DATA_DIR, final_name)
    shutil.move(temp_path, final_path)

    # Ingest only this file type and refresh in-memory products
    data_loader.load_all_data(force_files=True, file_type=file_type)
    global products_data
    products_data = data_loader.get_products_from_db()
    
    return {
        'success': True,
        'message': validation_result['message'],
        'file_type': file_type,
        'row_count': validation_result.get('row_count', 0),
        'mapped_columns': validation_result.get('mapped_columns', {}),
        'saved_as': final_name,
        'products_count': len(products_data),
        'dashboard_reloaded': True
    }
    
# except Exception as e:
#     # Clean up temp file if it exists
#     if 'temp_path' in locals() and os.path.exists(temp_path):
#         os.remove(temp_path)
#     raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.post("/api/reload")
async def reload_data():
    """Reload data from files and refresh analysis"""
    global products_data
    
    try:
        # Reload data from files and save to database
        data_result = data_loader.load_all_data()
        
        if not data_result['success']:
            return {
                'success': False,
                'error': f"Failed to reload data: {data_result['error']}"
            }
        
        # Update global variables
        products_data = data_result['products']
        
        return {
            'success': True,
            'message': f"Data reloaded successfully. {len(products_data)} products loaded.",
            'products_count': len(products_data)
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f"Reload failed: {str(e)}"
        }

@app.put("/api/products/{asin}")
async def update_product(asin: str, product_data: Dict[str, Any]):
    """Update a single product by ASIN"""
    global products_data
    
    try:
        # Validate required fields
        if 'asin' not in product_data:
            product_data['asin'] = asin
        
        if product_data['asin'] != asin:
            raise HTTPException(status_code=400, detail="ASIN in URL must match ASIN in body")
        
        # Update in database
        success = data_loader.update_product_in_db(asin, product_data)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update product in database")
        
        # Refresh products data from database
        products_data = data_loader.get_products_from_db()
        
        # Get updated analysis for this product
        updated_product = next((p for p in products_data if p['asin'] == asin), None)
        if updated_product:
            analysis = analyzer.analyze_product(updated_product)
        else:
            analysis = None
        
        return {
            'success': True,
            'message': f"Product {asin} updated successfully",
            'analysis': analysis,
            'products_count': len(products_data)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Update failed: {str(e)}")

@app.put("/api/products")
async def update_products_batch(products_data_list: List[Dict[str, Any]]):
    """Update multiple products in batch"""
    global products_data
    
    try:
        # Validate input
        if not isinstance(products_data_list, list):
            raise HTTPException(status_code=400, detail="Request body must be a list of products")
        
        if not products_data_list:
            raise HTTPException(status_code=400, detail="Empty products list")
        
        # Validate each product has required fields
        for i, product_data in enumerate(products_data_list):
            if 'asin' not in product_data:
                raise HTTPException(status_code=400, detail=f"Product at index {i} missing 'asin' field")
        
        # Update in database
        success = data_loader.update_products_batch_in_db(products_data_list)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update products in database")
        
        # Refresh products data from database
        products_data = data_loader.get_products_from_db()
        
        # Get updated analysis for all products
        analysis_result = analyzer.analyze_all_products(products_data)
        
        return {
            'success': True,
            'message': f"Updated {len(products_data_list)} products successfully",
            'analysis': analysis_result,
            'products_count': len(products_data)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Batch update failed: {str(e)}")

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "products_loaded": len(products_data)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)

