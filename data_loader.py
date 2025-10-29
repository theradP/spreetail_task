import pandas as pd
import json
from typing import Dict, List, Any, Optional
import os
from file_validator import FileValidator
from database import get_session, close_session
from models import Product, Review, WeeklySale, Return
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
import glob


class DataLoader:
    def __init__(self, data_dir: str = None):
        self.data_dir = data_dir or os.getenv("DATA_DIR", ".")
        self.reviews_df = None
        self.returns_df = None
        self.sales_df = None
        self.products_data = None
        self.validator = FileValidator()
        
    def load_all_data(self, force_files: bool = False, file_type: Optional[str] = None) -> Dict[str, Any]:
        """Load and merge data.
        - When file_type is provided, ingest only that domain from its latest file.
        - When force_files=True and file_type is None, ingest latest for all domains.
        - Otherwise, return DB data if present without reading files.
        """
        try:
            # DB-first if not forcing file read and no specific file_type ingestion
            if not force_files and file_type is None:
                existing_products = self.get_products_from_db()
                if existing_products:
                    return {
                        'success': True,
                        'products': existing_products
                    }

            # If a specific file type is requested, ingest only that type
            if file_type is not None:
                latest = self.resolve_latest_file(file_type)
                if latest:
                    self._ingest_by_type(file_type, latest)
                # Always return current DB state
                return {
                    'success': True,
                    'products': self.get_products_from_db()
                }

            # Load CSV files with column mapping
            self.reviews_df = self._load_csv_with_mapping(os.path.join(self.data_dir, 'sde2_reviews.csv'), 'reviews_csv')
            self.returns_df = self._load_csv_with_mapping(os.path.join(self.data_dir, 'sde2_returns.csv'), 'returns_csv')
            self.sales_df = self._load_csv_with_mapping(os.path.join(self.data_dir, 'sde2_sales.csv'), 'sales_csv')
            
            # Load JSON dataset
            with open(os.path.join(self.data_dir, 'sde2_merchtech_dataset.txt'), 'r') as f:
                self.products_data = json.load(f)
            
            # Full ingest path (latest files for each domain)
            sales_path = self.resolve_latest_file('sales_csv')
            returns_path = self.resolve_latest_file('returns_csv')
            reviews_path = self.resolve_latest_file('reviews_csv')
            dataset_path = self.resolve_latest_file('dataset_json')

            # Read CSVs into memory for merged view and also persist via ingesters
            if reviews_path:
                self.reviews_df = self._load_csv_with_mapping(reviews_path, 'reviews_csv')
            else:
                self.reviews_df = pd.DataFrame()
            if returns_path:
                self.returns_df = self._load_csv_with_mapping(returns_path, 'returns_csv')
            else:
                self.returns_df = pd.DataFrame()
            if sales_path:
                self.sales_df = self._load_csv_with_mapping(sales_path, 'sales_csv')
            else:
                self.sales_df = pd.DataFrame()
            # Load dataset if present
            self.products_data = {'products': []}
            if dataset_path:
                with open(dataset_path, 'r') as f:
                    self.products_data = json.load(f)

            # Build merged view
            merged_data = self._merge_data()

            # Persist to DB using domain-specific ingesters (dataset first for names)
            if dataset_path:
                self.ingest_dataset(dataset_path)
            if sales_path:
                self.ingest_sales_csv(sales_path)
            if reviews_path:
                self.ingest_reviews_csv(reviews_path)
            if returns_path:
                self.ingest_returns_csv(returns_path)

            return {
                'success': True,
                'products': self.get_products_from_db()
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _load_csv_with_mapping(self, file_path: str, file_type: str) -> pd.DataFrame:
        """Load CSV file and apply column mapping if needed"""
        try:
            # Load the CSV
            df = pd.read_csv(file_path)
            
            # Get column mapping from validator
            validation_result = self.validator.validate_file(file_path, file_type)
            
            if validation_result['valid'] and validation_result.get('mapped_columns'):
                # Apply column mapping
                mapped_columns = validation_result['mapped_columns']
                df = df.rename(columns=mapped_columns)
            
            return df
            
        except Exception as e:
            # If mapping fails, return original dataframe
            return pd.read_csv(file_path)
    
    def _merge_data(self) -> Dict[str, Any]:
        """Merge all data sources by ASIN (CSV + dataset)"""
        merged: Dict[str, Any] = {}

        # Collect ASINs from all available sources
        asins = set()
        if self.sales_df is not None and 'asin' in self.sales_df:
            asins.update(self.sales_df['asin'].astype(str).unique())
        if self.reviews_df is not None and 'asin' in self.reviews_df:
            asins.update(self.reviews_df['asin'].astype(str).unique())
        if self.returns_df is not None and 'asin' in self.returns_df:
            asins.update(self.returns_df['asin'].astype(str).unique())
        if self.products_data and 'products' in self.products_data:
            asins.update([p.get('asin') for p in self.products_data['products'] if 'asin' in p])

        # Build quick index for dataset by asin
        dataset_index: Dict[str, Any] = {}
        if self.products_data and 'products' in self.products_data:
            for p in self.products_data['products']:
                dataset_index[p['asin']] = p
        
        for asin in asins:
            # CSV slices
            csv_sales = []
            csv_reviews = []
            csv_returns = []

            if self.sales_df is not None and 'asin' in self.sales_df:
                csv_sales = self.sales_df[self.sales_df['asin'] == asin].to_dict('records')
            if self.reviews_df is not None and 'asin' in self.reviews_df:
                csv_reviews = self.reviews_df[self.reviews_df['asin'] == asin].to_dict('records')
            if self.returns_df is not None and 'asin' in self.returns_df:
                csv_returns = self.returns_df[self.returns_df['asin'] == asin].to_dict('records')

            # Dataset slices
            ds_product = dataset_index.get(asin, {})
            ds_name = ds_product.get('product', 'Unknown') if ds_product else 'Unknown'
            ds_sales = ds_product.get('sales', []) or []
            ds_reviews = ds_product.get('reviews', []) or []
            ds_returns = ds_product.get('returns', []) or []

            # Product name preference: dataset > fallback
            product_name = ds_name if ds_product else 'Unknown'

            # Merge reviews: simple concatenation (CSV first, then dataset), no dedup
            merged_reviews = []
            for r in (csv_reviews + ds_reviews):
                merged_reviews.append({
                    'asin': asin,
                    'review_text': r.get('review_text'),
                    'rating': int(r.get('rating', 0))
                })

            # Merge returns: aggregate counts by return_reason
            reason_to_count: Dict[str, int] = {}
            for r in (csv_returns + ds_returns):
                reason = r.get('return_reason')
                count_val = r.get('count', 0)
                try:
                    count = int(count_val)
                except (TypeError, ValueError):
                    count = 0
                if reason:
                    reason_to_count[reason] = reason_to_count.get(reason, 0) + count
            merged_returns = [
                {'asin': asin, 'return_reason': k, 'count': v}
                for k, v in reason_to_count.items()
            ]

            # Merge sales: aggregate by week (sum units_sold, gmv, refunds)
            week_to_sales: Dict[int, Dict[str, Any]] = {}
            for s in (csv_sales + ds_sales):
                try:
                    week = int(s.get('week', 0))
                except (TypeError, ValueError):
                    week = 0
                if week <= 0:
                    continue
                current = week_to_sales.get(week, {
                    'asin': asin,
                    'week': week,
                    'units_sold': 0,
                    'gmv': 0.0,
                    'refunds': 0.0
                })
                # Safe numeric accumulation
                try:
                    current['units_sold'] += int(s.get('units_sold', 0))
                except (TypeError, ValueError):
                    pass
                try:
                    current['gmv'] += float(s.get('gmv', 0.0))
                except (TypeError, ValueError):
                    pass
                try:
                    current['refunds'] += float(s.get('refunds', 0.0))
                except (TypeError, ValueError):
                    pass
                week_to_sales[week] = current

            merged_sales = sorted(week_to_sales.values(), key=lambda x: x['week'])
            
            merged[asin] = {
                'asin': asin,
                'product': product_name,
                'sales': merged_sales,
                'reviews': merged_reviews,
                'returns': merged_returns
            }
        
        return merged

    # ---------- Latest file resolution ----------
    def resolve_latest_file(self, file_type: str) -> Optional[str]:
        """Return the latest (timestamped) file path for a given file_type, or legacy static file if present."""
        patterns = {
            'sales_csv': [os.path.join(self.data_dir, 'sde2_sales_*.csv'), os.path.join(self.data_dir, 'sde2_sales.csv')],
            'returns_csv': [os.path.join(self.data_dir, 'sde2_returns_*.csv'), os.path.join(self.data_dir, 'sde2_returns.csv')],
            'reviews_csv': [os.path.join(self.data_dir, 'sde2_reviews_*.csv'), os.path.join(self.data_dir, 'sde2_reviews.csv')],
            'dataset_json': [
                os.path.join(self.data_dir, 'sde2_merchtech_dataset_*.json'),
                os.path.join(self.data_dir, 'sde2_merchtech_dataset_*.txt'),
                os.path.join(self.data_dir, 'sde2_merchtech_dataset.json'),
                os.path.join(self.data_dir, 'sde2_merchtech_dataset.txt'),
            ],
        }
        candidates: List[str] = []
        for pat in patterns.get(file_type, []):
            candidates.extend(glob.glob(pat))
        if not candidates:
            return None
        # Pick the most recently modified file
        candidates.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return candidates[0]

    # ---------- Domain-specific ingestion ----------
    def _ingest_by_type(self, file_type: str, path: str) -> None:
        if file_type == 'sales_csv':
            self.ingest_sales_csv(path)
        elif file_type == 'reviews_csv':
            self.ingest_reviews_csv(path)
        elif file_type == 'returns_csv':
            self.ingest_returns_csv(path)
        elif file_type == 'dataset_json':
            self.ingest_dataset(path)

    def _get_or_create_product(self, session: Session, asin: str, name: Optional[str] = None) -> Product:
        product = session.query(Product).filter_by(asin=asin).first()
        if not product:
            product = Product(asin=asin, product_name=name or 'Unknown')
            session.add(product)
            session.flush()
        else:
            if name and name != product.product_name:
                product.product_name = name
        return product

    def ingest_sales_csv(self, file_path: str) -> bool:
        """Replace sales domain for products present in CSV."""
        try:
            df = self._load_csv_with_mapping(file_path, 'sales_csv')
            session = get_session()
            try:
                for asin, group in df.groupby('asin'):
                    product = self._get_or_create_product(session, str(asin))
                    # Replace all sales rows for this product
                    session.query(WeeklySale).filter_by(product_id=product.id).delete()
                    for _, row in group.iterrows():
                        sale = WeeklySale(
                            product_id=product.id,
                            week=int(row['week']),
                            units_sold=int(row['units_sold']),
                            gmv=float(row['gmv']),
                            refunds=float(row['refunds'])
                        )
                        session.add(sale)
                session.commit()
                return True
            except SQLAlchemyError:
                session.rollback()
                raise
            finally:
                close_session(session)
        except Exception:
            return False

    def ingest_reviews_csv(self, file_path: str) -> bool:
        """Append reviews from CSV (no dedup)."""
        try:
            df = self._load_csv_with_mapping(file_path, 'reviews_csv')
            session = get_session()
            try:
                for _, row in df.iterrows():
                    asin = str(row['asin'])
                    product = self._get_or_create_product(session, asin)
                    review = Review(
                        product_id=product.id,
                        review_text=str(row['review_text']),
                        rating=int(row['rating'])
                    )
                    session.add(review)
                session.commit()
                return True
            except SQLAlchemyError:
                session.rollback()
                raise
            finally:
                close_session(session)
        except Exception:
            return False

    def ingest_returns_csv(self, file_path: str) -> bool:
        """Aggregate returns by reason and add to existing counts."""
        try:
            df = self._load_csv_with_mapping(file_path, 'returns_csv')
            session = get_session()
            try:
                # Aggregate by asin + reason
                for asin, group in df.groupby('asin'):
                    product = self._get_or_create_product(session, str(asin))
                    reason_to_count: Dict[str, int] = {}
                    for _, row in group.iterrows():
                        reason = str(row['return_reason'])
                        cnt = int(row['count'])
                        reason_to_count[reason] = reason_to_count.get(reason, 0) + cnt
                    # Insert aggregated returns as additive entries
                    for reason, cnt in reason_to_count.items():
                        ret = Return(
                            product_id=product.id,
                            return_reason=reason,
                            count=cnt
                        )
                        session.add(ret)
                session.commit()
                return True
            except SQLAlchemyError:
                session.rollback()
                raise
            finally:
                close_session(session)
        except Exception:
            return False

    def ingest_dataset(self, file_path: str) -> bool:
        """Ingest dataset: update product names, append reviews, aggregate returns, sum sales by week."""
        try:
            with open(file_path, 'r') as f:
                ds = json.load(f)
            products = ds.get('products', []) if isinstance(ds, dict) else []
            session = get_session()
            try:
                for item in products:
                    asin = item.get('asin')
                    if not asin:
                        continue
                    product = self._get_or_create_product(session, asin, item.get('product'))
                    # Reviews append
                    for r in item.get('reviews', []) or []:
                        if 'review_text' in r and 'rating' in r:
                            session.add(Review(
                                product_id=product.id,
                                review_text=str(r['review_text']),
                                rating=int(r['rating'])
                            ))
                    # Returns aggregate-add
                    reason_to_count: Dict[str, int] = {}
                    for r in item.get('returns', []) or []:
                        reason = r.get('return_reason')
                        if reason is None:
                            continue
                        reason_to_count[reason] = reason_to_count.get(reason, 0) + int(r.get('count', 0))
                    for reason, cnt in reason_to_count.items():
                        session.add(Return(
                            product_id=product.id,
                            return_reason=str(reason),
                            count=int(cnt)
                        ))
                    # Sales sum-by-week into replace rows for this product
                    week_to_vals: Dict[int, Dict[str, float]] = {}
                    for s in item.get('sales', []) or []:
                        week = int(s.get('week', 0))
                        if week <= 0:
                            continue
                        acc = week_to_vals.get(week, {'units_sold': 0, 'gmv': 0.0, 'refunds': 0.0})
                        acc['units_sold'] += int(s.get('units_sold', 0))
                        acc['gmv'] += float(s.get('gmv', 0.0))
                        acc['refunds'] += float(s.get('refunds', 0.0))
                        week_to_vals[week] = acc
                    # Replace sales rows for this product when dataset ingested
                    session.query(WeeklySale).filter_by(product_id=product.id).delete()
                    for week, vals in week_to_vals.items():
                        session.add(WeeklySale(
                            product_id=product.id,
                            week=week,
                            units_sold=int(vals['units_sold']),
                            gmv=float(vals['gmv']),
                            refunds=float(vals['refunds'])
                        ))
                session.commit()
                return True
            except SQLAlchemyError:
                session.rollback()
                raise
            finally:
                close_session(session)
        except Exception:
            return False
    
    def _save_to_database(self, merged_data: Dict[str, Any]) -> bool:
        """Save merged data to database"""
        session = get_session()
        try:
            for asin, product_data in merged_data.items():
                # Get or create product
                product = session.query(Product).filter_by(asin=asin).first()
                if not product:
                    product = Product(asin=asin, product_name=product_data['product'])
                    session.add(product)
                    session.flush()  # Get the ID
                else:
                    product.product_name = product_data['product']
                
                # Clear existing related data
                session.query(Review).filter_by(product_id=product.id).delete()
                session.query(WeeklySale).filter_by(product_id=product.id).delete()
                session.query(Return).filter_by(product_id=product.id).delete()
                
                # Add reviews
                for review_data in product_data['reviews']:
                    review = Review(
                        product_id=product.id,
                        review_text=review_data['review_text'],
                        rating=review_data['rating']
                    )
                    session.add(review)
                
                # Add sales
                for sale_data in product_data['sales']:
                    sale = WeeklySale(
                        product_id=product.id,
                        week=sale_data['week'],
                        units_sold=sale_data['units_sold'],
                        gmv=sale_data['gmv'],
                        refunds=sale_data['refunds']
                    )
                    session.add(sale)
                
                # Add returns
                for return_data in product_data['returns']:
                    return_record = Return(
                        product_id=product.id,
                        return_reason=return_data['return_reason'],
                        count=return_data['count']
                    )
                    session.add(return_record)
            
            session.commit()
            return True
            
        except SQLAlchemyError as e:
            session.rollback()
            print(f"Database error: {e}")
            return False
        finally:
            close_session(session)
    
    def get_products_from_db(self) -> List[Dict[str, Any]]:
        """Get all products from database in analyzer format"""
        session = get_session()
        try:
            from sqlalchemy.orm import joinedload
            products = session.query(Product).options(
                joinedload(Product.reviews),
                joinedload(Product.sales),
                joinedload(Product.returns)
            ).all()
            return [product.to_dict() for product in products]
        except SQLAlchemyError as e:
            print(f"Database error: {e}")
            return []
        finally:
            close_session(session)
    
    def update_product_in_db(self, asin: str, product_data: Dict[str, Any]) -> bool:
        """Update a single product in database"""
        session = get_session()
        try:
            # Get or create product
            product = session.query(Product).filter_by(asin=asin).first()
            if not product:
                product = Product(asin=asin, product_name=product_data.get('product_name', 'Unknown'))
                session.add(product)
                session.flush()
            else:
                if 'product_name' in product_data:
                    product.product_name = product_data['product_name']
            
            # Clear existing related data
            session.query(Review).filter_by(product_id=product.id).delete()
            session.query(WeeklySale).filter_by(product_id=product.id).delete()
            session.query(Return).filter_by(product_id=product.id).delete()
            
            # Add new data
            if 'reviews' in product_data:
                for review_data in product_data['reviews']:
                    review = Review(
                        product_id=product.id,
                        review_text=review_data['review_text'],
                        rating=review_data['rating']
                    )
                    session.add(review)
            
            if 'sales' in product_data:
                for sale_data in product_data['sales']:
                    sale = WeeklySale(
                        product_id=product.id,
                        week=sale_data['week'],
                        units_sold=sale_data['units_sold'],
                        gmv=sale_data['gmv'],
                        refunds=sale_data['refunds']
                    )
                    session.add(sale)
            
            if 'returns' in product_data:
                for return_data in product_data['returns']:
                    return_record = Return(
                        product_id=product.id,
                        return_reason=return_data['return_reason'],
                        count=return_data['count']
                    )
                    session.add(return_record)
            
            session.commit()
            return True
            
        except SQLAlchemyError as e:
            session.rollback()
            print(f"Database error: {e}")
            return False
        finally:
            close_session(session)
    
    def update_products_batch_in_db(self, products_data: List[Dict[str, Any]]) -> bool:
        """Update multiple products in database"""
        session = get_session()
        try:
            for product_data in products_data:
                asin = product_data['asin']
                
                # Get or create product
                product = session.query(Product).filter_by(asin=asin).first()
                if not product:
                    product = Product(asin=asin, product_name=product_data.get('product_name', 'Unknown'))
                    session.add(product)
                    session.flush()
                else:
                    if 'product_name' in product_data:
                        product.product_name = product_data['product_name']
                
                # Clear existing related data
                session.query(Review).filter_by(product_id=product.id).delete()
                session.query(WeeklySale).filter_by(product_id=product.id).delete()
                session.query(Return).filter_by(product_id=product.id).delete()
                
                # Add new data
                if 'reviews' in product_data:
                    for review_data in product_data['reviews']:
                        review = Review(
                            product_id=product.id,
                            review_text=review_data['review_text'],
                            rating=review_data['rating']
                        )
                        session.add(review)
                
                if 'sales' in product_data:
                    for sale_data in product_data['sales']:
                        sale = WeeklySale(
                            product_id=product.id,
                            week=sale_data['week'],
                            units_sold=sale_data['units_sold'],
                            gmv=sale_data['gmv'],
                            refunds=sale_data['refunds']
                        )
                        session.add(sale)
                
                if 'returns' in product_data:
                    for return_data in product_data['returns']:
                        return_record = Return(
                            product_id=product.id,
                            return_reason=return_data['return_reason'],
                            count=return_data['count']
                        )
                        session.add(return_record)
            
            session.commit()
            return True
            
        except SQLAlchemyError as e:
            session.rollback()
            print(f"Database error: {e}")
            return False
        finally:
            close_session(session)
