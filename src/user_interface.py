"""The text menu used by the program."""
# sqlite3 is used to catch database errors shown in the menu.
import sqlite3
# webbrowser opens the dashboard in a local web browser.
import webbrowser

from .validators import (
    parse_date,
    parse_item_name,
    parse_member_id,
    parse_month,
    parse_positive_int,
    parse_quantity,
    parse_year,
)

BASKET_COLUMNS = ["transaction_id", "member_id", "purchase_date", "items"]
BASKET_HEADERS = ["ID", "Member", "Date", "Items"]


class UserInterface:
    def __init__(self, repo, analytics, graph_factory, visualiser, exporter, logger,
                 search_limit=20, input_fn=input, output_fn=print,
                 sql_console=None, refresh_fn=None):
        # Save all objects needed by the menu.
        self.repo = repo
        self.sql = sql_console
        self.refresh_fn = refresh_fn
        self.analytics = analytics
        self.graph_factory = graph_factory
        self.visualiser = visualiser
        self.exporter = exporter
        self.log = logger
        self.limit = search_limit
        self.inp = input_fn
        self.out = output_fn
        self._graph = None          # built on first use, rebuilt after any change

    # Small helper functions
    def _say(self, text=""):
        self.out(text)

    def _ask(self, prompt, parser):
        """Ask until the answer is valid. A blank answer cancels and returns None."""
        while True:
            raw = self.inp(f"{prompt} (blank to cancel): ").strip()
            if raw == "":
                return None
            try:
                return parser(raw)
            except ValueError as err:
                self._say(f"  ! {err}")

    def _confirm(self, question):
        return self.inp(f"{question} (y/n): ").strip().lower() in ("y", "yes")

    def _menu(self, title, options):
        """Show numbered options and return the chosen number (0 = back/exit)."""
        while True:
            self._say(f"\n=== {title} ===")
            for number, label in enumerate(options, 1):
                self._say(f"  {number}. {label}")
            self._say("  0. Exit" if title == "Main menu" else "  0. Back")
            choice = self.inp("Choose: ").strip()
            if choice.isdigit() and 0 <= int(choice) <= len(options):
                return int(choice)
            self._say("  ! Please enter one of the numbers shown.")

    @staticmethod
    def _fmt(value):
        return f"{value:.2f}" if isinstance(value, float) else str(value)

    def _table(self, rows, columns, headers=None):
        if not rows:
            self._say("  (no results)")
            return
        headers = headers or columns
        data = [[self._fmt(row[c]) for c in columns] for row in rows]
        widths = [max(len(h), *(len(r[i]) for r in data)) for i, h in enumerate(headers)]
        self._say("  " + "  ".join(h.ljust(w) for h, w in zip(headers, widths)))
        self._say("  " + "  ".join("-" * w for w in widths))
        for row in data:
            self._say("  " + "  ".join(cell.ljust(w) for cell, w in zip(row, widths)))

    def _print_basket(self, basket):
        self._say(f"  Basket {basket['transaction_id']} | member {basket['member_id']} "
                  f"| {basket['purchase_date']}")
        for line in basket["lines"]:
            self._say(f"    - {line['item_name']} x{line['quantity']}")

    def _show_baskets(self, rows):
        self._table(rows, BASKET_COLUMNS, BASKET_HEADERS)
        if len(rows) >= self.limit:
            self._say(f"  (showing the latest {self.limit} results)")

    def _ask_existing_item(self, prompt="Item name"):
        while True:
            name = self._ask(prompt, parse_item_name)
            if name is None or self.repo.item_exists(name):
                return name
            hints = self.repo.suggest_items(name)
            extra = f" Did you mean: {', '.join(hints)}?" if hints else ""
            self._say(f"  ! '{name}' is not in the database.{extra}")

    def _ask_basket(self):
        tx = self._ask("Basket (transaction) ID", parse_positive_int)
        if tx is None:
            return None
        basket = self.repo.get_basket(tx)
        if basket is None:
            self._say("  ! No basket with that ID.")
            return None
        self._print_basket(basket)
        return basket

    def _get_graph(self):
        if self._graph is None:
            self._say("  Building the item graph...")
            self._graph = self.graph_factory()
        return self._graph

    # Main program menu
    def run(self):
        self._say("Supermarket Basket Analysis")
        labels = ["Load or refresh the dataset", "View cleaned records",
                  "Search and filter baskets", "Add a purchase (create)",
                  "Update a basket", "Delete from a basket", "Run SQL queries",
                  "Analytics", "Related items (also bought)", "Charts dashboard",
                  "Export reports (CSV and text)"]
        handlers = [self._refresh_dataset, self._view_records, self._search_menu,
                    self._add_purchase, self._update_menu, self._delete_menu,
                    self._sql_menu, self._analytics_menu, self._related_menu,
                    self._charts, self._export]
        try:
            while True:
                choice = self._menu("Main menu", labels)
                if choice == 0:
                    break
                try:
                    handlers[choice - 1]()
                except sqlite3.Error as err:
                    self.log.error(f"Database error: {err}")
                    self._say(f"  ! Database error: {err}")
        except (EOFError, KeyboardInterrupt):
            self._say("")
        self._say("Goodbye.")

    # Load or refresh the dataset (runs the load -> clean -> store pipeline again)
    def _refresh_dataset(self):
        if self.refresh_fn is None:
            self._say("  ! Refreshing is not available in this session.")
            return
        self._say("  This rebuilds the database from the original CSV file.")
        self._say("  Purchases you added, changed or deleted in this menu will be lost.")
        if not self._confirm("Continue?"):
            self._say("  Cancelled.")
            return
        self.repo.conn.commit()
        try:
            result = self.refresh_fn()
        except (FileNotFoundError, ValueError) as err:
            self.log.error(f"Refresh failed: {err}")
            self._say(f"  ! Could not refresh the dataset: {err}")
            return
        self._graph = None
        self.log.info("REFRESH dataset rebuilt from CSV")
        self._say("  Dataset refreshed. Cleaning report:")
        for key, value in result["cleaning"].items():
            self._say(f"    {key.replace('_', ' '):<28}{value}")
        self._say("  Database table counts:")
        for key, value in result["tables"].items():
            self._say(f"    {key.replace('_', ' '):<28}{value}")

    # Browse the cleaned records a page at a time
    def _view_records(self):
        page_size = 15
        offset = 0
        total = self.repo.count_records()
        if total == 0:
            self._say("  (the database has no records)")
            return
        while True:
            rows = self.repo.list_records(page_size, offset)
            self._say(f"\n  Cleaned records {offset + 1}-{offset + len(rows)} of {total}")
            self._table(rows, ["member_id", "purchase_date", "item_name", "quantity", "basket_id"],
                        ["Member", "Date", "Item", "Qty", "Basket ID"])
            answer = self.inp("  n = next page, p = previous page, blank = back: ").strip().lower()
            if answer == "":
                return
            if answer == "n":
                if offset + page_size < total:
                    offset += page_size
                else:
                    self._say("  (this is the last page)")
            elif answer == "p":
                offset = max(0, offset - page_size)
            else:
                self._say("  ! Please type n, p or leave it blank.")

    # Run SQL queries (read-only)
    def _sql_menu(self):
        if self.sql is None:
            self._say("  ! The SQL console is not available in this session.")
            return
        while True:
            choice = self._menu("Run SQL queries", [
                "Run an example query", "Write my own SELECT query"])
            if choice == 0:
                return
            if choice == 1:
                examples = self.sql.examples()
                number = self._menu("Example queries", [title for title, _ in examples])
                if number:
                    self._execute_sql(examples[number - 1][1])
            else:
                self._say("  Tables: members, items, transactions, basket_items.")
                self._say("  Type ONE read-only SELECT query on a single line.")
                query = self._ask("SQL", lambda text: text)
                if query:
                    self._execute_sql(query)

    def _execute_sql(self, query):
        self._say(f"\n  SQL: {query}")
        try:
            columns, rows, truncated = self.sql.run(query)
        except ValueError as err:
            self._say(f"  ! {err}")
            return
        self._table(rows, columns)
        if truncated:
            self._say(f"  (showing the first {len(rows)} rows)")

    # Search menu
    def _search_menu(self):
        while True:
            choice = self._menu("Search baskets", [
                "By member number", "By item", "By date range", "By basket (transaction) ID",
                "By month", "By year", "By basket size"])
            if choice == 0:
                return
            if choice == 1:
                member = self._ask("Member number", parse_member_id)
                if member is not None:
                    self._show_baskets(self.repo.find_by_member(member, self.limit))
            elif choice == 2:
                item = self._ask_existing_item()
                if item is not None:
                    self._show_baskets(self.repo.find_by_item(item, self.limit))
            elif choice == 3:
                start = self._ask("Start date (dd-mm-yyyy)", parse_date)
                end = self._ask("End date (dd-mm-yyyy)", parse_date) if start else None
                if start and end:
                    if start > end:
                        self._say("  ! The start date must not be after the end date.")
                    else:
                        self._show_baskets(self.repo.find_by_date_range(start, end, self.limit))
            elif choice == 4:
                self._ask_basket()
            elif choice == 5:
                month = self._ask("Month (yyyy-mm)", parse_month)
                if month is not None:
                    self._show_baskets(self.repo.find_by_month(month, self.limit))
            elif choice == 6:
                year = self._ask("Year (yyyy)", parse_year)
                if year is not None:
                    self._show_baskets(self.repo.find_by_year(year, self.limit))
            elif choice == 7:
                size = self._ask("Exact basket size (distinct items)", parse_positive_int)
                if size is not None:
                    self._show_baskets(self.repo.find_by_basket_size(size, self.limit))
            self.log.info(f"SEARCH option {choice}")

    # Add a purchase
    def _add_purchase(self):
        member = self._ask("Member number", parse_member_id)
        if member is None:
            return
        if not self.repo.member_exists(member):
            self._say("  (new member - they will be created)")
        date = self._ask("Purchase date (dd-mm-yyyy)", parse_date)
        if date is None:
            return
        item = self._ask("Item name", parse_item_name)
        if item is None:
            return
        allow_new = False
        if not self.repo.item_exists(item):
            hints = self.repo.suggest_items(item)
            extra = f" Did you mean: {', '.join(hints)}?" if hints else ""
            self._say(f"  '{item}' is not an existing item.{extra}")
            if not self._confirm(f"Add '{item}' as a NEW item?"):
                return
            allow_new = True
        quantity = self._ask("Quantity", parse_quantity)
        if quantity is None:
            return
        tx = self.repo.add_purchase(member, date, item, quantity, allow_new_item=allow_new)
        self._graph = None
        self._say("  Saved.")
        self._print_basket(self.repo.get_basket(tx))

    # Update menu
    def _update_menu(self):
        basket = self._ask_basket()
        if basket is None:
            return
        tx = basket["transaction_id"]
        choice = self._menu("Update basket", [
            "Change an item's quantity", "Replace an item with a different item",
            "Change the purchase date"])
        if choice == 0:
            return
        try:
            if choice == 1:
                item = self._ask_existing_item("Item to change")
                quantity = self._ask("New quantity", parse_quantity) if item else None
                if item is None or quantity is None:
                    return
                self.repo.update_quantity(tx, item, quantity)
            elif choice == 2:
                old = self._ask_existing_item("Item to replace")
                new = self._ask_existing_item("Replacement item") if old else None
                if old is None or new is None:
                    return
                self.repo.replace_item(tx, old, new)
            else:
                date = self._ask("New date (dd-mm-yyyy)", parse_date)
                if date is None:
                    return
                self.repo.update_basket_date(tx, date)
        except (LookupError, ValueError) as err:
            self._say(f"  ! {err}")
            return
        self._graph = None
        self._say("  Updated.")
        self._print_basket(self.repo.get_basket(tx))

    # Delete menu
    def _delete_menu(self):
        basket = self._ask_basket()
        if basket is None:
            return
        tx = basket["transaction_id"]
        choice = self._menu("Delete", ["Remove one item from this basket",
                                       "Delete the whole basket"])
        try:
            if choice == 1:
                item = self._ask_existing_item("Item to remove")
                if item is None:
                    return
                emptied = self.repo.remove_item(tx, item)
                self._say("  Item removed." + (" The basket was empty, so it was deleted too."
                                              if emptied else ""))
            elif choice == 2:
                if not self._confirm(f"Permanently delete basket {tx}?"):
                    self._say("  Cancelled.")
                    return
                self.repo.delete_basket(tx)
                self._say("  Basket deleted.")
            else:
                return
        except LookupError as err:
            self._say(f"  ! {err}")
            return
        self._graph = None

    # Analytics menu
    def _analytics_menu(self):
        while True:
            choice = self._menu("Analytics", [
                "Summary", "Top 10 most purchased items", "10 least purchased items",
                "10 most active members", "Basket size distribution",
                "Baskets per month", "Busiest days of the week"])
            if choice == 0:
                return
            if choice == 1:
                for key, value in self.analytics.summary().items():
                    self._say(f"  {key.replace('_', ' ').capitalize():<24}{value}")
            elif choice == 2:
                self._table(self.analytics.top_items(10), ["item_name", "units", "baskets"],
                            ["Item", "Units", "Baskets"])
            elif choice == 3:
                self._table(self.analytics.least_items(10), ["item_name", "units", "baskets"],
                            ["Item", "Units", "Baskets"])
            elif choice == 4:
                self._table(self.analytics.most_active_members(10),
                            ["member_id", "baskets", "units"], ["Member", "Baskets", "Units"])
            elif choice == 5:
                self._table(self.analytics.basket_size_distribution(),
                            ["basket_size", "baskets"], ["Different items", "Baskets"])
            elif choice == 6:
                self._table(self.analytics.baskets_per_month(), ["month", "baskets"],
                            ["Month", "Baskets"])
            elif choice == 7:
                self._table(self.analytics.busiest_weekdays(), ["weekday", "baskets"],
                            ["Day", "Baskets"])
            self.log.info(f"ANALYTICS option {choice}")

    # Related items menu
    def _related_menu(self):
        while True:
            choice = self._menu("Related items", [
                "Customers who bought an item also bought...",
                "Suggest items for a basket (several items)",
                "Strongest item pairs overall", "Graph statistics"])
            if choice == 0:
                return
            graph = self._get_graph()
            if choice == 1:
                item = self._ask_existing_item()
                if item is None:
                    continue
                rows = [{"item": r["item"], "together": r["together"],
                         "confidence": f"{r['confidence'] * 100:.1f}%",
                         "lift": round(r["lift"], 2)} for r in graph.related_items(item, 5)]
                self._table(rows, ["item", "together", "confidence", "lift"],
                            ["Also bought", "Baskets together", "Confidence", "Lift"])
            elif choice == 2:
                raw = self.inp("Items, separated by commas (blank to cancel): ").strip()
                if not raw:
                    continue
                items = []
                for part in raw.split(","):
                    try:
                        name = parse_item_name(part)
                    except ValueError:
                        continue
                    if self.repo.item_exists(name):
                        items.append(name)
                    else:
                        self._say(f"  ! Ignoring unknown item '{name}'.")
                if items:
                    self._table(graph.recommend(items, 5), ["item", "score"],
                                ["Suggested item", "Score"])
            elif choice == 3:
                self._table(graph.top_pairs(10), ["item_a", "item_b", "together"],
                            ["Item A", "Item B", "Baskets together"])
            elif choice == 4:
                self._say(f"  Items (nodes):          {graph.number_of_nodes()}")
                self._say(f"  Item pairs (edges):     {graph.number_of_edges()}")
                self._say(f"  Baskets analysed:       {graph.basket_count}")
            self.log.info(f"GRAPH option {choice}")

    # Charts and export
    def _charts(self):
        paths = self.visualiser.build_dashboard(self.analytics, self._get_graph())
        self._say("  Charts saved:")
        for path in paths.values():
            self._say(f"    {path}")
        if self._confirm("Open the dashboard in your browser?"):
            webbrowser.open(paths["dashboard"].resolve().as_uri())

    def _export(self):
        choice = self._menu("Export reports", [
            "Export the standard analytics reports",
            "Search and export filtered baskets to CSV"])
        if choice == 0:
            return
        if choice == 1:
            paths = self.exporter.export_all(self.analytics, self._get_graph())
            self._say("  Files written:")
            for path in paths:
                self._say(f"    {path}")
            return

        rows = None
        filter_choice = self._menu("Export filter", [
            "By member number", "By item", "By date range", "By month",
            "By year", "By basket size"])
        if filter_choice == 1:
            member = self._ask("Member number", parse_member_id)
            if member is not None:
                rows = self.repo.find_by_member(member, 10000)
        elif filter_choice == 2:
            item = self._ask_existing_item()
            if item is not None:
                rows = self.repo.find_by_item(item, 10000)
        elif filter_choice == 3:
            start = self._ask("Start date (dd-mm-yyyy)", parse_date)
            end = self._ask("End date (dd-mm-yyyy)", parse_date) if start else None
            if start and end:
                if start > end:
                    self._say("  ! The start date must not be after the end date.")
                else:
                    rows = self.repo.find_by_date_range(start, end, 10000)
        elif filter_choice == 4:
            month = self._ask("Month (yyyy-mm)", parse_month)
            if month is not None:
                rows = self.repo.find_by_month(month, 10000)
        elif filter_choice == 5:
            year = self._ask("Year (yyyy)", parse_year)
            if year is not None:
                rows = self.repo.find_by_year(year, 10000)
        elif filter_choice == 6:
            size = self._ask("Exact basket size (distinct items)", parse_positive_int)
            if size is not None:
                rows = self.repo.find_by_basket_size(size, 10000)

        if rows is not None:
            path = self.exporter.export_csv("filtered_baskets", rows)
            self._say(f"  Wrote {len(rows)} baskets to {path}")
            self.log.info(f"EXPORT filtered baskets: {len(rows)} rows")
