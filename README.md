# Supermarket Basket Data Management and Analytics

<!-- This README explains how to install, run and test the project. -->
<!-- The project requires Python 3.9 or newer. -->

A Python application that loads, cleans, stores, queries, analyses, visualises and manages
supermarket basket data (`Member_number`, `Date`, `itemDescription`). Programming for
Artificial Intelligence (WM9QF-15) individual assessment.

## Requirements

* Python 3.9 or newer (developed and tested on 3.12)
* The application uses the Python standard library, including Tkinter for its desktop
  dashboard. Tkinter is included with most Windows Python installations.

## Installation

1. Put the project folder anywhere, e.g. `C:\Users\shanta\Documents\files`.
2. Obtain the original assessment dataset separately (it is excluded from Git) and place
   it at `data\Supermarket_dataset_PAI.csv`.
3. Open a terminal in the project folder (Command Prompt, PowerShell or VS Code terminal).

## Running

```
python main.py              # interactive menu (builds the database on first run)
python main.py --rebuild    # re-run load -> clean -> store, then open the menu
python main.py --report     # no menu: export all CSV reports and draw all charts
python main.py --pipeline   # only run load -> clean -> store and print the cleaning report
```

On first run the program loads the CSV, cleans it, writes `data/cleaned_baskets.csv`, and
builds `data/supermarket.db`. Later runs reuse the database.

### Desktop dashboard

Double-click `launch_dashboard.bat` or start it from the project folder:

```
python desktop_app.py
```

The dashboard opens in its own desktop window (no browser or extra packages required).
It includes summary cards, charts, related-product insights, CSV exports, and a paged view
of cleaned records. The dashboard reads the database without changing it; if the database
is not ready yet, it prepares it from the source CSV on startup.

### Menu options

| # | Option | What it does |
|---|--------|--------------|
| 1 | Load or refresh the dataset | re-runs load -> clean -> store from the CSV and shows the cleaning report (asks to confirm, because menu changes are discarded) |
| 2 | View cleaned records | browse the cleaned basket records a page at a time (`n` next, `p` previous) |
| 3 | Search and filter baskets | by member, item, date range, basket ID, month, year, or exact basket size |
| 4 | Add a purchase | **Create**: new basket, or add to an existing one |
| 5 | Update a basket | **Update**: change quantity, replace an item, change date |
| 6 | Delete from a basket | **Delete**: one item, or the whole basket (asks to confirm) |
| 7 | Run SQL queries | nine example queries (the SQL is shown), or type your own read-only `SELECT` |
| 8 | Analytics | summary, top/least items, active members, basket sizes, monthly, weekday |
| 9 | Related items | "customers who bought X also bought...", basket suggestions, top pairs, graph stats |
| 10 | Charts dashboard | writes 5 SVG charts and `outputs/dashboard.html` |
| 11 | Export reports | writes standard reports or exports search-filtered baskets to CSV |

The SQL console accepts a single `SELECT` only, and SQLite's `query_only` switch is turned on
while it runs, so a query can never change the data.

Type a blank line at any prompt to cancel. Invalid input (bad dates, negative numbers,
unknown items) is rejected with a message and the question is asked again.

## Running the tests

```
python -m unittest discover -s tests -v
```

Tests cover loading, cleaning, validation, month/year/basket-size filtering, the database
schema, all CRUD operations, SQL-injection safety, analytics, the graph algorithm, exports,
the read-only SQL console and the menu itself (driven with scripted input).

## Project layout

```
main.py                  entry point (wires the classes together, command-line options)
desktop_app.py           native desktop dashboard for analytics and cleaned records
launch_dashboard.bat     Windows double-click launcher for the desktop dashboard
config.json              file paths, date format, required columns, search limit
src/
  data_loader.py         DataLoader: reads the CSV, checks required columns
  data_cleaner.py        DataCleaner: missing values, names, dates, duplicates, basket ID
  database_manager.py    DatabaseManager: schema, keys, indexes, bulk loading
  pipeline.py            DataPipeline: load -> clean -> store in one step
  basket_repository.py   BasketRepository: parameterised SQL search + create/update/delete
  basket_analytics.py    BasketAnalytics: SQL summaries
  algorithm_service.py   CoOccurrenceGraph: finds items bought together
  visualisation_service.py  VisualisationService: SVG charts and HTML dashboard
  report_exporter.py     ReportExporter: CSV / text exports
  activity_logger.py     ActivityLogger: timestamped audit log (outputs/activity.log)
  validators.py          input parsing and validation
  sql_console.py         SqlConsole: safe, read-only SQL queries from the menu
  user_interface.py      UserInterface: command-line menu
tests/test_system.py     unit tests (data, database, CRUD, analytics, graph, exports)
tests/test_menu_and_sql.py   unit tests (menu, SQL console, paging, refresh)
sql/schema.sql           database schema
sql/example_queries.sql  14 example queries (run with sqlite3 or DB Browser)
docs/example_query_outputs.txt   the real output of those queries
docs/Reflective_Report.md        reflective report
data/                    raw CSV, cleaned CSV, SQLite database
outputs/                 reports, charts, dashboard and the activity log
```

## Key design decisions

* **Duplicates.** The dataset has no quantity column. A repeated member + date + item row is
  treated as *multiple units bought in the same basket*, not an accidental duplicate. Repeats
  are collapsed into one row with `quantity` (759 rows), so no purchase is lost.
* **Basket ID.** A basket is one member on one date (`basket_id = member_yyyymmdd`, and a
  `UNIQUE(member_id, purchase_date)` constraint in the database).
* **Dates** are parsed day-first (`dd-mm-yyyy`) and stored as ISO text (`yyyy-mm-dd`).
* **Data structure.** An item co-occurrence graph (nodes = items, weighted edges = baskets
  containing both) with heap-based top-k algorithms. Big-O analysis is in
  `src/algorithm_service.py` and the report.
* **Limitations.** There is no price, revenue or branch data, so all analysis is about basket
  behaviour, not financial performance.

## Example SQL

```
sqlite3 data/supermarket.db < sql/example_queries.sql
```

(or open `data/supermarket.db` in DB Browser for SQLite). Real outputs are in
`docs/example_query_outputs.txt`.
