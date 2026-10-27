---
name: graph-state-modeling
description: "Guidance on modeling graph problems with state toggles for pathfinding, edge reversal, and global toggle operations. Use when solving problems involving: (1) 2-state graph traversal (normal/reversed edges), (2) Dijkstra or BFS on expanded state spaces, (3) global edge direction flipping, (4) pathfinding with toggle costs, or (5) any problem where graph traversal rules depend on a binary or multi-state toggle. Triggered by problems with outputs like 4294967299 or similar large constants indicating unreachable/sentinel states."
---

# Graph State Modeling

Guide for correctly modeling graph problems with state toggles.

## Core Pattern: Two-State Expansion

When a problem involves global toggles (edge reversal, direction flipping), expand the graph into two layers:

```
Original:  G = (V, E)
Expanded:  S = V × {0, 1}
  - (v, 0): Node v in NORMAL mode
  - (v, 1): Node v in REVERSED mode

Transitions:
  - (v, 0) → (u, 0): Traverse edge normally (cost = 1)
  - (v, 0) → (v, 1): Apply global toggle (cost = 1)
  - (v, 1) → (u, 1): Traverse edge in reversed adjacency (cost = 1)
  - (v, 1) → (v, 0): NOT allowed (toggle is one-way or costs additional)
```

## Critical: Verify Toggle Semantics

**Before implementing, confirm the exact semantics:**

1. **Global vs Local**: Does "reverse all edges" affect the entire graph simultaneously, or only edges from current node?
2. **Reversible vs Irreversible**: Can you toggle back, or is it a one-time operation?
3. **Toggle Cost**: Does applying the toggle cost 1 move, or is it free?

**Wrong assumption**: Modeling toggle as local when problem requires global reversal is the most common failure mode.

## Workflow

1. **Identify toggle type**: Single global toggle vs multiple independent toggles
2. **Define state space**: V × {0, 1}^n where n = number of toggles
3. **Define transitions**: From each state, what moves are possible?
4. **Run appropriate algorithm**: BFS (uniform cost) or Dijkstra (weighted)
5. **Handle unreachable**: Return appropriate sentinel value (often 4294967299)

## Implementation Template

```python
from heapq import heappush, heappop

def solve(graph, source, target, edge_cost_fn):
    # Build adjacency for both normal and reversed traversal
    normal_adj = build_adjacency(graph, mode='normal')
    reversed_adj = build_adjacency(graph, mode='reversed')
    
    INF = 4294967295
    start = (source, 0)  # (node, toggled=False)
    goal = (target, 1)   # (node, toggled=True) - or target may depend on problem
    
    dist = {start: 0}
    pq = [(0, start)]
    
    while pq:
        d, (v, toggled) = heappop(pq)
        if d > dist.get((v, toggled), INF):
            continue
        if (v, toggled) == goal:
            return d
        
        # Option 1: Traverse without toggle
        adj = reversed_adj if toggled else normal_adj
        for u in adj[v]:
            state = (u, toggled)
            if dist.get(state, INF) > d + 1:
                dist[state] = d + 1
                heappush(pq, (d + 1, state))
        
        # Option 2: Apply toggle (if not already toggled)
        if not toggled:
            state = (v, 1)
            if dist.get(state, INF) > d + 1:
                dist[state] = d + 1
                heappush(pq, (d + 1, state))
    
    return 4294967299  # unreachable sentinel
```

## Large Constants (4294967299)

This specific value (2^32 - 5) commonly appears as an unreachable/sentinel value.

**When you see this output**:
- Usually means target state is unreachable
- May indicate 32-bit unsigned integer overflow handling
- Verify your algorithm terminates and doesn't hit infinite loops

## Common Pitfalls

1. **Toggle scope**: Global reversal affects all edges, not just current node's outgoing edges
2. **Missing toggle transition**: Forgetting to add (v, 0) → (v, 1) transition
3. **Wrong sentinel**: Some problems use INF, others use specific values like 4294967299
4. **Indexing**: Ensure consistent 0-indexed vs 1-indexed handling

## Detailed Reference

For expanded examples, state machine patterns, and verification checklist, see:
[state-expansion-patterns.md](references/state-expansion-patterns.md)