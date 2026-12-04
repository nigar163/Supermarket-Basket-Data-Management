"""Saves analytics results to CSV and text files."""
# csv writes and formats the exported data.
import csv
# Path represents the output folder.
from pathlib import Path

from .activity_logger import NullLogger


class ReportExporter:
    def __init__(self, output_dir, logger=None):
        # Store the destination folder.
        self.output_dir = Path(output_dir)
        # Create the destination folder if needed.
        self.output_dir.mkdir(parents=True, exist_ok=True)
        # Use a real logger or a logger that does nothing.
        self.log = logger or NullLogger()

    def export_csv(self, name, rows):
        """Write a list of dictionaries to outputs/<name>.csv and return the path."""
        # Build the full CSV file path.
        path = self.output_dir / f"{name}.csv"
        # Open the file for writing in UTF-8.
        with open(path, "w", newline="", encoding="utf-8") as f:
            # Write rows only when there is at least one row.
            if rows:
                writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        return path

    def export_summary(self, summary, name="analytics_summary"):
        path = self.output_dir / f"{name}.txt"
        lines = ["Supermarket basket analysis - summary", ""]
        for key, value in summary.items():
            lines.append(f"{key.replace('_', ' ').capitalize()}: {value}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def export_all(self, analytics, graph):
        """Export the standard set of reports. Returns the list of file paths."""
        paths = [
            self.export_summary(analytics.summary()),
            self.export_csv("top_items", analytics.top_items(20)),
            self.export_csv("least_items", analytics.least_items(20)),
            self.export_csv("most_active_members", analytics.most_active_members(20)),
            self.export_csv("baskets_per_month", analytics.baskets_per_month()),
            self.export_csv("basket_size_distribution", analytics.basket_size_distribution()),
            self.export_csv("busiest_weekdays", analytics.busiest_weekdays()),
            self.export_csv("item_pairs", graph.top_pairs(20)),
        ]
        self.log.info(f"EXPORT wrote {len(paths)} files to {self.output_dir}")
        return paths
