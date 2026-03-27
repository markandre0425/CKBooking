import pytz
import holidays
from datetime import datetime, date, timedelta

MANILA_TZ = pytz.timezone('Asia/Manila')

def get_holiday_context() -> str | None:
    """
    Returns an urgency string if a PH long weekend is detected
    within the next 14 days, otherwise returns None.
    """
    ph = holidays.PH()
    today = datetime.now(MANILA_TZ).date()
    for i in range(1, 15):
        check = today + timedelta(days=i)
        if check in ph:
            weekday = check.weekday()
            # Friday holiday → long weekend (Fri-Sun)
            # Monday holiday → long weekend (Sat-Mon)
            if weekday == 4 or weekday == 0:
                return (
                    f"A long weekend is coming up on {check.strftime('%B %d, %Y')} "
                    f"({ph[check]}). Emphasize the desire to escape the city heat and "
                    "encourage travelers to book their Baguio stay now!"
                )
    return None
