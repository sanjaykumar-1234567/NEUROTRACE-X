import json
from sqlalchemy.orm import Session

from .auth import hash_password
from .models import (
    BKTParameters,
    Concept,
    ConceptPrerequisite,
    Course,
    MisconceptionTaxonomy,
    ModelVersion,
    Question,
    QuestionDistractorMisconception,
    SubjectPack,
    User,
)

CONCEPTS_DATA = [
    {
        "slug": "programming-fundamentals",
        "name": "Programming Fundamentals",
        "description": "Variables, control flow, scope, pass-by-value vs reference, and basic complexity reasoning.",
        "difficulty_level": 1,
        "prerequisites": [],
    },
    {
        "slug": "arrays-and-strings",
        "name": "Arrays and Strings",
        "description": "Contiguous memory indexing, two-pointer techniques, sliding windows, and string immutability.",
        "difficulty_level": 2,
        "prerequisites": ["programming-fundamentals"],
    },
    {
        "slug": "searching-and-sorting",
        "name": "Searching and Sorting",
        "description": "Binary search invariants, merge sort, quicksort partitioning, and time-space tradeoffs.",
        "difficulty_level": 2,
        "prerequisites": ["arrays-and-strings"],
    },
    {
        "slug": "recursion",
        "name": "Recursion",
        "description": "Base cases, recursive decomposition, call stack frames, and recurrence relations.",
        "difficulty_level": 3,
        "prerequisites": ["programming-fundamentals"],
    },
    {
        "slug": "memoization",
        "name": "Memoization",
        "description": "Top-down caching of overlapping subproblems to eliminate exponential recomputation.",
        "difficulty_level": 4,
        "prerequisites": ["recursion"],
    },
    {
        "slug": "trees-and-graphs",
        "name": "Trees and Graphs",
        "description": "BFS, DFS, tree traversals, topological ordering, and cycle detection.",
        "difficulty_level": 4,
        "prerequisites": ["recursion", "arrays-and-strings"],
    },
    {
        "slug": "dynamic-programming",
        "name": "Dynamic Programming",
        "description": "Optimal substructure, state transitions, bottom-up tabulation, and space optimization.",
        "difficulty_level": 5,
        "prerequisites": ["memoization", "arrays-and-strings"],
    },
]

QUESTIONS_DATA = [
    # Programming Fundamentals
    {
        "external_id": "NT-PF-001",
        "concept_slug": "programming-fundamentals",
        "difficulty": "easy",
        "prompt": "What is the time complexity of a loop that halves its index variable `i` on every iteration (`i = i // 2`) starting from `n` until `i == 0`?",
        "options": [
            {"id": "A", "text": "O(1)"},
            {"id": "B", "text": "O(log n)"},
            {"id": "C", "text": "O(n)"},
            {"id": "D", "text": "O(n log n)"},
        ],
        "correct_answer": "B",
        "hint_text": "Count how many times you can divide n by 2 before reaching 1.",
        "explanation": "Dividing the problem size or index by a constant factor (2) on each step takes logarithmic steps: log2(n), which is O(log n).",
    },
    {
        "external_id": "NT-PF-002",
        "concept_slug": "programming-fundamentals",
        "difficulty": "easy",
        "prompt": "In Python, what happens when you pass a mutable list `nums` into a function and execute `nums.append(99)` inside the function?",
        "options": [
            {"id": "A", "text": "The caller's list is unchanged because Python copies all arguments."},
            {"id": "B", "text": "A RuntimeError is raised unless `global` is declared."},
            {"id": "C", "text": "The caller's list is mutated because the parameter references the same list object."},
            {"id": "D", "text": "A new list is created and returned automatically."},
        ],
        "correct_answer": "C",
        "hint_text": "Python passes object references by value; `.append()` mutates the underlying object in place.",
        "explanation": "Python uses call-by-object-reference. The parameter points to the same list object in memory, so in-place mutation like `.append()` is visible to the caller.",
    },
    {
        "external_id": "NT-PF-003",
        "concept_slug": "programming-fundamentals",
        "difficulty": "medium",
        "prompt": "Which statement best describes short-circuit evaluation in `if a != 0 and (b / a) > 2:`?",
        "options": [
            {"id": "A", "text": "Both sides are always evaluated before combining with `and`."},
            {"id": "B", "text": "If `a != 0` is False, `(b / a) > 2` is not evaluated, preventing ZeroDivisionError."},
            {"id": "C", "text": "The right-hand side is evaluated first for optimization."},
            {"id": "D", "text": "Short-circuiting only applies to bitwise `&`, not logical `and`."},
        ],
        "correct_answer": "B",
        "hint_text": "For `X and Y`, if `X` is already False, can the overall expression ever be True?",
        "explanation": "Logical `and` evaluates left-to-right and stops immediately if the left operand is False, safely guarding `(b / a)` from division by zero.",
    },
    # Arrays and Strings
    {
        "external_id": "NT-AS-001",
        "concept_slug": "arrays-and-strings",
        "difficulty": "easy",
        "prompt": "Why is accessing an element by index `arr[k]` in a contiguous array O(1) time?",
        "options": [
            {"id": "A", "text": "The runtime caches the most recent 100 indices in a hash map."},
            {"id": "B", "text": "The memory address is computed directly as `base_address + k * element_size`."},
            {"id": "C", "text": "Arrays store pointers from each element to the next."},
            {"id": "D", "text": "The CPU performs a binary search over the array bounds."},
        ],
        "correct_answer": "B",
        "hint_text": "Think about how elements are laid out sequentially in memory.",
        "explanation": "Contiguous allocation means any element's address can be calculated in constant arithmetic time from the base address and element stride.",
    },
    {
        "external_id": "NT-AS-002",
        "concept_slug": "arrays-and-strings",
        "difficulty": "medium",
        "prompt": "When finding the maximum sum of any contiguous subarray of fixed length `k`, what is the time complexity of the sliding window approach?",
        "options": [
            {"id": "A", "text": "O(n * k)"},
            {"id": "B", "text": "O(n log k)"},
            {"id": "C", "text": "O(n)"},
            {"id": "D", "text": "O(k^2)"},
        ],
        "correct_answer": "C",
        "hint_text": "Instead of re-summing k elements each step, add the incoming element and subtract the outgoing element.",
        "explanation": "Each element enters and leaves the window at most once, resulting in O(1) work per step and O(n) total time.",
    },
    {
        "external_id": "NT-AS-003",
        "concept_slug": "arrays-and-strings",
        "difficulty": "medium",
        "prompt": "In languages with immutable strings (like Python or Java), what is the time complexity of building a string of length `n` by concatenating 1 character at a time in a loop (`s += ch`)?",
        "options": [
            {"id": "A", "text": "O(n) worst-case"},
            {"id": "B", "text": "O(n^2) in the general unoptimized case"},
            {"id": "C", "text": "O(log n)"},
            {"id": "D", "text": "O(1) per concatenation"},
        ],
        "correct_answer": "B",
        "hint_text": "If strings are immutable, each concatenation allocates a new string copying all previous characters.",
        "explanation": "Copying 1 + 2 + ... + n characters across n iterations yields O(n^2) work. Using a list/StringBuilder and joining at the end achieves O(n).",
    },
    # Searching and Sorting
    {
        "external_id": "NT-SS-001",
        "concept_slug": "searching-and-sorting",
        "difficulty": "easy",
        "prompt": "What precondition must hold for standard binary search to work correctly on an array?",
        "options": [
            {"id": "A", "text": "All elements must be positive integers."},
            {"id": "B", "text": "The array must be sorted according to the search comparison order."},
            {"id": "C", "text": "The array length must be a power of 2."},
            {"id": "D", "text": "The array must contain no duplicate values."},
        ],
        "correct_answer": "B",
        "hint_text": "Binary search discards half the search space by comparing the middle element to the target.",
        "explanation": "Discarding the left or right half is only valid when the array is monotonic (sorted). Duplicates are fine as long as order is maintained.",
    },
    {
        "external_id": "NT-SS-002",
        "concept_slug": "searching-and-sorting",
        "difficulty": "medium",
        "prompt": "Which comparison-based sorting algorithm guarantees O(n log n) worst-case time complexity AND is stable?",
        "options": [
            {"id": "A", "text": "Quicksort (standard Lomuto partition)"},
            {"id": "B", "text": "Heapsort"},
            {"id": "C", "text": "Merge Sort"},
            {"id": "D", "text": "Selection Sort"},
        ],
        "correct_answer": "C",
        "hint_text": "Quicksort has O(n^2) worst-case; Heapsort is not stable.",
        "explanation": "Merge Sort always splits in half and merges in linear time (O(n log n) worst-case) while preserving the relative order of equal keys (stable).",
    },
    {
        "external_id": "NT-SS-003",
        "concept_slug": "searching-and-sorting",
        "difficulty": "hard",
        "prompt": "In binary search, why is `mid = low + (high - low) // 2` preferred over `mid = (low + high) // 2` in fixed-width integer languages?",
        "options": [
            {"id": "A", "text": "It reduces the number of iterations by 1."},
            {"id": "B", "text": "It prevents integer overflow when `low + high` exceeds the maximum representable integer."},
            {"id": "C", "text": "It avoids division by 2."},
            {"id": "D", "text": "It handles floating-point indices automatically."},
        ],
        "correct_answer": "B",
        "hint_text": "Consider what happens if `low` and `high` are both near INT_MAX.",
        "explanation": "`low + high` can overflow signed 32-bit or 64-bit integers, whereas `(high - low)` is non-negative and bounded by the array length.",
    },
    # Recursion
    {
        "external_id": "NT-REC-001",
        "concept_slug": "recursion",
        "difficulty": "easy",
        "prompt": "What happens if a recursive function lacks a reachable base case?",
        "options": [
            {"id": "A", "text": "It automatically returns `None` after 10 calls."},
            {"id": "B", "text": "It grows the call stack until a stack overflow / RecursionError occurs."},
            {"id": "C", "text": "The compiler converts it into a `while True` loop with O(1) memory."},
            {"id": "D", "text": "It returns the result of the first call."},
        ],
        "correct_answer": "B",
        "hint_text": "Each recursive call pushes a new frame onto the call stack.",
        "explanation": "Without a terminating base case, frames accumulate on the call stack until memory or recursion depth limits are exceeded.",
    },
    {
        "external_id": "NT-REC-002",
        "concept_slug": "recursion",
        "difficulty": "medium",
        "prompt": "What is the time complexity of naive recursive Fibonacci `fib(n) = fib(n-1) + fib(n-2)`?",
        "options": [
            {"id": "A", "text": "O(n)"},
            {"id": "B", "text": "O(n log n)"},
            {"id": "C", "text": "O(2^n)"},
            {"id": "D", "text": "O(n^2)"},
        ],
        "correct_answer": "C",
        "hint_text": "Each call branches into two recursive calls of nearly the same size.",
        "explanation": "The recursion tree branches into two calls at each level up to depth n, yielding exponential O(2^n) time (tightly O(phi^n)).",
    },
    {
        "external_id": "NT-REC-003",
        "concept_slug": "recursion",
        "difficulty": "medium",
        "prompt": "What is the maximum call stack space complexity of a recursive DFS on a balanced binary tree of `n` nodes?",
        "options": [
            {"id": "A", "text": "O(1)"},
            {"id": "B", "text": "O(log n)"},
            {"id": "C", "text": "O(n)"},
            {"id": "D", "text": "O(n log n)"},
        ],
        "correct_answer": "B",
        "hint_text": "Stack depth equals the height of the tree during DFS.",
        "explanation": "A balanced binary tree has height O(log n), so at most O(log n) stack frames are active simultaneously.",
    },
    # Memoization
    {
        "external_id": "NT-MEM-001",
        "concept_slug": "memoization",
        "difficulty": "medium",
        "prompt": "Which two properties make a recursive problem a strong candidate for memoization?",
        "options": [
            {"id": "A", "text": "Greedy choice property and sorted input"},
            {"id": "B", "text": "Overlapping subproblems and optimal substructure"},
            {"id": "C", "text": "Constant space and tail recursion"},
            {"id": "D", "text": "Mutable global state and random pivots"},
        ],
        "correct_answer": "B",
        "hint_text": "Caching only helps if the exact same subproblem is requested multiple times.",
        "explanation": "Memoization caches solutions to subproblems. If subproblems overlap and optimal solutions combine cleanly, caching turns exponential recursion into polynomial time.",
    },
    {
        "external_id": "NT-MEM-002",
        "concept_slug": "memoization",
        "difficulty": "medium",
        "prompt": "After adding memoization to `fib(n)`, what are the time and space complexities?",
        "options": [
            {"id": "A", "text": "Time O(2^n), Space O(n)"},
            {"id": "B", "text": "Time O(n), Space O(n)"},
            {"id": "C", "text": "Time O(n log n), Space O(1)"},
            {"id": "D", "text": "Time O(n^2), Space O(n)"},
        ],
        "correct_answer": "B",
        "hint_text": "Each integer state 0..n is computed once and stored in the memo table.",
        "explanation": "There are n+1 unique states, each computed in O(1) once subproblems are cached, giving O(n) time and O(n) space for the cache and recursion stack.",
    },
    {
        "external_id": "NT-MEM-003",
        "concept_slug": "memoization",
        "difficulty": "hard",
        "prompt": "Why can a memoized recursive function fail if the function mutates a shared list argument and uses a non-canonical key?",
        "options": [
            {"id": "A", "text": "Python dictionaries cannot store integers as values."},
            {"id": "B", "text": "Mutable arguments are unhashable or change after caching, breaking cache key integrity."},
            {"id": "C", "text": "Memoization only works on functions with zero parameters."},
            {"id": "D", "text": "Recursion depth becomes O(1)."},
        ],
        "correct_answer": "B",
        "hint_text": "A cache key must uniquely and immutably represent the subproblem state.",
        "explanation": "Memoization requires pure subproblem states represented by immutable, hashable keys (e.g., indices or tuples). Mutating shared state invalidates cached assumptions.",
    },
    # Trees and Graphs
    {
        "external_id": "NT-TG-001",
        "concept_slug": "trees-and-graphs",
        "difficulty": "easy",
        "prompt": "Which traversal order visits nodes of a Binary Search Tree (BST) in non-decreasing sorted order?",
        "options": [
            {"id": "A", "text": "Pre-order (Root, Left, Right)"},
            {"id": "B", "text": "In-order (Left, Root, Right)"},
            {"id": "C", "text": "Post-order (Left, Right, Root)"},
            {"id": "D", "text": "Level-order (BFS)"},
        ],
        "correct_answer": "B",
        "hint_text": "In a BST, all keys in the left subtree are <= root <= right subtree.",
        "explanation": "In-order traversal processes the entire left subtree, then the root, then the right subtree, yielding sorted output for a BST.",
    },
    {
        "external_id": "NT-TG-002",
        "concept_slug": "trees-and-graphs",
        "difficulty": "medium",
        "prompt": "Which graph traversal algorithm guarantees finding the shortest path (minimum number of edges) in an unweighted graph?",
        "options": [
            {"id": "A", "text": "Depth-First Search (DFS)"},
            {"id": "B", "text": "Breadth-First Search (BFS)"},
            {"id": "C", "text": "Topological Sort"},
            {"id": "D", "text": "Union-Find"},
        ],
        "correct_answer": "B",
        "hint_text": "Think about which algorithm explores nodes layer by layer in increasing distance from the source.",
        "explanation": "BFS explores all vertices at distance d before any vertex at distance d+1, guaranteeing the first time a node is reached is via a shortest unweighted path.",
    },
    {
        "external_id": "NT-TG-003",
        "concept_slug": "trees-and-graphs",
        "difficulty": "hard",
        "prompt": "What is the time complexity of Kahn's topological sort on a directed acyclic graph with `V` vertices and `E` edges using an adjacency list?",
        "options": [
            {"id": "A", "text": "O(V^2)"},
            {"id": "B", "text": "O(V + E)"},
            {"id": "C", "text": "O(E log V)"},
            {"id": "D", "text": "O(V * E)"},
        ],
        "correct_answer": "B",
        "hint_text": "Each vertex is enqueued once and each outgoing edge is inspected once.",
        "explanation": "Computing in-degrees takes O(V + E), and each vertex and edge is processed at most once in the queue loop, totaling O(V + E).",
    },
    # Dynamic Programming
    {
        "external_id": "NT-DP-001",
        "concept_slug": "dynamic-programming",
        "difficulty": "medium",
        "prompt": "What is the primary difference between top-down memoization and bottom-up dynamic programming (tabulation)?",
        "options": [
            {"id": "A", "text": "Bottom-up DP solves smaller subproblems iteratively in topological order without recursion overhead."},
            {"id": "B", "text": "Top-down memoization cannot solve optimization problems."},
            {"id": "C", "text": "Bottom-up DP always uses O(1) space."},
            {"id": "D", "text": "Top-down memoization has worse asymptotic time complexity on all problems."},
        ],
        "correct_answer": "A",
        "hint_text": "Compare iterative table filling with recursive function calls.",
        "explanation": "Bottom-up tabulation fills a DP table iteratively from base cases upward, avoiding call-stack overhead and often enabling rolling-array space optimization.",
    },
    {
        "external_id": "NT-DP-002",
        "concept_slug": "dynamic-programming",
        "difficulty": "medium",
        "prompt": "In the 0/1 Knapsack problem with `N` items and capacity `W`, why is the standard `O(N * W)` DP solution called pseudo-polynomial?",
        "options": [
            {"id": "A", "text": "Because `W` is the numeric value of capacity, which is exponential in the number of bits needed to represent `W`."},
            {"id": "B", "text": "Because it uses a randomized hash table."},
            {"id": "C", "text": "Because it only works when `N == W`."},
            {"id": "D", "text": "Because it approximates the optimal value."},
        ],
        "correct_answer": "A",
        "hint_text": "Input size is measured in bits: representing integer W takes log2(W) bits.",
        "explanation": "Complexity is polynomial in the numeric magnitude of W, not in its bit-length (log W), making 0/1 Knapsack pseudo-polynomial.",
    },
    {
        "external_id": "NT-DP-003",
        "concept_slug": "dynamic-programming",
        "difficulty": "hard",
        "prompt": "When optimizing 2D grid DP `dp[r][c]` where row `r` only depends on row `r-1`, what space complexity can be achieved?",
        "options": [
            {"id": "A", "text": "O(R * C)"},
            {"id": "B", "text": "O(C) using a rolling 1D array"},
            {"id": "C", "text": "O(1) regardless of grid size"},
            {"id": "D", "text": "O(R^2)"},
        ],
        "correct_answer": "B",
        "hint_text": "Do we need to keep rows 0..r-2 once row r-1 is computed?",
        "explanation": "Because transitions only read from the previous row, a single 1D array of size C (or two 1D rows) suffices, reducing space from O(R*C) to O(C).",
    },
]


def seed_database(db: Session) -> None:
    """Idempotently seed the CS course, 7 concepts, prerequisites, curated questions, baseline model registry, and starter accounts."""
    # 1. Course
    course = db.query(Course).filter(Course.code == "CS-FOUNDATIONS").first()
    if not course:
        course = Course(
            code="CS-FOUNDATIONS",
            title="Computer Science & Algorithms Foundations",
            description="Core CS problem-solving curriculum covering fundamentals, data structures, recursion, graphs, and dynamic programming.",
        )
        db.add(course)
        db.flush()

    # 2. Concepts
    slug_to_concept: dict[str, Concept] = {}
    for c_data in CONCEPTS_DATA:
        concept = db.query(Concept).filter(Concept.slug == c_data["slug"]).first()
        if not concept:
            concept = Concept(
                course_id=course.id,
                slug=c_data["slug"],
                name=c_data["name"],
                description=c_data["description"],
                difficulty_level=c_data["difficulty_level"],
            )
            db.add(concept)
            db.flush()
        slug_to_concept[c_data["slug"]] = concept

    # 3. Prerequisites
    for c_data in CONCEPTS_DATA:
        concept = slug_to_concept[c_data["slug"]]
        for prereq_slug in c_data["prerequisites"]:
            prereq = slug_to_concept[prereq_slug]
            exists = (
                db.query(ConceptPrerequisite)
                .filter(
                    ConceptPrerequisite.concept_id == concept.id,
                    ConceptPrerequisite.prerequisite_concept_id == prereq.id,
                )
                .first()
            )
            if not exists:
                db.add(
                    ConceptPrerequisite(
                        concept_id=concept.id,
                        prerequisite_concept_id=prereq.id,
                        relationship_source="curriculum_authored",
                    )
                )

    # 4. Questions
    for q_data in QUESTIONS_DATA:
        exists = db.query(Question).filter(Question.external_id == q_data["external_id"]).first()
        if not exists:
            concept = slug_to_concept[q_data["concept_slug"]]
            db.add(
                Question(
                    course_id=course.id,
                    concept_id=concept.id,
                    external_id=q_data["external_id"],
                    prompt=q_data["prompt"],
                    options_json=json.dumps(q_data["options"]),
                    correct_answer=q_data["correct_answer"],
                    hint_text=q_data["hint_text"],
                    explanation=q_data["explanation"],
                    difficulty=q_data["difficulty"],
                    source_provenance="neurotrace_curated",
                )
            )

    # 5. Baseline Model Version Registry & Default BKT Parameters
    bkt_model = (
        db.query(ModelVersion)
        .filter(ModelVersion.name == "bkt_standard", ModelVersion.version == "1.0.0")
        .first()
    )
    if not bkt_model:
        bkt_model = ModelVersion(
            name="bkt_standard",
            version="1.0.0",
            model_type="bayesian_knowledge_tracing",
            status="active",
            metrics_json=json.dumps({
                "parameters": {"p_l0": 0.25, "p_t": 0.15, "p_g": 0.20, "p_s": 0.10},
                "note": "Configurable 4-parameter BKT model (P(L0), P(T), P(G), P(S)).",
            }),
        )
        db.add(bkt_model)
        db.flush()

    default_bkt = db.query(BKTParameters).filter(BKTParameters.concept_id.is_(None)).first()
    if not default_bkt:
        db.add(
            BKTParameters(
                concept_id=None,
                p_l0=0.25,
                p_t=0.15,
                p_g=0.20,
                p_s=0.10,
                model_version_id=bkt_model.id,
            )
        )

    # 6. Starter accounts (NO fake attempts or sessions)
    if not db.query(User).filter(User.email == "learner@neurotrace.local").first():
        db.add(
            User(
                email="learner@neurotrace.local",
                full_name="Demo Learner",
                role="learner",
                hashed_password=hash_password("neurotrace123"),
            )
        )
    if not db.query(User).filter(User.email == "educator@neurotrace.local").first():
        db.add(
            User(
                email="educator@neurotrace.local",
                full_name="Demo Educator",
                role="educator",
                hashed_password=hash_password("neurotrace123"),
            )
        )

    # 7. Seed Phase 6 Misconception Taxonomy & Distractor Mappings (idempotent)
    misconceptions_seed = [
        ("MC-PF-VALREF", "Value vs Reference Confusion", "Confusing pass-by-object-reference with pass-by-value copying of mutable containers.", "programming-fundamentals", None, "moderate"),
        ("MC-PF-LOGSCALE", "Halving Loop Complexity Confusion", "Assuming a halving loop runs in O(1) or O(n) rather than O(log n).", "programming-fundamentals", None, "moderate"),
        ("MC-AS-IMMUTABLE", "String Immutability Overhead", "Assuming repeated string concatenation in a loop is O(n) when strings are immutable.", "arrays-and-strings", "programming-fundamentals", "moderate"),
        ("MC-AS-WINDOW", "Sliding Window Complexity", "Overcounting sliding window passes as O(n*k) instead of amortized O(n).", "arrays-and-strings", "programming-fundamentals", "low"),
        ("MC-SS-BININV", "Binary Search Precondition", "Assuming binary search requires no duplicates or power-of-2 length instead of sorted order.", "searching-and-sorting", "arrays-and-strings", "high"),
        ("MC-REC-STACK", "Recursion Call Stack & Depth", "Confusing recursive tree traversal space complexity with O(n) or O(1) instead of tree height.", "recursion", "programming-fundamentals", "moderate"),
        ("MC-MEM-STATE", "Memoization Cache Key Purity", "Ignoring how mutable shared state or missing overlap breaks memoization.", "memoization", "recursion", "high"),
        ("MC-TG-TRAV", "Graph/Tree Traversal Properties", "Confusing DFS/BFS shortest-path guarantees or BST traversal orderings.", "trees-and-graphs", "recursion", "moderate"),
        ("MC-DP-PSEUDO", "Pseudo-Polynomial & Tabulation", "Confusing pseudo-polynomial O(N*W) complexity or rolling-array space optimization.", "dynamic-programming", "memoization", "high"),
    ]
    code_to_mc: dict[str, MisconceptionTaxonomy] = {}
    for code, name, desc, c_slug, prereq_slug, sev in misconceptions_seed:
        mc = db.query(MisconceptionTaxonomy).filter(MisconceptionTaxonomy.code == code).first()
        if not mc and c_slug in slug_to_concept:
            mc = MisconceptionTaxonomy(
                code=code,
                name=name,
                description=desc,
                concept_id=slug_to_concept[c_slug].id,
                prerequisite_concept_id=slug_to_concept[prereq_slug].id if prereq_slug in slug_to_concept else None,
                severity=sev,
            )
            db.add(mc)
            db.flush()
        if mc:
            code_to_mc[code] = mc

    distractor_links = [
        ("NT-PF-001", "C", "MC-PF-LOGSCALE", 0.35),
        ("NT-PF-002", "A", "MC-PF-VALREF", 0.40),
        ("NT-AS-002", "A", "MC-AS-WINDOW", 0.35),
        ("NT-AS-003", "A", "MC-AS-IMMUTABLE", 0.40),
        ("NT-SS-001", "D", "MC-SS-BININV", 0.40),
        ("NT-REC-003", "C", "MC-REC-STACK", 0.35),
        ("NT-MEM-003", "A", "MC-MEM-STATE", 0.35),
        ("NT-TG-002", "A", "MC-TG-TRAV", 0.40),
        ("NT-DP-003", "A", "MC-DP-PSEUDO", 0.35),
    ]
    for ext_id, opt_id, mc_code, weight in distractor_links:
        q = db.query(Question).filter(Question.external_id == ext_id).first()
        mc = code_to_mc.get(mc_code)
        if q and mc:
            exists = (
                db.query(QuestionDistractorMisconception)
                .filter(
                    QuestionDistractorMisconception.question_id == q.id,
                    QuestionDistractorMisconception.option_id == opt_id,
                    QuestionDistractorMisconception.misconception_id == mc.id,
                )
                .first()
            )
            if not exists:
                db.add(
                    QuestionDistractorMisconception(
                        question_id=q.id,
                        option_id=opt_id,
                        misconception_id=mc.id,
                        diagnostic_weight=weight,
                    )
                )

    # 8. Seed Phase 7 Multi-Subject Packs (Mathematics & Physics alongside Computer Science)
    subject_specs = [
        ("computer-science", "Computer Science", "Algorithms, data structures, recursion, and dynamic programming.", "CS-FOUNDATIONS", "Computer Science & Algorithms Foundations"),
        ("mathematics", "Mathematics", "Functions, parameter transformations, probability, and sampling.", "MATH-CORE", "Mathematics Foundations"),
        ("physics", "Physics", "DC circuits, Ohm's Law, resistance networks, and kinematics.", "PHYS-CORE", "Physics Foundations"),
    ]
    pack_courses: dict[str, Course] = {}
    for slug, name, desc, c_code, c_title in subject_specs:
        c_obj = db.query(Course).filter(Course.code == c_code).first()
        if not c_obj:
            c_obj = Course(code=c_code, title=c_title, description=desc)
            db.add(c_obj)
            db.flush()
        pack_courses[slug] = c_obj
        sp = db.query(SubjectPack).filter(SubjectPack.slug == slug).first()
        if not sp:
            db.add(SubjectPack(slug=slug, name=name, description=desc, course_id=c_obj.id))

    extra_concepts = [
        ("mathematics", "linear-functions", "Linear Functions & Slope", "Rate of change, y-intercept, and linear modeling.", 1, []),
        ("mathematics", "quadratic-transformations", "Quadratic Transformations", "Vertex form a(x-h)^2+k, vertical scaling, and shifts.", 2, ["linear-functions"]),
        ("mathematics", "probability-distributions", "Probability & Sampling", "Sample mean, variance, and law of large numbers.", 3, ["linear-functions"]),
        ("physics", "ohms-law-circuits", "Ohm's Law & DC Circuits", "Relationship between voltage V, current I, and resistance R (V = I*R).", 1, []),
        ("physics", "series-parallel-networks", "Series & Parallel Networks", "Equivalent resistance and current/voltage division.", 2, ["ohms-law-circuits"]),
        ("physics", "kinematics-motion", "Kinematics & Motion", "Position, velocity, and constant-acceleration equations.", 2, []),
    ]
    for subj_slug, c_slug, c_name, c_desc, diff, prereqs in extra_concepts:
        c_obj = slug_to_concept.get(c_slug) or db.query(Concept).filter(Concept.slug == c_slug).first()
        if not c_obj:
            c_obj = Concept(
                course_id=pack_courses[subj_slug].id,
                slug=c_slug,
                name=c_name,
                description=c_desc,
                difficulty_level=diff,
            )
            db.add(c_obj)
            db.flush()
        slug_to_concept[c_slug] = c_obj
        for p_slug in prereqs:
            p_obj = slug_to_concept.get(p_slug)
            if p_obj:
                exists_p = (
                    db.query(ConceptPrerequisite)
                    .filter(
                        ConceptPrerequisite.concept_id == c_obj.id,
                        ConceptPrerequisite.prerequisite_concept_id == p_obj.id,
                    )
                    .first()
                )
                if not exists_p:
                    db.add(
                        ConceptPrerequisite(
                            concept_id=c_obj.id,
                            prerequisite_concept_id=p_obj.id,
                            relationship_source="curriculum_authored",
                        )
                    )

    extra_misconceptions = [
        ("MC-PHYS-OHM", "Inverse Voltage-Current Confusion", "Assuming increasing resistance increases current at fixed voltage (I = V*R instead of V/R).", "ohms-law-circuits", None, "high"),
        ("MC-MATH-SHIFT", "Horizontal Shift Sign Reversal", "Assuming (x - h)^2 shifts left by h instead of right by h.", "quadratic-transformations", "linear-functions", "moderate"),
    ]
    for code, name, desc, c_slug, prereq_slug, sev in extra_misconceptions:
        if not db.query(MisconceptionTaxonomy).filter(MisconceptionTaxonomy.code == code).first():
            db.add(
                MisconceptionTaxonomy(
                    code=code,
                    name=name,
                    description=desc,
                    concept_id=slug_to_concept[c_slug].id,
                    prerequisite_concept_id=slug_to_concept[prereq_slug].id if prereq_slug in slug_to_concept else None,
                    severity=sev,
                )
            )

    db.commit()
