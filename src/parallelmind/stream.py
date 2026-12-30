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


async def dag(sources, stages, *, capacity=16, width=4):
    """Merge async iterables. Stage spec is (parent names, async unary callable).
    Yield (sink, item). width can be a callable sampled between records.
    Fan-out items must be immutable or treated as read-only.
    """
    import graphlib

    if not sources or set(sources) & set(stages) or capacity < 1:
        raise ValueError("invalid sources")
    names = set(sources) | set(stages)
    graph = {n: set(v[0]) for n, v in stages.items()}
    if any(not deps or deps - names for deps in graph.values()):
        raise ValueError("invalid edge")
    list(graphlib.TopologicalSorter(graph).static_order())
    queues = {n: asyncio.Queue(capacity) for n in stages}
    sinks = asyncio.Queue(capacity)
    edges = {n: [queues[s] for s, d in graph.items() if n in d] for n in names}
    end = object()

    async def send(n, value):
        if not edges[n]:
            if value is not end:
                await sinks.put((n, value))
        else:
            for q in edges[n]:
                await q.put(value)

    async def source(n, items):
        try:
            async for item in items:
                await send(n, item)
        finally:
            if hasattr(items, "aclose"):
                await items.aclose()
        await send(n, end)

    async def stage(n, fn):
        open_inputs = len(graph[n])
        running = set()

        async def process(item):
            out = await fn(item)
            if out is not None:
                await send(n, out)

        async with asyncio.TaskGroup() as group:
            while open_inputs:
                size = width(n) if callable(width) else width
                if not 1 <= size <= 64:
                    raise ValueError("invalid stage width")
                while len(running) >= size:
                    _, running = await asyncio.wait(
                        running, return_when=asyncio.FIRST_COMPLETED
                    )
                item = await queues[n].get()
                if item is end:
                    open_inputs -= 1
                else:
                    running.add(group.create_task(process(item)))
        await send(n, end)

    async def supervise():
        try:
            async with asyncio.TaskGroup() as group:
                for n, items in sources.items():
                    group.create_task(source(n, items))
                for n, (_, fn) in stages.items():
                    group.create_task(stage(n, fn))
        except Exception as exc:
            await sinks.put(exc)
            return
        await sinks.put(end)

    task = asyncio.create_task(supervise())
    try:
        while True:
            v = await sinks.get()
            if v is end:
                return
            if isinstance(v, Exception):
                raise v
            yield v
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
