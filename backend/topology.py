from collections import deque

SERVICES = ["frontend", "api", "postgres", "redis", "ai", "llm"]
DEPENDENCIES = [
    ("frontend", "api"), ("api", "postgres"), ("api", "redis"),
    ("api", "ai"), ("ai", "llm"), ("ai", "redis"),
]


def traverse(edges, source, depth, *, dfs=False):
    adjacency = {}
    for start, end in edges:
        adjacency.setdefault(start, []).append(end)
    distances = {source: 0}
    queue = deque([(source, 0)])
    while queue:
        node, distance = queue.pop() if dfs else queue.popleft()
        if distance >= depth or distance > distances[node]:
            continue
        for neighbor in adjacency.get(node, ()):
            if distance + 1 < distances.get(neighbor, depth + 1):
                distances[neighbor] = distance + 1
                queue.append((neighbor, distance + 1))
    return {node: distance for node, distance in distances.items() if node != source}


def impact(source, depth=5):
    return traverse([(end, start) for start, end in DEPENDENCIES], source, depth)
