from enum import StrEnum


class HolidaySource(StrEnum):
    """
    Where did this holiday record come from?
    Lets you audit and selectively override entries without
    deleting them — important when NSE quietly revises a circular.
    """

    PANDAS_MARKET_CAL = "pandas_market_cal"  # seeded from pandas_market_calendars
    NSE_API = "nse_api"  # from holiday-master API (current year)
    NSE_CIRCULAR = "nse_circular"  # manually entered from a PDF circular
    MANUAL_OVERRIDE = "manual_override"  # human correction
