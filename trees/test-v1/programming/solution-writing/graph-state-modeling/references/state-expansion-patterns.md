# Graph State Expansion Patterns

This reference covers common patterns and pitfalls for modeling graph problems with state toggles.

## Table of Contents

1. [Two-State Modeling](#two-state-modeling)
2. [State Expansion Patterns](#state-expansion-patterns)
3. [Unreachable States and Large Constants](#unreachable-states-and-large-constants)
4. [Dijkstra/BFS on Expanded State Spaces](#dijkstra-bfs-on-expanded-state-spaces)
5. [Common Pitfalls](#common-pitfalls)

## Two-State Modeling

### Core Concept

Two-state modeling expands a graph problem by adding a toggle dimension to each node. The state typically represents whether we're in "normal mode" or "reversed mode".

```
Original graph: G = (V, E)
Expanded state space: S = V × {0, 1}

State (v, 0) = at node v in normal mode
State (v, 1) = at node v in reversed mode
```

### When to Use Two-State Modeling

- Edge reversal/direction flipping problems
- Problems with global toggles (switch all edges, flip all directions)
- Pathfinding where traversal rules change based on global state

### Critical Semantics Check

**IMPORTANT**: Before implementing, verify the exact semantics of the toggle:

1. **Reversal semantics**: Does "reverse all edges" mean:
   - (a) Adjacency list is globally swapped (forward↔reverse)?
   - (b) Each edge can be traversed in both directions at a cost?
   - (c) The toggle affects only the current traversal, not the graph structure?

2. **Single vs multiple toggles**: Can the state toggle multiple times?
   - Single toggle: 0 → 1 only, never back (irreversible)
   - Multiple toggles: Can oscillate between 0 and 1 arbitrarily
   - Cost-based toggle: Toggle has a cost (weight = 1 for toggle operation)

3. **Toggle granularity**: Is the toggle:
   - Global (affects entire graph simultaneously)?
   - Local (affects only current node/edge)?

### Example: Edge Reversal Problem

**Problem**: Find shortest path where you can globally reverse all edges at most once.

**Incorrect modeling** (assumes wrong toggle semantics):
```python
# WRONG: Assumes toggle is local to current position
def get_neighbors(state):
    v, toggled = state
    if toggled:
        return [(u, True) for u in reversed_neighbors[v]]  # Local reversal
    else:
        return [(u, False) for u in neighbors[v]]
```

**Correct modeling** (global reversal):
```python
# CORRECT: Toggle affects entire graph
def get_neighbors(state):
    v, toggled = state
    if not toggled:
        # Normal traversal without using toggle
        return [(u, False) for u in neighbors[v]]
        # Can toggle (go to reversed state from same node)
        return [(v, True)] + [(u, False) for u in reversed_neighbors[v]]
    else:
        # Already toggled - can only traverse reversed edges
        return [(u, True) for u in reversed_neighbors[v]]
```

## State Expansion Patterns

### Pattern 1: Single Global Toggle

Each node has two representations: pre-toggle and post-toggle.

```
State space: V × {0, 1}
- (v, 0): Node v before any toggle
- (v, 1): Node v after toggle is applied

Transitions:
- From (v, 0): Can go to (u, 0) via normal edge, OR go to (v, 1) to apply toggle
- From (v, 1): Can only go to (u, 1) via toggled edges
```

### Pattern 2: Multiple Toggleable States

For problems with multiple independent toggles:

```
State space: V × {0, 1}^n where n = number of toggles

For 2 independent toggles:
- (v, 0, 0): Both toggles off
- (v, 0, 1): Toggle 1 off, toggle 2 on
- (v, 1, 0): Toggle 1 on, toggle 2 off
- (v, 1, 1): Both toggles on
```

### Pattern 3: Edge-Specific State

When toggle applies per-edge instead of globally:

```
State space: V × P(E) where P(E) is a set of "activated" edges

Transitions activate/deactivate edges as you traverse them.
```

## Unreachable States and Large Constants

### Handling Unreachable States

When computing shortest paths, unreachable states may exist. Standard approaches:

1. **Return large constant**: If target state is unreachable, return `INF` or problem-specific constant
2. **Check connectivity first**: For small graphs, verify expanded graph connectivity matches expectations
3. **Multiple return values**: Some problems return (distance, reachable_flag)

### Large Constant Pitfalls

**Problem**: Test case expects 4294967299 (2^32 - 1) as "unreachable" sentinel.

This typically indicates:
- 32-bit unsigned integer overflow handling
- Sentinel value for "no path exists"
- Graph has node count close to 2^32

```python
INF = 4294967295  # Max value for 32-bit unsigned
NO_PATH = 4294967299  # Special sentinel

def dijkstra(source, target, graph, allow_toggle):
    dist = {state: INF for state in expanded_states}
    dist[(source, 0)] = 0
    
    # ... standard Dijkstra ...
    
    if dist[target] == INF:
        return NO_PATH  # or INF depending on problem spec
    return dist[target]
```

### Verifying Test Case Requirements

Always verify what the expected output format is:
- `INF` for unreachable vs specific sentinel value?
- Path count vs path existence?
- Specific bit patterns as sentinels?

## Dijkstra/BFS on Expanded State Spaces

### Implementation Template

```python
from heapq import heappush, heappop

def dijkstra_expanded(start_state, goal_state, get_neighbors_fn):
    """
    Standard Dijkstra on expanded state space.
    
    Args:
        start_state: Initial state (e.g., (start_node, 0))
        goal_state: Target state (e.g., (end_node, 1))
        get_neighbors_fn: function(state) -> [(next_state, cost), ...]
    
    Returns:
        Distance to goal_state, or INF if unreachable
    """
    dist = {}
    pq = [(0, start_state)]
    
    while pq:
        d, state = heappop(pq)
        
        if state in dist:
            continue
        dist[state] = d
        
        if state == goal_state:
            return d
        
        for next_state, cost in get_neighbors_fn(state):
            if next_state not in dist:
                heappush(pq, (d + cost, next_state))
    
    return INF  # unreachable
```

### Complexity Considerations

Expanded state space size: |V| × k where k = number of possible toggle combinations.

- Single global toggle: 2|V| states
- n independent toggles: 2^n × |V| states (exponential!)

### BFS vs Dijkstra

- **BFS**: Use when all edge weights = 1 (uniform cost)
- **Dijkstra**: Use when edge weights vary or toggle has cost

## Common Pitfalls

### Pitfall 1: Incorrect Toggle Scope

**Wrong**: Treating toggle as local when it should be global.

**Wrong**:
```python
def bfs(source, target, edges, reversed_edges, allow_toggle):
    # Mistake: Toggle only affects outgoing edges from current node
    if toggled:
        neighbors = reversed_edges[node]
    else:
        neighbors = edges[node]
```

**Correct**:
```python
def bfs(source, target, edges, reversed_edges, allow_toggle):
    # Toggle affects how you traverse from ANY node
    if toggled:
        # Use reversed adjacency for all nodes
        neighbors = reversed_edges[node]
    else:
        neighbors = edges[node]
```

### Pitfall 2: Forgetting Toggle Has Cost

If toggling is an operation with cost, you must:

1. Add a transition that represents the toggle operation
2. Account for toggle cost in shortest path

```python
def get_neighbors(state):
    v, toggled = state
    neighbors = []
    
    # Traverse edges
    for u in get_adjacent(v, toggled):
        neighbors.append(((u, toggled), edge_cost(v, u)))
    
    # Toggle operation (if allowed and not already toggled)
    if allow_toggle and not toggled:
        neighbors.append(((v, True), toggle_cost))
    
    return neighbors
```

### Pitfall 3: Missing Transitions After Toggle

After toggling, ensure all transitions from new state are correctly defined.

```python
def get_neighbors(state):
    v, toggled = state
    if not toggled:
        # Before toggle: can stay (no toggle) or apply toggle
        return normal_neighbors(v) + [(v, True)]
    else:
        # After toggle: CANNOT go back to normal state!
        # Common mistake: adding (v, False) transition here
        return reversed_neighbors(v)
```

### Pitfall 4: State Machine Modeling Errors

For problems requiring multiple toggles, verify the state machine:

**Three-state problem** (0 toggles, 1 toggle used, toggle unavailable):
```python
State = Tuple[Node, ToggleState]
ToggleState = 0 | 1 | 2  # 0=available, 1=used, 2=unavailable

# Transitions:
# 0 -> 1: apply toggle (cost = 1)
# 1 -> 1: traverse reversed edges
# 0 -> 0: traverse normal edges
# 2: terminal state, no more transitions
```

### Pitfall 5: Off-by-One in Indexing

When converting problem statement to 0-indexed/1-indexed code:

```python
# Problem uses 1-indexed nodes
# Wrong: 直接使用输入索引
edges[1]  # May be empty if problem uses nodes 1...N

# Correct: Adjust for indexing
adj[start - 1].append(end - 1)  # Convert to 0-indexed
```

### Pitfall 6: Incorrect Adjacency Representation

```python
# Wrong: Building adjacency incorrectly
for u, v in edges:
    adj[u].append(v)  # Only one direction

# Correct: For undirected or bidirected problems
for u, v in edges:
    adj[u].append(v)
    adj[v].append(u)  # Add both directions
```

## Verification Checklist

Before submitting, verify:

- [ ] Toggle semantics match problem description
- [ ] Expanded state space correctly represents all reachable configurations
- [ ] Transitions from each state are complete and correct
- [ ] Unreachable states return expected sentinel value
- [ ] Large constants (4294967299 etc.) handled correctly
- [ ] Indexing (0 vs 1) consistent throughout
- [ ] Dijkstra/BFS correctly implemented for the weight model