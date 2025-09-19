import os
import datetime
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql import func
import pandas as pd

# Database setup
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable is required")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class SearchHistory(Base):
    """
    Table to store search history and results
    """
    __tablename__ = "search_history"

    id = Column(Integer, primary_key=True, index=True)
    search_type = Column(String(50), nullable=False)  # Facebook, Phone, TikTok, Instagram, YouTube
    search_query = Column(String(255), nullable=False)  # The search input
    result_data = Column(Text, nullable=True)  # JSON string of results
    is_successful = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user_ip = Column(String(45), nullable=True)  # Store user IP for basic tracking

class SearchStats(Base):
    """
    Table to store aggregated search statistics
    """
    __tablename__ = "search_stats"

    id = Column(Integer, primary_key=True, index=True)
    search_type = Column(String(50), nullable=False)
    total_searches = Column(Integer, default=0)
    successful_searches = Column(Integer, default=0)
    failed_searches = Column(Integer, default=0)
    last_updated = Column(DateTime(timezone=True), server_default=func.now())

def create_tables():
    """
    Create all database tables
    """
    Base.metadata.create_all(bind=engine)

def get_db():
    """
    Get database session
    """
    db = SessionLocal()
    try:
        return db
    finally:
        pass

def save_search_result(search_type: str, search_query: str, result_data: dict, user_ip: str = None):
    """
    Save search result to database
    """
    db = SessionLocal()
    try:
        # Determine if search was successful
        is_successful = "Lỗi" not in result_data
        error_message = result_data.get("Lỗi", "") if not is_successful else ""

        # Save search history
        search_record = SearchHistory(
            search_type=search_type,
            search_query=search_query,
            result_data=str(result_data),
            is_successful=is_successful,
            error_message=error_message,
            user_ip=user_ip
        )
        db.add(search_record)

        # Update or create search stats
        stats = db.query(SearchStats).filter(SearchStats.search_type == search_type).first()
        if stats:
            stats.total_searches = stats.total_searches + 1
            if is_successful:
                stats.successful_searches = stats.successful_searches + 1
            else:
                stats.failed_searches = stats.failed_searches + 1
            stats.last_updated = datetime.datetime.now()
        else:
            stats = SearchStats(
                search_type=search_type,
                total_searches=1,
                successful_searches=1 if is_successful else 0,
                failed_searches=0 if is_successful else 1
            )
            db.add(stats)
        
        db.commit()
    except Exception as e:
        print(f"Database error: {str(e)}")
        db.rollback()
    finally:
        db.close()

# Initialize database tables when module is imported
try:
    create_tables()
except Exception as e:
    print(f"Error creating tables: {str(e)}")ats)

        db.commit()
        return True
    except Exception as e:
        db.rollback()
        print(f"Database error: {str(e)}")
        return False
    finally:
        db.close()

def get_search_history(limit: int = 100):
    """
    Get search history from database
    """
    db = SessionLocal()
    try:
        records = db.query(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(limit).all()
        return [
            {
                "ID": record.id,
                "Loại": record.search_type,
                "Truy vấn": record.search_query,
                "Thành công": "Có" if record.is_successful == True else "Không",
                "Thời gian": record.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                "Lỗi": record.error_message if record.error_message else ""
            }
            for record in records
        ]
    except Exception as e:
        print(f"Database error: {str(e)}")
        return []
    finally:
        db.close()

def get_search_stats():
    """
    Get search statistics from database
    """
    db = SessionLocal()
    try:
        stats = db.query(SearchStats).all()
        if not stats:
            return []
        
        return [
            {
                "Loại tìm kiếm": stat.search_type,
                "Tổng số": stat.total_searches or 0,
                "Thành công": stat.successful_searches or 0,
                "Thất bại": stat.failed_searches or 0,
                "Tỷ lệ thành công": f"{(stat.successful_searches/stat.total_searches*100):.1f}%" if (stat.total_searches and stat.total_searches > 0) else "0%",
                "Cập nhật cuối": stat.last_updated.strftime("%Y-%m-%d %H:%M:%S") if stat.last_updated else "N/A"
            }
            for stat in stats
        ]
    except Exception as e:
        print(f"Database error: {str(e)}")
        return []
    finally:
        db.close()

def get_search_history(limit: int = 50):
    """
    Get search history from database
    """
    db = SessionLocal()
    try:
        history = db.query(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(limit).all()
        return [
            {
                "ID": record.id,
                "Loại": record.search_type,
                "Truy vấn": record.search_query,
                "Thành công": "Có" if record.is_successful else "Không",
                "Lỗi": record.error_message or "",
                "Thời gian": record.created_at.strftime("%Y-%m-%d %H:%M:%S") if record.created_at else "N/A"
            }
            for record in history
        ]
    except Exception as e:
        print(f"Database error: {str(e)}")
        return []
    finally:
        db.close()

def get_search_trends(days: int = 7):
    """
    Get search trends for the last N days
    """
    db = SessionLocal()
    try:
        from sqlalchemy import func, text
        end_date = datetime.datetime.now()
        start_date = end_date - datetime.timedelta(days=days)
        
        trends = db.query(
            func.date(SearchHistory.created_at).label('date'),
            SearchHistory.search_type,
            func.count(SearchHistory.id).label('count')
        ).filter(
            SearchHistory.created_at >= start_date
        ).group_by(
            func.date(SearchHistory.created_at),
            SearchHistory.search_type
        ).order_by(
            func.date(SearchHistory.created_at)
        ).all()
        
        return [
            {
                "Ngày": trend.date.strftime("%Y-%m-%d") if trend.date else "N/A",
                "Loại": trend.search_type,
                "Số lượng": trend.count
            }
            for trend in trends
        ]
    except Exception as e:
        print(f"Database error: {str(e)}")
        return []
    finally:
        db.close()
            db.close()
        except:
            pass

def get_search_trends(days: int = 7):
    """
    Get search trends for the last N days
    """
    db = SessionLocal()
    try:
        from sqlalchemy import func, text
        import datetime

        # Calculate the date threshold
        date_threshold = datetime.date.today() - datetime.timedelta(days=days)

        # Get daily search counts for the last N days
        query = text("""
            SELECT 
                DATE(created_at) as search_date,
                search_type,
                COUNT(*) as search_count
            FROM search_history 
            WHERE DATE(created_at) >= :date_threshold
            GROUP BY DATE(created_at), search_type
            ORDER BY search_date DESC, search_type
        """)

        result = db.execute(query, {"date_threshold": date_threshold})
        trends = [
            {
                "Ngày": row[0].strftime("%Y-%m-%d") if hasattr(row[0], 'strftime') else str(row[0]),
                "Loại": row[1],
                "Số lượng": row[2]
            }
            for row in result
        ]
        return trends
    except Exception as e:
        print(f"Database error: {str(e)}")
        return []
    finally:
        db.close()

# Initialize database on import
try:
    create_tables()
    print("Database tables created successfully")
except Exception as e:
    print(f"Database initialization error: {str(e)}")