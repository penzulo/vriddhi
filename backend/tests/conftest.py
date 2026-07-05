import asyncio

import uvloop

pytest_plugins = [
    "tests.fixtures.dates",
    # "tests.fixtures.http",
    "tests.fixtures.db",
    # "tests.fixtures.files",
]

asyncio.set_event_loop(uvloop.new_event_loop())
