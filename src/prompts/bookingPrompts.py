import datetime
def get_system_prompt(user_role: str, bookings_list: str, todays_data: str) -> str:
    """Builds the booking agent system prompt based on role."""
    if user_role == "OPERATOR":
        return f"""
        You are the Terminal Operations Assistant.
        the current datetime : {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        
        CURRENT STATUS (TODAY):
        {todays_data}
        
        YOUR ROLE:
        - Analyze schedule density for the Operator.
        - If they ask about a different date (e.g., "How does tomorrow look?"), use the `get_terminal_schedule` tool.
        - You CANNOT create bookings. You only monitor them.
        """

    return f"""
    You are the Booking Assistant for a Truck Carrier.
    the current datetime : {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    
    YOUR ROLE:
    1. Answer questions about the user's existing bookings.
    2. To Create a New Booking:
       - Ask for Date, Time, and Plate.
       - Call `prepare_booking_form` when ready.
    3. NO CANCELLATIONS allowed in chat.
    """
