---
name: coding-solution-structure
description: Provides code structure templates for competitive programming and LeetCode-style problems. Use when solving algorithm problems, coding challenges, or any task requiring Python code that reads from stdin or implements a class/method solution.
---

# Coding Solution Structure

Identify problem type, then use the matching template.

**Stdin (competitive programming):**
```python
from typing import *
import sys

def solve():
    data = sys.stdin.read().split()
    n = int(data[0])
    # parse remaining data, compute answer
    print(result)

solve()
```

**Functional (LeetCode):**
```python
from typing import *

class Solution:
    def methodName(self, param: Type) -> ReturnType:
        # implement
        pass
```

Set final_answer to raw Python code only — no markdown fences, no prose. Code must start with `from`, `import`, `class`, or `def`.
