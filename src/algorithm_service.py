"""Keeps track of items that are bought together."""
# heapq provides functions for finding the highest or lowest values.
import heapq
# combinations creates every pair of different items.
from itertools import combinations


class CoOccurrenceGraph:
    def __init__(self):
        # Store each item and the items connected to it.
        self._adj = {}              # item -> {other item: baskets containing both}
        # Store how many baskets contain each item.
        self._item_baskets = {}     # item -> number of baskets containing it
        # Start with no baskets counted.
        self.basket_count = 0

    @classmethod
    def from_connection(cls, conn):
        """Build the graph from the database in a single pass over basket_items."""
        graph = cls()
        current_tx, current_items = None, []
        cursor = conn.execute(
            "SELECT b.transaction_id, i.item_name FROM basket_items b "
            "JOIN items i ON i.item_id = b.item_id ORDER BY b.transaction_id")
        for tx, name in cursor:
            if tx != current_tx:
                if current_items:
                    graph.add_basket(current_items)
                current_tx, current_items = tx, []
            current_items.append(name)
        if current_items:
            graph.add_basket(current_items)
        return graph

    def add_basket(self, items):
        unique = sorted(set(items))
        if not unique:
            return
        self.basket_count += 1
        for item in unique:
            self._item_baskets[item] = self._item_baskets.get(item, 0) + 1
            self._adj.setdefault(item, {})
        for a, b in combinations(unique, 2):
            self._adj[a][b] = self._adj[a].get(b, 0) + 1
            self._adj[b][a] = self._adj[b].get(a, 0) + 1

    # Find items
    def has_item(self, item):
        return item in self._adj

    def weight(self, a, b):
        return self._adj.get(a, {}).get(b, 0)

    def number_of_nodes(self):
        return len(self._adj)

    def number_of_edges(self):
        return sum(len(neighbours) for neighbours in self._adj.values()) // 2

    def related_items(self, item, k=5):
        """The k items most often bought with `item`.

        confidence = share of baskets with `item` that also contain the other item
        lift       = how much more often they appear together than chance would predict
                     (above 1 means more often than chance, 1 means no association;
                     when few baskets contain both items it can still be chance)
        """
        neighbours = self._adj.get(item)
        if not neighbours:
            return []
        best = heapq.nsmallest(k, neighbours.items(), key=lambda kv: (-kv[1], kv[0]))
        item_count = self._item_baskets[item]
        results = []
        for other, together in best:
            confidence = together / item_count
            lift = confidence / (self._item_baskets[other] / self.basket_count)
            results.append({"item": other, "together": together,
                            "confidence": confidence, "lift": lift})
        return results

    def top_pairs(self, k=10):
        """The k item pairs that appear together in the most baskets."""
        edges = ((w, a, b) for a, nb in self._adj.items() for b, w in nb.items() if a < b)
        best = heapq.nsmallest(k, edges, key=lambda e: (-e[0], e[1], e[2]))
        return [{"item_a": a, "item_b": b, "together": w} for w, a, b in best]

    def recommend(self, basket_items, k=5):
        """Suggest items for a basket: add up the edge weights from each item in it."""
        owned = set(basket_items)
        scores = {}
        for item in owned:
            for other, weight in self._adj.get(item, {}).items():
                if other not in owned:
                    scores[other] = scores.get(other, 0) + weight
        best = heapq.nsmallest(k, scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return [{"item": item, "score": score} for item, score in best]
