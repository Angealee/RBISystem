"""The data structures, checked against Python's built-ins on random data."""

import random

import pytest

from app.structures.graph import Graph
from app.structures.hash_table import HashTable, hash_key
from app.structures.linked_queue import LinkedQueue
from app.structures.stack import NavigationHistory, Stack
from app.structures.tree import Tree, TreeNode


# ------------------------------------------------------------
# Queue
# ------------------------------------------------------------
def test_queue_is_first_in_first_out():
    queue = LinkedQueue([1, 2])
    queue.enqueue(3)
    assert (len(queue), queue.peek(), list(queue)) == (3, 1, [1, 2, 3])
    assert [queue.dequeue(), queue.dequeue(), queue.dequeue()] == [1, 2, 3]
    assert queue.is_empty() and not queue


def test_queue_reuses_its_tail_after_emptying():
    queue = LinkedQueue()
    queue.enqueue("a")
    assert queue.dequeue() == "a"
    queue.enqueue("b")
    queue.enqueue("c")
    assert list(queue) == ["b", "c"]
    queue.clear()
    assert len(queue) == 0 and list(queue) == []


def test_empty_queue_refuses_to_give_items():
    queue = LinkedQueue()
    with pytest.raises(IndexError):
        queue.dequeue()
    with pytest.raises(IndexError):
        queue.peek()


def test_queue_behaves_like_a_deque_on_random_operations():
    from collections import deque

    rng, queue, reference = random.Random(5), LinkedQueue(), deque()
    for step in range(2000):
        if reference and rng.random() < 0.45:
            assert queue.dequeue() == reference.popleft()
        else:
            queue.enqueue(step)
            reference.append(step)
        assert len(queue) == len(reference)
    assert list(queue) == list(reference)


# ------------------------------------------------------------
# Stack and navigation history
# ------------------------------------------------------------
def test_stack_is_last_in_first_out():
    stack = Stack()
    for item in "abc":
        stack.push(item)
    assert (len(stack), stack.peek(), list(stack)) == (3, "c", ["c", "b", "a"])
    assert [stack.pop(), stack.pop(), stack.pop()] == ["c", "b", "a"]
    with pytest.raises(IndexError):
        stack.pop()
    with pytest.raises(IndexError):
        stack.peek()


def test_navigation_history_back_and_forward():
    history = NavigationHistory()
    assert history.current is None and history.back() is None and history.forward() is None
    for place in ("dashboard", "inhabitants", "households"):
        history.visit(place)
    history.visit("households")  # the same place again changes nothing
    assert history.snapshot() == (["inhabitants", "dashboard"], "households", [])

    assert history.back() == "inhabitants"
    assert history.back() == "dashboard"
    assert not history.can_go_back() and history.can_go_forward()
    assert history.forward() == "inhabitants"
    assert history.snapshot() == (["dashboard"], "inhabitants", ["households"])

    history.visit("address")  # a new visit discards the forward places
    assert not history.can_go_forward()
    assert history.snapshot() == (["inhabitants", "dashboard"], "address", [])


# ------------------------------------------------------------
# Hash table
# ------------------------------------------------------------
def test_hashes_are_deterministic_and_spread():
    expected = 7  # the polynomial rolling hash, written out again
    for character in "Santos":
        expected = (expected * 31 + ord(character)) & 0xFFFFFFFF
    assert hash_key("Santos") == hash_key("Santos") == expected
    assert hash_key("Santos") != hash_key("Santo")
    assert hash_key(7) == hash_key(7) != hash_key(8)
    assert hash_key(True) == hash_key(1)
    assert 0 <= hash_key("x" * 500) < 1 << 32


def test_hash_table_matches_a_dict_on_random_operations():
    rng, table, reference = random.Random(11), HashTable(), {}
    for step in range(5000):
        key = rng.choice([rng.randrange(400), f"key-{rng.randrange(400)}"])
        action = rng.random()
        if action < 0.55:
            table.put(key, step)
            reference[key] = step
        elif action < 0.8:
            assert table.remove(key) == (key in reference)
            reference.pop(key, None)
        else:
            assert table.get(key, "missing") == reference.get(key, "missing")
            assert (key in table) == (key in reference)
        assert len(table) == len(reference)
    assert dict(table.items()) == reference


def test_hash_table_grows_and_reports_its_spread():
    table = HashTable(buckets=4)
    for number in range(1000):
        table.put(number, number)
    stats = table.statistics()
    assert table.resizes > 0 and stats.buckets > 4
    assert stats.size == 1000 and stats.load_factor <= 0.75
    assert stats.empty_buckets + (stats.size - stats.collisions) == stats.buckets
    assert stats.longest_chain >= 1 and stats.average_chain >= 1
    assert all(table.get(number) == number for number in range(1000))


def test_hash_table_counts_comparisons(monkeypatch):
    monkeypatch.setattr("app.structures.hash_table.MAXIMUM_LOAD_FACTOR", 100)  # never grow
    table = HashTable(buckets=1)  # everything collides: one chain
    for number in range(5):
        table.put(number, number)
    table.get(4)
    assert table.last_comparisons == 5
    table.get(99)
    assert table.last_comparisons == 5
    assert table.longest_chains() == [[0, 1, 2, 3, 4]]


# ------------------------------------------------------------
# Tree and graph
# ------------------------------------------------------------
def _sample_tree():
    root = TreeNode("barangay", "root")
    zone_one, zone_two = root.add_child("zone 1"), root.add_child("zone 2")
    street = zone_one.add_child("street A")
    street.add_child("house 1")
    street.add_child("house 2")
    zone_one.add_child("street B")
    zone_two.add_child("street C").add_child("house 3")
    return Tree(root)


def test_tree_depth_first_is_pre_order():
    labels = [node.label for node in _sample_tree().depth_first()]
    assert labels == ["barangay", "zone 1", "street A", "house 1", "house 2", "street B",
                      "zone 2", "street C", "house 3"]


def test_tree_levels_and_depth():
    tree = _sample_tree()
    assert [[n.label for n in level] for level in tree.levels()] == [
        ["barangay"], ["zone 1", "zone 2"], ["street A", "street B", "street C"],
        ["house 1", "house 2", "house 3"]]
    assert tree.level_counts() == [1, 2, 3, 3] and len(tree) == 9
    house = next(n for n in tree.depth_first() if n.label == "house 3")
    assert (house.depth, house.parent.label) == (3, "street C")


def test_tree_with_equal_labels_keeps_every_node():
    root = TreeNode("root")
    root.add_child("same")
    root.add_child("same")
    assert len(Tree(root)) == 3


def test_a_very_deep_tree_does_not_overflow_the_stack():
    root = node = TreeNode("0")
    for depth in range(1, 20000):
        node = node.add_child(str(depth))
    tree = Tree(root)
    assert sum(1 for _ in tree.depth_first()) == 20000
    assert tree.level_counts() == [1] * 20000


def test_graph_breadth_and_depth_first():
    graph = Graph()
    for first, second in [("A", "B"), ("A", "C"), ("B", "D"), ("C", "D"), ("D", "E"),
                          ("A", "B"), ("X", "Y")]:
        graph.add_edge(first, second)
    assert graph.breadth_first("A") == [["A"], ["B", "C"], ["D"], ["E"]]
    assert graph.depth_first("A") == ["A", "B", "D", "C", "E"]
    assert graph.breadth_first("X") == [["X"], ["Y"]]
    assert len(graph) == 7 and graph.edge_count() == 6 and "E" in graph
    assert graph.neighbors("Z") == []


def test_breadth_first_distances_match_a_reference_search():
    rng, graph, adjacent = random.Random(3), Graph(), {}
    for _ in range(300):
        a, b = rng.randrange(120), rng.randrange(120)
        graph.add_edge(a, b)
        adjacent.setdefault(a, set()).add(b)
        adjacent.setdefault(b, set()).add(a)
    distance, frontier = {0: 0}, [0]
    while frontier:
        following = []
        for node in frontier:
            for other in adjacent.get(node, ()):
                if other not in distance:
                    distance[other] = distance[node] + 1
                    following.append(other)
        frontier = following
    levels = graph.breadth_first(0)
    for level, nodes in enumerate(levels):
        assert all(distance[node] == level for node in nodes)
    assert sum(len(level) for level in levels) == len(distance)
