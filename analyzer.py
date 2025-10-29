import pandas as pd
import numpy as np
from textblob import TextBlob
from typing import Dict, List, Any, Tuple
import statistics

class ProductAnalyzer:
    def __init__(self):
        self.thresholds = {
            'high_return_rate': 0.15,  # 15%
            'low_rating': 3.5,
            'high_refund_rate': 0.10,  # 10%
            'gmv_decline_threshold': 0.20  # 20% decline
        }
    
    def analyze_product(self, product_data: Dict[str, Any]) -> Dict[str, Any]:
        """Comprehensive analysis of a single product"""
        asin = product_data['asin']
        product_name = product_data['product']
        
        # Calculate metrics
        metrics = self._calculate_metrics(product_data)
        
        # Detect issues
        issues = self._detect_issues(metrics, product_data)
        
        # Calculate performance score
        performance_score = self._calculate_performance_score(metrics)
        
        # Sentiment analysis
        sentiment_analysis = self._analyze_sentiment(product_data['reviews'])
        
        return {
            'asin': asin,
            'product': product_name,
            'metrics': metrics,
            'issues': issues,
            'performance_score': performance_score,
            'sentiment_analysis': sentiment_analysis,
            'recommendations': self._generate_recommendations(issues, metrics)
        }
    
    def _calculate_metrics(self, product_data: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate all key metrics for a product"""
        sales_data = product_data['sales']
        reviews_data = product_data['reviews']
        returns_data = product_data['returns']
        
        # Sales metrics
        total_units_sold = sum([s['units_sold'] for s in sales_data])
        total_gmv = sum([s['gmv'] for s in sales_data])
        total_refunds = sum([s['refunds'] for s in sales_data])
        avg_gmv_per_unit = total_gmv / total_units_sold if total_units_sold > 0 else 0
        
        # GMV trends
        gmv_by_week = [s['gmv'] for s in sorted(sales_data, key=lambda x: x['week'])]
        gmv_trend = self._calculate_trend(gmv_by_week)
        
        # Return metrics
        total_returns = sum([r['count'] for r in returns_data])
        return_rate = total_returns / total_units_sold if total_units_sold > 0 else 0
        
        # Refund metrics
        refund_rate = total_refunds / total_units_sold if total_units_sold > 0 else 0
        
        # Review metrics
        ratings = [r['rating'] for r in reviews_data]
        avg_rating = statistics.mean(ratings) if ratings else 0
        rating_distribution = {i: ratings.count(i) for i in range(1, 6)}
        
        # Return reasons analysis
        return_reasons = {}
        for return_item in returns_data:
            reason = return_item['return_reason']
            count = return_item['count']
            return_reasons[reason] = return_reasons.get(reason, 0) + count
        
        return {
            'total_units_sold': total_units_sold,
            'total_gmv': total_gmv,
            'total_refunds': total_refunds,
            'total_returns': total_returns,
            'avg_gmv_per_unit': round(avg_gmv_per_unit, 2),
            'return_rate': round(return_rate, 3),
            'refund_rate': round(refund_rate, 3),
            'avg_rating': round(avg_rating, 2),
            'rating_distribution': rating_distribution,
            'gmv_trend': gmv_trend,
            'gmv_by_week': gmv_by_week,
            'return_reasons': return_reasons,
            'total_reviews': len(reviews_data)
        }
    
    def _calculate_trend(self, values: List[float]) -> str:
        """Calculate trend direction from a list of values"""
        if len(values) < 2:
            return "insufficient_data"
        
        # Simple trend calculation
        first_half = values[:len(values)//2]
        second_half = values[len(values)//2:]
        
        first_avg = statistics.mean(first_half)
        second_avg = statistics.mean(second_half)
        
        change_percent = (second_avg - first_avg) / first_avg if first_avg > 0 else 0
        
        if change_percent > 0.1:
            return "increasing"
        elif change_percent < -0.1:
            return "decreasing"
        else:
            return "stable"
    
    def _detect_issues(self, metrics: Dict[str, Any], product_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Detect issues based on metrics and thresholds"""
        issues = []
        
        # High return rate
        if metrics['return_rate'] > self.thresholds['high_return_rate']:
            issues.append({
                'severity': 'high' if metrics['return_rate'] > 0.25 else 'medium',
                'category': 'returns',
                'description': f"High return rate: {metrics['return_rate']:.1%}",
                'metric': 'return_rate',
                'value': metrics['return_rate']
            })
        
        # Low rating
        if metrics['avg_rating'] < self.thresholds['low_rating']:
            issues.append({
                'severity': 'high' if metrics['avg_rating'] < 2.5 else 'medium',
                'category': 'reviews',
                'description': f"Low average rating: {metrics['avg_rating']:.1f}/5",
                'metric': 'avg_rating',
                'value': metrics['avg_rating']
            })
        
        # High refund rate
        if metrics['refund_rate'] > self.thresholds['high_refund_rate']:
            issues.append({
                'severity': 'high' if metrics['refund_rate'] > 0.20 else 'medium',
                'category': 'refunds',
                'description': f"High refund rate: {metrics['refund_rate']:.1%}",
                'metric': 'refund_rate',
                'value': metrics['refund_rate']
            })
        
        # Declining GMV trend
        if metrics['gmv_trend'] == 'decreasing':
            issues.append({
                'severity': 'medium',
                'category': 'sales',
                'description': "Declining GMV trend over time",
                'metric': 'gmv_trend',
                'value': metrics['gmv_trend']
            })
        
        # Top return reasons
        if metrics['return_reasons']:
            top_reason = max(metrics['return_reasons'].items(), key=lambda x: x[1])
            if top_reason[1] > 3:  # More than 3 returns for same reason
                issues.append({
                    'severity': 'medium',
                    'category': 'quality',
                    'description': f"Frequent returns due to: {top_reason[0]} ({top_reason[1]} cases)",
                    'metric': 'top_return_reason',
                    'value': top_reason
                })
        
        return issues
    
    def _calculate_performance_score(self, metrics: Dict[str, Any]) -> int:
        """Calculate overall performance score (0-100)"""
        score = 100
        
        # Deduct points for issues
        if metrics['return_rate'] > 0.15:
            score -= min(30, metrics['return_rate'] * 200)
        
        if metrics['avg_rating'] < 3.5:
            score -= (3.5 - metrics['avg_rating']) * 20
        
        if metrics['refund_rate'] > 0.10:
            score -= min(20, metrics['refund_rate'] * 200)
        
        if metrics['gmv_trend'] == 'decreasing':
            score -= 15
        
        return max(0, int(score))
    
    def _analyze_sentiment(self, reviews: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze sentiment of review texts"""
        if not reviews:
            return {'positive': 0, 'neutral': 0, 'negative': 0, 'avg_sentiment': 0}
        
        sentiments = []
        sentiment_counts = {'positive': 0, 'neutral': 0, 'negative': 0}
        
        for review in reviews:
            text = review['review_text']
            blob = TextBlob(text)
            polarity = blob.sentiment.polarity
            
            sentiments.append(polarity)
            
            if polarity > 0.1:
                sentiment_counts['positive'] += 1
            elif polarity < -0.1:
                sentiment_counts['negative'] += 1
            else:
                sentiment_counts['neutral'] += 1
        
        return {
            'positive': sentiment_counts['positive'],
            'neutral': sentiment_counts['neutral'],
            'negative': sentiment_counts['negative'],
            'avg_sentiment': round(statistics.mean(sentiments), 3) if sentiments else 0
        }
    
    def _generate_recommendations(self, issues: List[Dict[str, Any]], metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate actionable recommendations based on issues"""
        recommendations = []
        
        for issue in issues:
            if issue['category'] == 'returns':
                if 'Late delivery' in str(issue.get('value', '')):
                    recommendations.append({
                        'priority': 'high' if issue['severity'] == 'high' else 'medium',
                        'action': 'Improve logistics partnerships and delivery tracking',
                        'category': 'logistics'
                    })
                elif 'Defective' in str(issue.get('value', '')) or 'Damaged' in str(issue.get('value', '')):
                    recommendations.append({
                        'priority': 'high' if issue['severity'] == 'high' else 'medium',
                        'action': 'Enhance quality control and review packaging standards',
                        'category': 'quality'
                    })
                elif 'Wrong' in str(issue.get('value', '')) or 'mismatch' in str(issue.get('value', '')):
                    recommendations.append({
                        'priority': 'medium',
                        'action': 'Improve product images, descriptions, and size charts',
                        'category': 'product_info'
                    })
            
            elif issue['category'] == 'reviews':
                recommendations.append({
                    'priority': 'high' if issue['severity'] == 'high' else 'medium',
                    'action': 'Investigate product-market fit and review product descriptions',
                    'category': 'product_development'
                })
            
            elif issue['category'] == 'refunds':
                recommendations.append({
                    'priority': 'high' if issue['severity'] == 'high' else 'medium',
                    'action': 'Review return policy and customer service processes',
                    'category': 'customer_service'
                })
            
            elif issue['category'] == 'sales':
                recommendations.append({
                    'priority': 'medium',
                    'action': 'Consider pricing adjustments or promotional campaigns',
                    'category': 'pricing'
                })
        
        return recommendations
    
    def analyze_all_products(self, products_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze all products and return summary"""
        results = []
        
        for product in products_data:
            analysis = self.analyze_product(product)
            results.append(analysis)
        
        # Sort by performance score (ascending - worst first)
        results.sort(key=lambda x: x['performance_score'])
        
        # Calculate summary statistics
        total_products = len(results)
        avg_performance = statistics.mean([r['performance_score'] for r in results])
        
        # Count issues by severity
        issue_counts = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0}
        for result in results:
            for issue in result['issues']:
                issue_counts[issue['severity']] += 1
        
        return {
            'products': results,
            'summary': {
                'total_products': total_products,
                'avg_performance_score': round(avg_performance, 1),
                'issue_counts': issue_counts,
                'worst_performing': results[0] if results else None,
                'best_performing': results[-1] if results else None
            }
        }

