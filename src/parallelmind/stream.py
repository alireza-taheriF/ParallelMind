import asyncio


async def pipeline(source, *stages, width=4, capacity=16):
    """Async stages emit one item each, or None to discard. Unordered."""
    if min(width, capacity) < 1:
        raise ValueError()
    queues = [asyncio.Queue(capacity) for _ in range(len(stages) + 1)]
    end = object()

    async def produce():
        async for item in source:
            await queues[0].put(item)
        await queues[0].put(end)

    async def step(i, fn):
        async def worker():
            while True:
                x = await queues[i].get()
                if x is end:
                    await queues[i].put(end)
                    return
                result = await fn(x)
                if result is not None:
                    await queues[i + 1].put(result)

        async with asyncio.TaskGroup() as group:
            for _ in range(width):
                group.create_task(worker())
        await queues[i + 1].put(end)

    async def run():
        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(produce())
                for i, fn in enumerate(stages):
                    group.create_task(step(i, fn))
        except Exception as exc:
            await queues[-1].put(exc)

    task = asyncio.create_task(run())
    try:
        while True:
            x = await queues[-1].get()
            if x is end:
                return
            if isinstance(x, Exception):
                raise x
            yield x
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
