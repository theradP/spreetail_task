from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()

class Product(Base):
    __tablename__ = 'products'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    asin = Column(String(50), unique=True, nullable=False, index=True)
    product_name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    reviews = relationship("Review", back_populates="product", cascade="all, delete-orphan")
    sales = relationship("WeeklySale", back_populates="product", cascade="all, delete-orphan")
    returns = relationship("Return", back_populates="product", cascade="all, delete-orphan")
    
    def to_dict(self):
        """Convert to dictionary format expected by analyzer"""
        return {
            'asin': self.asin,
            'product': self.product_name,
            'reviews': [review.to_dict() for review in self.reviews],
            'sales': [sale.to_dict() for sale in self.sales],
            'returns': [ret.to_dict() for ret in self.returns]
        }

class Review(Base):
    __tablename__ = 'reviews'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey('products.id'), nullable=False)
    review_text = Column(Text, nullable=False)
    rating = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    product = relationship("Product", back_populates="reviews")
    
    def to_dict(self):
        return {
            'asin': self.product.asin if self.product else None,
            'review_text': self.review_text,
            'rating': self.rating
        }

class WeeklySale(Base):
    __tablename__ = 'weekly_sales'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey('products.id'), nullable=False)
    week = Column(Integer, nullable=False)
    units_sold = Column(Integer, nullable=False)
    gmv = Column(Float, nullable=False)
    refunds = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    product = relationship("Product", back_populates="sales")
    
    def to_dict(self):
        return {
            'asin': self.product.asin if self.product else None,
            'week': self.week,
            'units_sold': self.units_sold,
            'gmv': self.gmv,
            'refunds': self.refunds
        }

class Return(Base):
    __tablename__ = 'returns'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey('products.id'), nullable=False)
    return_reason = Column(String(255), nullable=False)
    count = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    product = relationship("Product", back_populates="returns")
    
    def to_dict(self):
        return {
            'asin': self.product.asin if self.product else None,
            'return_reason': self.return_reason,
            'count': self.count
        }
