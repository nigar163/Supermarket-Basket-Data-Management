"""Supermarket basket data and analytics program.

Run with:
    python main.py              Start the menu (build the database if needed)
    python main.py --rebuild    Load, clean and store the data again
    python main.py --report     Export reports and charts, then exit
    python main.py --pipeline   Load, clean and store the data, then exit

Only the Python standard library is needed.
"""
import argparse
# sqlite3 is used to open and work with the SQLite database.
import json
import sqlite3
import sys
from pathlib import Path

# Get the folder that contains this main.py file.
BASE_DIR = Path(__file__).resolve().parent
# Put the project folder on the Python path so src imports work.
sys.path.insert(0, str(BASE_DIR))

# Import the classes used by the program.
from src.activity_logger import ActivityLogger
from src.algorithm_service import CoOccurrenceGraph
from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.pipeline import DataPipeline
from src.report_exporter import ReportExporter
from src.sql_console import SqlConsole
from src.user_interface import UserInterface
from src.visualisation_service import VisualisationService


def load_config():
    # Find the configuration file beside main.py.
    config_path = BASE_DIR / "config.json"
    # Stop with a clear message if the file is missing.
    if not config_path.exists():
        sys.exit(f"config.json not found. Expected it at: {config_path}")

    # Open the JSON file and read it as a Python dictionary.
    with open(config_path, encoding="utf-8") as f:
        return json.load(f)


def print_pipeline_result(result):
    # Show how many original CSV rows were loaded.
    print("Loaded", result["raw_rows"], "raw rows")
    print("\nCleaning report:")
    # Print every cleaning statistic in the report.
    for key, value in result["cleaning"].items():
        print(f"  {key}: {value}")

    print("\nDatabase table counts:")
    # Print how many records were created in each database table.
    for key, value in result["tables"].items():
        print(f"  {key}: {value}")


def connect(db_path):
    # Open a connection to the SQLite database.
    connection = sqlite3.connect(db_path)
    # Make sure related-table rules are checked.
    connection.execute("PRAGMA foreign_keys = ON")
    # Give the connection back to the caller.
    return connection


def make_graph(connection):
    # Build the item relationship graph from database tables.
    return CoOccurrenceGraph.from_connection(connection)


def main():
    # Create the command-line argument parser.
    parser = argparse.ArgumentParser(description="Supermarket basket analytics system")
    # --rebuild tells the program to rebuild the database.
    parser.add_argument("--rebuild", action="store_true",
                        help="rebuild the database from the CSV before starting")
    # --report tells the program to create reports and then stop.
    parser.add_argument("--report", action="store_true",
                        help="export reports and charts, then exit")
    # --pipeline tells the program to only prepare the data.
    parser.add_argument("--pipeline", action="store_true",
                        help="load, clean and store the data, then exit")
    # Read the command-line arguments supplied by the user.
    args = parser.parse_args()

    # Read paths and settings from config.json.
    cfg = load_config()
    # Make the absolute output folder path.
    out_dir = BASE_DIR / cfg["outputs_dir"]
    # Create the activity logger.
    logger = ActivityLogger(BASE_DIR / cfg["log_file"])
    # Create the pipeline used to load, clean and store the data.
    pipeline = DataPipeline(cfg, BASE_DIR, logger)

    try:
        # Prepare data when rebuilding, running pipeline-only, or finding no ready database.
        if args.rebuild or args.pipeline or not pipeline.database_ready():
            print("Preparing the dataset (load -> clean -> store)...")
            # Run the pipeline and print its result.
            print_pipeline_result(pipeline.run())
            # Pipeline mode should finish here instead of opening the menu.
            if args.pipeline:
                return
    except (FileNotFoundError, ValueError) as err:
        # Record pipeline problems in the activity log.
        logger.error(f"Pipeline failed: {err}")
        # Display a message and stop the program.
        sys.exit(f"Could not prepare the data: {err}")

    # Open the SQLite database after the data is ready.
    conn = connect(pipeline.db_path)
    try:
        # Create the repository for database changes.
        repo = BasketRepository(conn, logger)
        # Create the analytics object for reports and totals.
        analytics = BasketAnalytics(conn)
        # Create the object that draws charts.
        visualiser = VisualisationService(out_dir, logger)
        # Create the object that exports CSV and text reports.
        exporter = ReportExporter(out_dir, logger)

        if args.report:
            # Build the graph once for report export.
            graph = make_graph(conn)
            # Export all CSV and text files.
            for path in exporter.export_all(analytics, graph):
                print(f"Wrote {path}")
            # Export charts and the dashboard.
            for path in visualiser.build_dashboard(analytics, graph).values():
                print(f"Wrote {path}")
            # Report mode exits without using the menu.
            return

        # Rebuild the graph if the menu needs a fresh copy.
        def get_graph():
            return make_graph(conn)

        # Write session start and end messages to the log.
        logger.info("SESSION started")
        UserInterface(repo, analytics, get_graph, visualiser, exporter, logger,
                      search_limit=cfg.get("search_limit", 20),
                      sql_console=SqlConsole(conn, logger),
                      refresh_fn=pipeline.run).run()
        logger.info("SESSION ended")
    finally:
        # Always close the database connection.
        conn.close()


if __name__ == "__main__":
    main()
