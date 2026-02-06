from typing import Optional, List, Dict, Any
from src.utils.database import get_db


def get_booking_by_id(booking_id: str) -> Optional[Dict[str, Any]]:
    """
    Fetch a single booking by its ID.
    
    Args:
        booking_id: The unique booking identifier
        
    Returns:
        Booking dict or None if not found
    """
    try:
        db = get_db()
        cursor = db.get_cursor()
        cursor.execute(
            "SELECT * FROM bookings WHERE booking_id = %s",
            (booking_id,)
        )
        result = cursor.fetchone()
        cursor.close()
        return dict(result) if result else None
    except Exception as e:
        print(f"❌ Error fetching booking: {e}")
        return None


def get_bookings_by_user(user_id: str) -> List[Dict[str, Any]]:
    """
    Fetch all bookings for a specific user.
    
    Args:
        user_id: The user identifier
        
    Returns:
        List of booking dicts
    """
    try:
        db = get_db()
        cursor = db.get_cursor()
        cursor.execute(
            "SELECT * FROM bookings WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,)
        )
        results = cursor.fetchall()
        cursor.close()
        return [dict(row) for row in results]
    except Exception as e:
        print(f"❌ Error fetching user bookings: {e}")
        return []


def get_booking_status(booking_id: str) -> Optional[str]:
    """
    Get the status of a specific booking.
    
    Args:
        booking_id: The booking identifier
        
    Returns:
        Status string or None
    """
    try:
        db = get_db()
        cursor = db.get_cursor()
        cursor.execute(
            "SELECT status FROM bookings WHERE booking_id = %s",
            (booking_id,)
        )
        result = cursor.fetchone()
        cursor.close()
        return result["status"] if result else None
    except Exception as e:
        print(f"❌ Error fetching booking status: {e}")
        return None


def get_pending_bookings_by_user(user_id: str) -> List[Dict[str, Any]]:
    """
    Fetch all pending/unconfirmed bookings for a user.
    
    Args:
        user_id: The user identifier
        
    Returns:
        List of pending booking dicts
    """
    try:
        db = get_db()
        cursor = db.get_cursor()
        cursor.execute(
            "SELECT * FROM bookings WHERE user_id = %s AND status = 'pending'",
            (user_id,)
        )
        results = cursor.fetchall()
        cursor.close()
        return [dict(row) for row in results]
    except Exception as e:
        print(f"❌ Error fetching pending bookings: {e}")
        return []