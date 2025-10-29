# GMV Product Analysis Dashboard - Getting Started

## Overview
A FastAPI-based web application for analyzing product performance using GMV (Gross Merchandise Value) data with interactive charts, file upload capabilities, and database-backed product management. The system now includes SQLAlchemy models for persistent data storage and REST API endpoints for updating product data.

## Architecture
- **Backend**: FastAPI with SQLAlchemy ORM
- **Database**: SQLite (spreetail.db)
- **Frontend**: HTML templates with Plotly.js charts
- **Data Models**: Product, Review, WeeklySale, Return with proper relationships
- **Analysis**: Real-time product performance analysis with sentiment analysis

## Prerequisites
- Python 3.11+
- pip package manager

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Application
```bash
python main.py
```

The application will:
- Initialize the SQLite database (`spreetail.db`)
- Load existing data from CSV/JSON files in the `data/` directory
- Start the FastAPI server on `http://localhost:8000`

### 3. Access the Dashboard
- **Main Dashboard**: http://localhost:8000
- **API Health Check**: http://localhost:8000/api/health
- **Analysis API**: http://localhost:8000/api/analysis

## Key Features

### Database Models
- **Product**: Core product information (ASIN, name)
- **Review**: Customer reviews with ratings and sentiment analysis
- **WeeklySale**: Weekly sales data (units sold, GMV, refunds)
- **Return**: Return reasons and counts

### API Endpoints

#### Data Management
- `GET /api/analysis` - Get complete product analysis
- `POST /api/upload` - Upload CSV/JSON data files
- `POST /api/reload` - Reload data from files

#### Product Updates (New)
- `PUT /api/products/{asin}` - Update single product
- `PUT /api/products` - Batch update multiple products

#### Example: Update Single Product
```bash
curl -X PUT "http://localhost:8000/api/products/ASIN-1000" \
  -H "Content-Type: application/json" \
  -d '{
    "product_name": "Updated Product Name",
    "reviews": [{"review_text": "Great product!", "rating": 5}],
    "sales": [{"week": 1, "units_sold": 10, "gmv": 500, "refunds": 0}],
    "returns": [{"return_reason": "No issues", "count": 0}]
  }'
```

### Data Files
Place your data files in the `data/` directory:
- `sde2_sales.csv` - Sales data (asin, week, units_sold, gmv, refunds)
- `sde2_returns.csv` - Returns data (asin, return_reason, count)
- `sde2_reviews.csv` - Reviews data (asin, review_text, rating)
- `sde2_merchtech_dataset.txt` - Product dataset (JSON format)

## Development

### Project Structure
```
spreetail/
├── main.py              # FastAPI application
├── models.py            # SQLAlchemy database models
├── database.py          # Database configuration
├── data_loader.py       # Data loading and database operations
├── analyzer.py          # Product analysis logic
├── file_validator.py    # File validation and mapping
├── requirements.txt     # Python dependencies
├── spreetail.db         # SQLite database (auto-created)
├── data/               # Data files directory
├── templates/          # HTML templates
└── static/            # Static assets
```

### Key Components
- **DataLoader**: Handles CSV/JSON loading and database persistence
- **ProductAnalyzer**: Performs comprehensive product analysis
- **FileValidator**: Validates uploaded files with flexible column mapping
- **Database Models**: SQLAlchemy models with relationships and data conversion

### Database Operations
- Data is automatically saved to database on startup and file uploads
- Updates via API endpoints modify database records
- Analysis always reflects current database state
- Automatic analysis refresh after data updates

## Troubleshooting

### Common Issues
1. **Port already in use**: Change port in `main.py` or kill existing process
2. **Database errors**: Delete `spreetail.db` to recreate with fresh schema
3. **File not found**: Ensure data files exist in `data/` directory
4. **Analysis not updating**: Check that data was saved to database successfully

### Logs
The application provides console output for:
- Database initialization status
- Data loading progress
- API request/response details
- Error messages and warnings

## Next Steps
- Upload your data files to the `data/` directory
- Access the dashboard to view analysis
- Use the API endpoints to update product data
- Generate reports via the web interface
