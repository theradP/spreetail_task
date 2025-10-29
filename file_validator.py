import pandas as pd
import json
import re
from typing import Dict, List, Any, Tuple, Optional
from pathlib import Path

class FileValidator:
    """Flexible file validator with auto-mapping capabilities"""
    
    def __init__(self):
        # Define required columns for each file type
        self.required_columns = {
            'sales_csv': ['asin', 'week', 'units_sold', 'gmv', 'refunds'],
            'returns_csv': ['asin', 'return_reason', 'count'],
            'reviews_csv': ['asin', 'rating', 'review_text'],
            'dataset_json': ['products']  # JSON structure validation
        }
        
        # Column mapping patterns for flexible matching
        self.column_mappings = {
            'asin': ['asin', 'asins', 'product_id', 'id', 'sku'],
            'week': ['week', 'weeks', 'period', 'time_period'],
            'units_sold': ['units_sold', 'units', 'quantity', 'qty', 'units sold'],
            'gmv': ['gmv', 'revenue', 'sales', 'total_sales', 'gross_merchandise_value'],
            'refunds': ['refunds', 'refund', 'refund_amount', 'refunded'],
            'return_reason': ['return_reason', 'reason', 'return_reasons', 'return cause'],
            'count': ['count', 'quantity', 'qty', 'number', 'amount'],
            'rating': ['rating', 'ratings', 'score', 'stars', 'review_rating'],
            'review_text': ['review_text', 'review', 'text', 'comment', 'review_content']
        }
    
    def validate_file(self, file_path: str, file_type: str) -> Dict[str, Any]:
        """Validate a file and return validation results with column mapping"""
        try:
            if file_type == 'dataset_json':
                return self._validate_json(file_path)
            else:
                return self._validate_csv(file_path, file_type)
        except Exception as e:
            return {
                'valid': False,
                'error': f"File validation failed: {str(e)}",
                'mapped_columns': {},
                'original_columns': []
            }
    
    def _validate_csv(self, file_path: str, file_type: str) -> Dict[str, Any]:
        """Validate CSV file with flexible column mapping"""
        try:
            # Read CSV to get columns
            df = pd.read_csv(file_path)
            original_columns = df.columns.tolist()
            
            # Map columns to standard names
            mapped_columns = self._map_columns(original_columns, file_type)
            
            # Check if all required columns are present
            required = self.required_columns[file_type]
            missing_columns = [col for col in required if col not in mapped_columns.values()]
            
            if missing_columns:
                return {
                    'valid': False,
                    'error': f"Missing required columns: {', '.join(missing_columns)}",
                    'mapped_columns': mapped_columns,
                    'original_columns': original_columns,
                    'suggestions': self._suggest_column_mappings(original_columns, missing_columns)
                }
            
            # Validate data types and content
            validation_errors = self._validate_data_content(df, mapped_columns, file_type)
            
            if validation_errors:
                return {
                    'valid': False,
                    'error': f"Data validation errors: {'; '.join(validation_errors)}",
                    'mapped_columns': mapped_columns,
                    'original_columns': original_columns
                }
            
            return {
                'valid': True,
                'mapped_columns': mapped_columns,
                'original_columns': original_columns,
                'row_count': len(df),
                'message': f"File validated successfully. {len(df)} rows found."
            }
            
        except Exception as e:
            return {
                'valid': False,
                'error': f"CSV validation failed: {str(e)}",
                'mapped_columns': {},
                'original_columns': []
            }
    
    def _validate_json(self, file_path: str) -> Dict[str, Any]:
        """Validate JSON dataset file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Check if it has the required structure
            if not isinstance(data, dict):
                return {
                    'valid': False,
                    'error': "JSON file must contain a dictionary/object",
                    'mapped_columns': {},
                    'original_columns': []
                }
            
            if 'products' not in data:
                return {
                    'valid': False,
                    'error': "JSON file must contain a 'products' key",
                    'mapped_columns': {},
                    'original_columns': []
                }
            
            if not isinstance(data['products'], list):
                return {
                    'valid': False,
                    'error': "Products must be an array",
                    'mapped_columns': {},
                    'original_columns': []
                }
            
            # Validate product structure
            if data['products']:
                first_product = data['products'][0]
                required_fields = ['asin', 'product']
                missing_fields = [field for field in required_fields if field not in first_product]
                
                if missing_fields:
                    return {
                        'valid': False,
                        'error': f"Products missing required fields: {', '.join(missing_fields)}",
                        'mapped_columns': {},
                        'original_columns': []
                    }
            
            return {
                'valid': True,
                'mapped_columns': {'products': 'products'},
                'original_columns': ['products'],
                'row_count': len(data['products']),
                'message': f"JSON dataset validated successfully. {len(data['products'])} products found."
            }
            
        except json.JSONDecodeError as e:
            return {
                'valid': False,
                'error': f"Invalid JSON format: {str(e)}",
                'mapped_columns': {},
                'original_columns': []
            }
        except Exception as e:
            return {
                'valid': False,
                'error': f"JSON validation failed: {str(e)}",
                'mapped_columns': {},
                'original_columns': []
            }
    
    def _map_columns(self, original_columns: List[str], file_type: str) -> Dict[str, str]:
        """Map original column names to standard names"""
        mapped = {}
        required = self.required_columns[file_type]
        
        for original_col in original_columns:
            # Normalize column name for matching
            normalized = self._normalize_column_name(original_col)
            
            # Find matching standard column
            for standard_col in required:
                if standard_col in mapped.values():
                    continue
                    
                # Check if normalized column matches any pattern for this standard column
                patterns = self.column_mappings.get(standard_col, [standard_col])
                for pattern in patterns:
                    if self._columns_match(normalized, pattern):
                        mapped[original_col] = standard_col
                        break
        
        return mapped
    
    def _normalize_column_name(self, column_name: str) -> str:
        """Normalize column name for matching"""
        # Convert to lowercase and replace spaces/special chars with underscores
        normalized = re.sub(r'[^a-zA-Z0-9]', '_', column_name.lower())
        # Remove multiple underscores
        normalized = re.sub(r'_+', '_', normalized)
        # Remove leading/trailing underscores
        return normalized.strip('_')
    
    def _columns_match(self, normalized_col: str, pattern: str) -> bool:
        """Check if normalized column matches pattern"""
        pattern_normalized = self._normalize_column_name(pattern)
        return normalized_col == pattern_normalized or pattern_normalized in normalized_col
    
    def _validate_data_content(self, df: pd.DataFrame, mapped_columns: Dict[str, str], file_type: str) -> List[str]:
        """Validate data content and types"""
        errors = []
        
        # Check for empty dataframe
        if len(df) == 0:
            errors.append("File is empty")
            return errors
        
        # Validate specific columns based on file type
        if file_type == 'sales_csv':
            # Check numeric columns
            numeric_cols = ['units_sold', 'gmv', 'refunds']
            for col in numeric_cols:
                if col in mapped_columns.values():
                    original_col = next(k for k, v in mapped_columns.items() if v == col)
                    if not pd.api.types.is_numeric_dtype(df[original_col]):
                        errors.append(f"Column '{original_col}' must contain numeric data")
            
            # Check ASIN format (should be alphanumeric)
            if 'asin' in mapped_columns.values():
                asin_col = next(k for k, v in mapped_columns.items() if v == 'asin')
                if not df[asin_col].astype(str).str.match(r'^[A-Za-z0-9\-_]+$').all():
                    errors.append("ASIN column should contain alphanumeric values (letters, numbers, hyphens, underscores)")
        
        elif file_type == 'reviews_csv':
            # Check rating is numeric and between 1-5
            if 'rating' in mapped_columns.values():
                rating_col = next(k for k, v in mapped_columns.items() if v == 'rating')
                if not pd.api.types.is_numeric_dtype(df[rating_col]):
                    errors.append("Rating column must contain numeric data")
                elif not df[rating_col].between(1, 5).all():
                    errors.append("Rating values must be between 1 and 5")
        
        return errors
    
    def _suggest_column_mappings(self, original_columns: List[str], missing_columns: List[str]) -> Dict[str, List[str]]:
        """Suggest possible column mappings for missing columns"""
        suggestions = {}
        
        for missing_col in missing_columns:
            patterns = self.column_mappings.get(missing_col, [missing_col])
            possible_matches = []
            
            for orig_col in original_columns:
                normalized_orig = self._normalize_column_name(orig_col)
                for pattern in patterns:
                    pattern_normalized = self._normalize_column_name(pattern)
                    if pattern_normalized in normalized_orig or normalized_orig in pattern_normalized:
                        possible_matches.append(orig_col)
                        break
            
            if possible_matches:
                suggestions[missing_col] = possible_matches
        
        return suggestions
