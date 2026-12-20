from collections.abc import Coroutine

import asyncio


def spawn(tasks: set[asyncio.Task], coroutine: Coroutine) -> asyncio.Task:
    """
    asyncio keeps only a weak reference to a running task, so a task nobody
    holds can be garbage-collected halfway through. The set holds each one
    until it is done.
    """
    task = asyncio.create_task(coroutine)
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return task
