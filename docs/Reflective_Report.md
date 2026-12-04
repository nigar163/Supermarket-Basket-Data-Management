---
title: "Supermarket Basket Data Management and Analytics System"
subtitle: "Reflective Report: Programming for Artificial Intelligence (WM9QF-15)"
---

# 1. Project Overview

The supplied supermarket file contains 38,765 records and three fields: member number, date and item description. It covers 1 January 2014 to 30 December 2015. It contains no prices, branches, product categories or customer attributes, so the system investigates purchasing behaviour rather than revenue or customer demographics.

I developed a Python command-line application that loads and cleans the CSV, stores baskets in SQLite, supports searches and create/read/update/delete (CRUD), calculates analytics, builds an item co-occurrence graph, and exports CSV reports and five SVG charts with an HTML dashboard. The application is "AI-ready" in the limited sense that it prepares consistent, queryable data and calculates item-pair statistics that can support recommendation and association-rule methods. It is not itself a trained machine-learning system.

# 2. Requirements and Design

The implementation maps the brief to small, testable components. Functional requirements include CSV loading and validation, cleaning and basket IDs, relational storage, SQL search and CRUD, filtered analysis, a suitable data structure and algorithm, a menu and visualisations, and extensions such as logging and exports.

| Quality | Implementation |
|---|---|
| Usability | Numbered menus, blank-to-cancel prompts, item suggestions and confirmation before destructive actions |
| Reliability | Required-column checks, input validation, transaction-based writes and enforced foreign keys |
| Maintainability | Separate classes, configuration in `config.json`, and dependency injection into the interface |
| Efficiency | Bulk loading and indexes on member, date and item; heaps for top-k results |
| Portability | Python standard library and SQLite; no package installation is required |
| Safety | Parameterised SQL; the custom SQL console allows read-only queries and is tested against write statements |

`main.py` is the composition root. `DataLoader` reads and checks the CSV; `DataCleaner` standardises records; `DataPipeline` orchestrates load, clean and store; and `DatabaseManager` creates and populates the schema. `BasketRepository` owns parameterised reads and writes, while `BasketAnalytics` provides summaries. `CoOccurrenceGraph` builds relationships and recommendations. `VisualisationService` creates charts and the dashboard; `ReportExporter` writes reports; `ActivityLogger` records actions; and `UserInterface` coordinates prompts and menus.

The interface receives its collaborators and input/output functions through its constructor. This dependency injection lets tests drive a complete menu using scripted input. Tests use an in-memory database, avoiding changes to the user's real data. Analytics are read-only, writes are concentrated in the repository, and the interface discards its graph cache after a mutation so it cannot recommend from stale data.

# 3. Data Preparation and Database

## 3.1 Cleaning decisions

| Check | Result | Treatment |
|---|---:|---|
| Missing fields | 0 in the supplied file | Incomplete rows are dropped and counted |
| Invalid member numbers / dates | 0 / 0 | Invalid rows are dropped and counted |
| Names requiring standardisation | 823 rows | Trim whitespace and lowercase; 167 distinct items remain |
| Repeated member-date-item records | 759 | Combine into one item line with a quantity |

Dates are parsed explicitly as day-month-year: `05-01-2015` means 5 January, not 1 May. Dates are stored in ISO format (`2015-01-05`), which sorts chronologically as text and supports range queries.

A basket is defined as one member's purchases on one date. Its identifier is `member_yyyymmdd`; the database also enforces uniqueness of `(member_id, purchase_date)`. This produces 14,963 baskets from 3,898 members.

Repeated rows are ambiguous: they could be duplicate records or multiple units bought. Since the source contains no quantity field and buying multiples is plausible, the implementation treats repeats as units and stores their count as `quantity`. Thus all 38,765 units are retained in 38,006 distinct basket-item lines. Whole milk, for example, accounts for 2,502 units across 2,363 baskets. The assumption cannot be tested from the file. If repeats were accidental, unit popularity would be overstated by about two percent; basket presence and graph edges would remain unchanged because each item is counted once per basket. Notably, all 205 one-distinct-item baskets contain multiple units, so they exist under this interpretation of repeats.

## 3.2 Relational storage and operations

The schema separates member and item facts from transactions and basket lines:

| Table | Contents and constraints |
|---|---|
| `members` | Unique member IDs |
| `items` | Unique item names |
| `transactions` | Member foreign key and purchase date; one basket per member per date |
| `basket_items` | Basket and item foreign keys, positive quantity, composite key on basket and item |

This design avoids repeating member and item descriptions and models the many-to-many relationship between baskets and products. Foreign-key enforcement and indexes are defined in `sql/schema.sql`; SQLite's foreign-key and query-planning documentation informed the implementation (SQLite, n.d.-a; SQLite, n.d.-b).

Bulk loading is repeatable. Interactive creation makes a member, basket and line as necessary, and an upsert adds to an existing quantity. Updates can change quantity, replace an item (merging quantities) or change the date, with a conflict rejected if the member already has a basket on that date. Deleting the final line also removes its empty basket. Search includes member, item, date range, basket ID, month, year and exact distinct-item basket size. The SQL console only accepts a read-only query and uses SQLite's query-only mode while it executes (Python Software Foundation, n.d.).

# 4. Data Structure and Algorithm

The advanced structure is an undirected item co-occurrence graph. Each item is a node; an edge joins two items found in the same basket, and its weight is the number of baskets in which they occur together. The graph is an adjacency dictionary mapping an item to its neighbours and weights, with a separate count of baskets containing each item. On the supplied data it has 167 nodes, 6,260 edges and density 0.45.

For each basket, duplicate item names are removed and every unordered pair is counted once. Construction therefore takes `O(sum b²)` for basket sizes `b`, or approximately `O(B × b²)` for `B` baskets; with at most ten distinct items per basket, this is effectively linear in the number of baskets here. Storage is `O(V + E)` for vertices and edges. A weight lookup is average `O(1)` through dictionary access.

`related_items` uses `heapq.nsmallest` to return the highest-weight neighbours in `O(d log k)` for degree `d` and requested result count `k`, rather than sorting every neighbour. `top_pairs` scans edges and uses a heap in `O(E log k)`. `recommend` sums the edge weights from the current basket's items to candidates not already present, then returns the top `k`; its work depends on the traversed neighbours and selection size.

The graph reports **confidence** (the fraction of baskets containing item A that also contain B) and **lift** (confidence divided by B's basket prevalence). Lift above one indicates more co-occurrence than independence would predict, although a small count can still be unstable. For whole milk, the most frequent partner is other vegetables: 222 baskets, 9.4% confidence and 0.77 lift. The count is high partly because both products are common; lift below one does not support a strong positive association. Yogurt and sausage occur together in 86 baskets, with lift 1.11. This contrast shows why raw counts alone can mislead. The calculations follow standard association-rule concepts (Agrawal, Imieliński and Swami, 1993).

The graph is appropriate for pairwise recommendations because neighbours and weights directly represent the question "what else appears in these baskets?" It cannot represent higher-order rules as such: a basket containing bread, butter and jam contributes three pairs, but no explicit triple. Apriori or FP-Growth-style frequent-itemset mining would be needed to analyse larger itemsets (Agrawal et al., 1993). The graph is also fairly dense, reducing the memory advantage of adjacency maps over a sparse graph, and is rebuilt after mutations. Incremental updates would be preferable if edits became frequent.

# 5. Analytics and Visualisation

The database contains 14,963 baskets, 3,898 active members, 167 items and 38,765 units. A basket has an average of 2.54 distinct items and 2.59 units.

| Analysis | Result and interpretation |
|---|---|
| Item popularity | Whole milk leads with 2,502 units, followed by other vegetables (1,898), rolls/buns (1,716), soda (1,514) and yogurt (1,334). Kitchen utensil and preservation products each have one unit. These are signals for stock and shelf-space review, not profitability: no price or margin is available. |
| Member activity | Members average 3.84 baskets; the maximum is 11. There are 349 one-basket members and 1,282 with at least five baskets. These figures distinguish repeat from occasional activity, but do not describe individuals beyond their purchase frequency. |
| Timing | Monthly basket counts range from 539 in December 2015 to 711 in May 2014. Totals are lower in 2015 (6,982) than in 2014 (7,981), though the file alone cannot explain the difference. Weekdays are relatively even, from 2,067 Monday baskets to 2,188 Thursday baskets. |
| Basket size | Exactly two distinct items appear in 10,012 baskets (about 67%); 205 have one distinct item and one basket has ten. The distribution suggests small-basket cross-selling opportunities, but there is no evidence here about customer intent or promotion impact. |
| Item pairs | The strongest raw pair is whole milk and other vegetables (222 baskets), followed by whole milk and rolls/buns (209). Lift qualifies these popularity-driven counts. |

The dashboard combines five SVG charts: top items, baskets by month, basket-size distribution, weekday activity and strongest item pairs. A small standard-library SVG generator keeps the project dependency-free and makes each chart embeddable in `outputs/dashboard.html`. The visualisations describe these two years of records; they do not establish trends beyond the observation window or explain causes.

The co-occurrence counts, confidence and lift are useful foundations for a recommender or association-rule mining, not proof that recommendations will work. A production recommender should be assessed against held-out baskets and a defined measure such as ranking quality or conversion (Ricci, Rokach and Shapira, 2015). Member basket counts and recency could also become segmentation features, while the monthly series could be explored for forecasting. No such model is trained in this project.

# 6. Testing and Review Stage

The 57 `unittest` cases cover loading, cleaning, validators, schema and indexes, CRUD, search filters, analytics, graph results, exports, the SQL console and scripted menu sessions. The tests use small datasets with hand-computable answers and in-memory SQLite, so results are fast and repeatable. They include injection-like search text, reject SQL writes and multiple statements, check foreign keys, and verify that graph confidence and lift match known values.

During this review stage, I added a notebook cross-check cell that compares 17 report figures with values recomputed from the raw CSV, SQLite analytics and graph. It covers raw and cleaned row reconciliation, item rankings, member activity, timing, basket sizes and graph measures. A notebook test-run cell executes the full suite and raises an error if it fails, rather than merely printing an exit code. The resulting executed notebook preserves cell outputs for inspection.

The review also corrected two input/data edge cases: month input now has to match the documented zero-padded `YYYY-MM` form, and cleaner member parsing uses decimal arithmetic instead of floating-point conversion, preventing large integer IDs from being rounded. Regression tests cover both behaviours. The 17 report checks and all 57 tests pass against the current dataset.

# 7. Technology Choices and Limitations

| Tool | Purpose | Trade-off |
|---|---|---|
| `csv`, `datetime` | Standard-library loading and date parsing | More explicit code than a dataframe library, but no installation dependency |
| `sqlite3` | Relational storage and parameterised SQL | Simple local database; a server database is more suitable for concurrent users |
| `heapq`, `itertools` | Top-k results and pair generation | Efficient selection without sorting every possible result |
| Hand-written SVG | Charts and dashboard | Less feature-rich than plotting packages, but portable and dependency-free |
| `unittest`, `logging`, `argparse` | Automated checks, audit trail and CLI flags | Built in; a larger system might adopt richer test or observability tooling |

The input lacks quantity, prices, branches, categories and customer attributes. Therefore, repeated-row interpretation is uncertain, item-level analyses cannot be converted into revenue or margin estimates, and member counts must not be mistaken for demographic segments. The two-year dataset is also too short to establish a durable seasonal pattern. These constraints should guide business decisions based on the results.

# 8. Critical Reflection and Future Work

The strongest design choices were explicit day-first date parsing, preserving repeated units, parameterised SQL and separating database writes from analysis. These make the processing rules inspectable and the core behaviours testable. The graph expresses pair relationships clearly and the heap avoids unnecessary sorting when only a few results are required.

The main analytical challenge was interpretation rather than computation. A popular item pair can have a large count but lift below one, so reporting counts alongside relative association is important. Results also depend on a modelling decision: treating repeated rows as quantities. I would ideally validate that assumption against a source system with line-item quantities.

For growth, I would first add minimum-support filtering and explicit frequent-itemset mining for multi-item recommendations, then evaluate recommendations with a held-out time period. A date dimension or indexed date ranges could improve calendar analysis; incremental graph maintenance could reduce rebuild work. For a substantially larger dataset or multiple users, batching and a server database such as PostgreSQL would be more appropriate than this local SQLite design. Product categories and prices, if supplied and validated, would enable category-level and financial analysis. A richer web interface is a presentation improvement, not a substitute for these data and evaluation improvements.

# 9. Conclusion

The project delivers a complete small data workflow: it validates and cleans the supplied CSV, preserves quantities under an explicit assumption, stores baskets in a constrained relational schema, supports search and CRUD, computes analytics, builds a co-occurrence graph and exports reports and visualisations. The current data shows small baskets, relatively even weekday activity and popular staple products. Its graph also demonstrates that co-occurrence frequency is not the same as association strength. The notebook cross-check, 57 automated tests and report citations provide a reproducible basis for reviewing the figures and the design's limitations.

# References

Agrawal, R., Imieliński, T. and Swami, A. (1993). ‘Mining association rules between sets of items in large databases’. *Proceedings of the 1993 ACM SIGMOD International Conference on Management of Data*, pp. 207–216. https://doi.org/10.1145/170035.170072

Python Software Foundation (n.d.). ‘`sqlite3` — DB-API 2.0 interface for SQLite databases’. *Python documentation*. https://docs.python.org/3/library/sqlite3.html (accessed 4 December 2026).

Ricci, F., Rokach, L. and Shapira, B. (eds.) (2015). *Recommender Systems Handbook*. 2nd ed. Springer. https://doi.org/10.1007/978-1-4899-7637-6

SQLite (n.d.-a). ‘Query Planning’. https://www.sqlite.org/queryplanner.html (accessed 4 December 2026).

SQLite (n.d.-b). ‘SQLite Foreign Key Support’. https://www.sqlite.org/foreignkeys.html (accessed 4 December 2026).
