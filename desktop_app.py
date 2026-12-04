"""Native desktop dashboard for the supermarket basket analytics project."""
import csv
import json
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from src.activity_logger import ActivityLogger
from src.algorithm_service import CoOccurrenceGraph
from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.pipeline import DataPipeline

BASE_DIR = Path(__file__).resolve().parent
GREEN = "#17483d"
BAR = "#438a70"
INK = "#26352f"
MUTED = "#63716b"


class ChartCanvas(tk.Canvas):
    def __init__(self, parent, title, mode="bar", **kwargs):
        super().__init__(
            parent,
            background="white",
            highlightbackground="#dce6e1",
            highlightthickness=1,
            **kwargs,
        )
        self.title = title
        self.mode = mode
        self.rows = []
        self.label_key = ""
        self.value_key = ""
        self.bind("<Configure>", lambda _event: self.draw())

    def set_data(self, rows, label_key, value_key):
        self.rows = rows
        self.label_key = label_key
        self.value_key = value_key
        self.draw()

    def draw(self):
        self.delete("all")
        width, height = max(self.winfo_width(), 240), max(self.winfo_height(), 140)
        self.create_text(16, 18, text=self.title, anchor="w", fill=GREEN,
                         font=("Segoe UI", 12, "bold"))
        if not self.rows:
            self.create_text(width / 2, height / 2, text="No data to show",
                             fill=MUTED, font=("Segoe UI", 10))
            return
        if self.mode == "line":
            self._draw_line(width, height)
        else:
            self._draw_bars(width, height)

    def _draw_bars(self, width, height):
        rows = self.rows[:12]
        top, bottom = 40, 16
        row_height = (height - top - bottom) / max(len(rows), 1)
        label_width = min(185, max(90, width * 0.34))
        bar_left = label_width + 10
        plot_width = max(width - bar_left - 50, 20)
        peak = max((row[self.value_key] for row in rows), default=0) or 1
        max_chars = max(8, int((label_width - 12) / 7))
        for index, row in enumerate(rows):
            y = top + index * row_height + row_height / 2
            label = str(row[self.label_key])
            if len(label) > max_chars:
                label = label[:max_chars - 1] + "…"
            value = row[self.value_key]
            bar_width = plot_width * value / peak
            self.create_text(10, y, text=label, anchor="w",
                             fill=INK, font=("Segoe UI", 9))
            self.create_rectangle(bar_left, y - 6, bar_left + bar_width, y + 6,
                                  fill=BAR, outline="")
            self.create_text(bar_left + bar_width + 6, y, text=f"{value:,}",
                             anchor="w", fill=MUTED, font=("Segoe UI", 8))

    def _draw_line(self, width, height):
        rows = self.rows
        left, right, top, bottom = 48, 18, 45, 28
        plot_width = max(width - left - right, 10)
        plot_height = max(height - top - bottom, 10)
        values = [row[self.value_key] for row in rows]
        peak = max(values, default=0) or 1
        for step in range(5):
            y = top + plot_height * step / 4
            self.create_line(left, y, width - right, y, fill="#e7eeea")
        points = []
        for index, row in enumerate(rows):
            x = left + (plot_width * index / (len(rows) - 1) if len(rows) > 1
                        else plot_width / 2)
            y = top + plot_height * (1 - row[self.value_key] / peak)
            points.extend((x, y))
            label_step = max(1, (len(rows) + 7) // 8)
            if index % label_step == 0 or index == len(rows) - 1:
                self.create_text(x, height - 12, text=str(row[self.label_key]),
                                 fill=MUTED, font=("Segoe UI", 8))
        if len(points) >= 4:
            self.create_line(*points, fill=BAR, width=2, smooth=True)
        for index in range(0, len(points), 2):
            self.create_oval(points[index] - 3, points[index + 1] - 3,
                             points[index] + 3, points[index + 1] + 3,
                             fill=BAR, outline="white")


class BasketDashboard(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Supermarket Basket Dashboard")
        self.geometry("1180x820")
        self.minsize(900, 650)
        self.configure(background="#f3f6f4")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._configure_style()
        self.connection = None

        try:
            self.data = self._load_data()
        except (FileNotFoundError, ValueError, sqlite3.Error) as error:
            if self.connection is not None:
                self.connection.close()
                self.connection = None
            messagebox.showerror("Could not open dashboard", str(error), parent=self)
            self.destroy()
            return
        self._build_window()

    def _configure_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#f3f6f4")
        style.configure("TLabel", background="#f3f6f4", foreground=INK,
                        font=("Segoe UI", 10))
        style.configure("Header.TLabel", background=GREEN, foreground="white",
                        font=("Segoe UI", 23, "bold"))
        style.configure("Subtitle.TLabel", background=GREEN, foreground="#d9e8e1",
                        font=("Segoe UI", 10))
        style.configure("TNotebook", background="#f3f6f4", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(15, 9), font=("Segoe UI", 10))
        style.map("TNotebook.Tab", background=[("selected", "white")])
        style.configure("Treeview", rowheight=27, font=("Segoe UI", 9),
                        background="white", fieldbackground="white")
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("TButton", padding=(10, 6), font=("Segoe UI", 9))

    def _load_data(self):
        with (BASE_DIR / "config.json").open(encoding="utf-8") as file:
            config = json.load(file)
        logger = ActivityLogger(BASE_DIR / config["log_file"])
        pipeline = DataPipeline(config, BASE_DIR, logger)
        if not pipeline.database_ready():
            pipeline.run()

        db_uri = pipeline.db_path.resolve().as_uri() + "?mode=ro"
        self.connection = sqlite3.connect(db_uri, uri=True)
        analytics = BasketAnalytics(self.connection)
        graph = CoOccurrenceGraph.from_connection(self.connection)
        repository = BasketRepository(self.connection)
        return {
            "summary": analytics.summary(),
            "top_items": analytics.top_items(20),
            "least_items": analytics.least_items(10),
            "members": analytics.most_active_members(20),
            "monthly": analytics.baskets_per_month(),
            "sizes": analytics.basket_size_distribution(),
            "weekdays": analytics.busiest_weekdays(),
            "pairs": graph.top_pairs(20),
            "items": repository.list_items(),
            "record_count": repository.count_records(),
            "repository": repository,
            "graph": graph,
        }

    def _build_window(self):
        header = tk.Frame(self, background=GREEN, padx=24, pady=17)
        header.pack(fill="x")
        ttk.Label(header, text="Supermarket Basket Dashboard",
                  style="Header.TLabel").pack(anchor="w")
        ttk.Label(header, text="Shopping patterns, products, and basket activity",
                  style="Subtitle.TLabel").pack(anchor="w", pady=(3, 0))

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=18, pady=16)
        self._build_overview_tab()
        self._build_products_tab()
        self._build_baskets_tab()
        self._build_related_tab()
        self._build_records_tab()

    def _metric_card(self, parent, title, value):
        card = tk.Frame(parent, background="white", padx=16, pady=12,
                        highlightbackground="#dce6e1", highlightthickness=1)
        tk.Label(card, text=title, background="white", foreground=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w")
        tk.Label(card, text=f"{value:,}", background="white", foreground=GREEN,
                 font=("Segoe UI", 20, "bold")).pack(anchor="w", pady=(4, 0))
        return card

    def _build_overview_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Overview")
        summary = self.data["summary"]
        metrics = [
            ("Baskets", summary["total_baskets"]),
            ("Members", summary["active_members"]),
            ("Products", summary["distinct_items_sold"]),
            ("Units purchased", summary["total_units"]),
        ]
        cards = ttk.Frame(tab)
        cards.pack(fill="x", pady=(0, 10))
        for index, (title, value) in enumerate(metrics):
            self._metric_card(cards, title, value).grid(
                row=0, column=index, sticky="ew", padx=(0 if index == 0 else 8, 0)
            )
            cards.columnconfigure(index, weight=1, uniform="metrics")
        tk.Label(
            tab,
            text=(f"Purchase dates: {summary['first_purchase']} to {summary['last_purchase']}   ·   "
                  f"Average {summary['avg_items_per_basket']:.2f} item lines per basket"),
            background="#f3f6f4", foreground=MUTED, font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(0, 12))

        charts = ttk.Frame(tab)
        charts.pack(fill="both", expand=True)
        charts.columnconfigure((0, 1), weight=1, uniform="overview")
        charts.rowconfigure((0, 1), weight=1, uniform="overview")
        self._chart(charts, "Baskets over time", "line", self.data["monthly"],
                    "month", "baskets", 0, 0)
        self._chart(charts, "Most purchased products", "bar", self.data["top_items"][:10],
                    "item_name", "units", 0, 1)
        self._chart(charts, "Basket size distribution", "bar", self.data["sizes"],
                    "basket_size", "baskets", 1, 0, column_span=2)

    def _chart(self, parent, title, mode, rows, label_key, value_key,
               row, column, column_span=1):
        chart = ChartCanvas(parent, title, mode, height=235)
        chart.grid(row=row, column=column, columnspan=column_span,
                   sticky="nsew", padx=5, pady=5)
        chart.set_data(rows, label_key, value_key)
        return chart

    def _table(self, parent, title, rows, columns, headings, height=10):
        panel = ttk.Frame(parent, padding=(0, 0, 0, 12))
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=title, font=("Segoe UI", 12, "bold")).pack(
            anchor="w", pady=(0, 7)
        )
        table_frame = ttk.Frame(panel)
        table_frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=height)
        for name, heading in zip(columns, headings):
            tree.heading(name, text=heading)
            tree.column(name, width=180 if name in ("item_name", "item_a", "item_b")
                        else 120, anchor="w")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self._fill_table(tree, rows, columns)
        ttk.Button(
            panel,
            text=f"Save {title.lower()} as CSV...",
            command=lambda: self._save_csv(title, rows),
        ).pack(anchor="e", pady=(6, 0))
        return tree

    @staticmethod
    def _fill_table(tree, rows, columns):
        tree.delete(*tree.get_children())
        for row in rows:
            tree.insert("", "end", values=tuple(row[column] for column in columns))

    def _build_products_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Products & members")
        self._table(tab, "Top products", self.data["top_items"],
                    ("item_name", "units", "baskets"),
                    ("Product", "Units purchased", "Baskets"), height=8)
        lower = ttk.Frame(tab)
        lower.pack(fill="both", expand=True)
        lower.columnconfigure((0, 1), weight=1, uniform="product-tables")
        left = ttk.Frame(lower)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right = ttk.Frame(lower)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self._table(left, "Least purchased", self.data["least_items"],
                    ("item_name", "units", "baskets"),
                    ("Product", "Units", "Baskets"), height=7)
        self._table(right, "Most active members", self.data["members"],
                    ("member_id", "baskets", "units"),
                    ("Member", "Baskets", "Units"), height=7)

    def _build_baskets_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Basket activity")
        tab.columnconfigure((0, 1), weight=1, uniform="basket-charts")
        tab.rowconfigure((0, 1), weight=1, uniform="basket-charts")
        self._chart(tab, "Baskets by month", "line", self.data["monthly"],
                    "month", "baskets", 0, 0)
        self._chart(tab, "Baskets by weekday", "bar", self.data["weekdays"],
                    "weekday", "baskets", 0, 1)
        self._chart(tab, "Basket size distribution", "bar", self.data["sizes"],
                    "basket_size", "baskets", 1, 0, column_span=2)

    def _build_related_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Related products")
        self._table(tab, "Products bought together", self.data["pairs"],
                    ("item_a", "item_b", "together"),
                    ("Product", "Often bought with", "Baskets"), height=10)

        chooser = ttk.Frame(tab)
        chooser.pack(fill="x", pady=(4, 8))
        ttk.Label(chooser, text="Find products often bought with:").pack(side="left")
        self.item_choice = tk.StringVar(value=self.data["items"][0] if self.data["items"] else "")
        self.item_box = ttk.Combobox(
            chooser, textvariable=self.item_choice, values=self.data["items"],
            state="readonly", width=35,
        )
        self.item_box.pack(side="left", padx=8)
        self.item_box.bind("<<ComboboxSelected>>", self._show_related)
        self.related_table = self._table(
            tab, "Related products", [], ("item", "together", "confidence", "lift"),
            ("Product", "Baskets together", "Confidence", "Lift"), height=7,
        )
        self._show_related()

    def _show_related(self, _event=None):
        item = self.item_choice.get()
        rows = self.data["graph"].related_items(item, 10) if item else []
        display_rows = [
            {**row, "confidence": f"{row['confidence']:.1%}",
             "lift": f"{row['lift']:.2f}"}
            for row in rows
        ]
        self._fill_table(
            self.related_table, display_rows,
            ("item", "together", "confidence", "lift"),
        )

    def _build_records_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Cleaned records")
        toolbar = ttk.Frame(tab)
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Button(toolbar, text="Previous", command=lambda: self._change_page(-1)).pack(
            side="left"
        )
        self.page_text = ttk.Label(toolbar, text="")
        self.page_text.pack(side="left", padx=10)
        ttk.Button(toolbar, text="Next", command=lambda: self._change_page(1)).pack(
            side="left"
        )
        ttk.Button(toolbar, text="Save this page as CSV...",
                   command=self._export_current_page).pack(side="right")
        self.record_table = ttk.Treeview(
            tab,
            columns=("member_id", "purchase_date", "item_name", "quantity", "basket_id"),
            show="headings",
            height=22,
        )
        for name, heading, width in (
            ("member_id", "Member", 110),
            ("purchase_date", "Date", 140),
            ("item_name", "Product", 250),
            ("quantity", "Quantity", 100),
            ("basket_id", "Basket ID", 210),
        ):
            self.record_table.heading(name, text=heading)
            self.record_table.column(name, width=width, anchor="w")
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=self.record_table.yview)
        self.record_table.configure(yscrollcommand=scrollbar.set)
        self.record_table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.page_size = 50
        self.page = 0
        self._load_record_page()

    def _load_record_page(self):
        page_count = max(1, (self.data["record_count"] + self.page_size - 1)
                         // self.page_size)
        self.page = min(max(self.page, 0), page_count - 1)
        rows = self.data["repository"].list_records(
            limit=self.page_size, offset=self.page * self.page_size
        )
        self._fill_table(
            self.record_table, rows,
            ("member_id", "purchase_date", "item_name", "quantity", "basket_id"),
        )
        self.page_text.configure(
            text=f"Page {self.page + 1} of {page_count}  ·  "
                 f"{self.data['record_count']:,} cleaned item lines"
        )

    def _change_page(self, amount):
        self.page += amount
        self._load_record_page()

    def _export_current_page(self):
        rows = self.data["repository"].list_records(
            limit=self.page_size, offset=self.page * self.page_size
        )
        self._save_csv(f"cleaned records page {self.page + 1}", rows)

    def _save_csv(self, title, rows):
        if not rows:
            messagebox.showinfo("Nothing to export", "There are no rows to save.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            title=f"Save {title} as CSV",
            defaultextension=".csv",
            initialfile=title.lower().replace(" ", "_") + ".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()),
                                        lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as error:
            messagebox.showerror("Export failed", str(error), parent=self)
            return
        messagebox.showinfo("Export complete", f"Saved {len(rows):,} rows to:\n{path}",
                            parent=self)

    def close(self):
        if self.connection is not None:
            self.connection.close()
        self.destroy()


def main():
    app = BasketDashboard()
    app.mainloop()


if __name__ == "__main__":
    main()
