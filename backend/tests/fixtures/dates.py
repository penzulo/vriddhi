from datetime import date

import pytest


# Post-UDiFF dates (on or after 2024-07-01)
@pytest.fixture(scope="session")
def udiff_date() -> date:
    """
    A confirmed post-UDiFF trading day. Used as the standard modern date.
    """
    return date(2026, 3, 6)


@pytest.fixture(scope="session")
def udiff_date_cutover() -> date:
    """
    Exactly the UDiFF cutover date — boundary condition.
    """
    return date(2024, 7, 1)


# Pre-UDiFF dates (before 2024-07-01)
@pytest.fixture(scope="session")
def legacy_date() -> date:
    """
    A confirmed pre-UDiFF trading day. Exercises legacy bhavcopy URL paths.
    """
    return date(2023, 1, 2)


@pytest.fixture(scope="session")
def legacy_date_feb() -> date:
    """
    Pre-UDiFF February date — exercises month abbreviation formatting (FEB vs 02).
    """
    return date(2021, 2, 28)


# Edge-case dates
@pytest.fixture(scope="session")
def date_one_before_cutover() -> date:
    """
    The last trading day before the UDiFF cutover — boundary condition.
    """
    return date(2024, 6, 28)


@pytest.fixture(scope="session")
def date_2005() -> date:
    """
    Earliest expected backfill date — exercises format stability over full range.
    """
    return date(2005, 1, 3)
