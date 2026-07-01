import sqlite3
from utils.logger import get_logger

logger = get_logger(__name__)


class Database:
    """SQLite implementation of the Database handler"""

    def __init__(self):
        self.db_conn = None
        self.cursor = None
        self.insertion_failure = []
        self._is_closed = False

    def connect(self, db_name):
        """
        db_params for SQLite usually just needs 'database' (the file path).
        Example: db_params = {'database': 'my_data.db'}
        """
        success = False
        try:
            # SQLite connects to a file path
            self.db_conn = sqlite3.connect(db_name)
            # Enable autocommit behavior similar to your PG setup if desired,
            # though SQLite usually handles transactions via commit()
            self.db_conn.isolation_level = None
            self.cursor = self.db_conn.cursor()
            success = True
            self._is_closed = False
        except sqlite3.Error as e:
            success = False
            logger.error(f"Exception during connect: {e}")
        return success

    def create_table(self, table_name, column_info):
        parent_table_failures = []

        def _execute_create(name, info):
            cols = info.get("columns", {})
            pk = info.get("primary_key", [])
            col_def = ", ".join([f"{c_name} {c_type}" for c_name, c_type in cols.items()])
            pk_def = f", PRIMARY KEY ({', '.join(pk)})" if pk else ""

            sql = f"CREATE TABLE IF NOT EXISTS {name} ({col_def}{pk_def})"
            self.cursor.execute(sql)

        try:
            _execute_create(table_name, column_info)
            logger.debug(f"Table {table_name} created successfully.")
        except sqlite3.Error as e:
            msg = f"SQLite Error: {e}"
            logger.error(msg)
            parent_table_failures.append(msg)

        return parent_table_failures

    def insert_data(self, table, col, data):
        try:
            if len(col) != len(data):
                logger.error("Number of columns and data elements must match.")
                return

            # SQLite uses '?' as placeholder
            placeholders = ", ".join(['?'] * len(col))
            query = f"INSERT INTO {table} ({', '.join(col)}) VALUES ({placeholders})"
            with self.db_conn:
                self.cursor.execute(query, data)

        except (sqlite3.IntegrityError, sqlite3.Error) as e:
            logger.warning(f"Exception in insert_data : {e}")
            self.insertion_failure.append(str(e))

    def bulk_insert(self, table, col, data):
        """Uses executemany for efficient SQLite bulk inserts"""
        try:
            placeholders = ", ".join(['?'] * len(col))
            query = f"INSERT INTO {table} ({', '.join(col)}) VALUES ({placeholders})"
            with self.db_conn:
                self.cursor.executemany(query, data)
            logger.debug(f"Bulk data inserted into {table}")
        except sqlite3.Error as e:
            if self.db_conn: self.db_conn.rollback()
            logger.error(f"Bulk insert failed: {e}")
            self.insertion_failure.append(str(e))

    def delete_all_table(self, table_name):
        try:
            # SQLite does not support CASCADE in DROP TABLE
            self.cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
            logger.debug(f"Deleted table {table_name}")
        except sqlite3.Error as e:
            logger.error(f"Exception in delete table: {e}")

    def delete_rows(self, table):
        """SQLite uses DELETE FROM instead of TRUNCATE"""
        try:
            self.cursor.execute(f"DELETE FROM {table}")
            # To reset auto-increment counters in SQLite:
            self.cursor.execute("DELETE FROM sqlite_sequence WHERE name=?", (table,))
            return True
        except sqlite3.Error as e:
            logger.error(f"Exception in delete rows : {e}")
            return False

    def select_all(self, table, columns=None, where=None, orderby=None, limit=None, distinct=False):
        cols = "*" if columns is None else ", ".join(columns)
        dist_str = "DISTINCT " if distinct else ""

        query = f"SELECT {dist_str}{cols} FROM {table}"
        if where: query += f" WHERE {where}"
        if orderby: query += f" ORDER BY {orderby}"
        if limit: query += f" LIMIT {limit}"

        try:
            self.cursor.execute(query)
            return self.cursor.fetchall()
        except sqlite3.Error as e:
            logger.error(f"Exception in select all : {e}")
            return None

    def select_with_join(self, table, columns, on, join_table, join='inner', where=None):
        """Note: SQLite does NOT support RIGHT JOIN or FULL OUTER JOIN."""
        cols = ", ".join(columns)
        join_type = "INNER JOIN"
        if join.lower() == "left":
            join_type = "LEFT JOIN"
        elif join.lower() == "right":
            logger.warning("SQLite does not support RIGHT JOIN. Defaulting to INNER.")

        query = f"SELECT {cols} FROM {table} {join_type} {join_table} ON {on}"
        if where: query += f" WHERE {where}"

        try:
            self.cursor.execute(query)
            return self.cursor.fetchall()
        except sqlite3.Error as e:
            logger.error(f"Exception in select with join: {e}")
            return None

    def update_flash_end(self, table, flash_id, end_time, status, failure_reason=None):
        try:
            # Use an f-string for the table name, and ? for the data values
            query = f"""
                UPDATE {table}
                SET end_ts = ?,
                    dur_minutes = (julianday(?) - julianday(start_ts)) * 1440,
                    status = ?,
                    failure_reason = ?
                WHERE flash_id = ?
            """

            with self.db_conn:
                self.cursor.execute(query, (end_time, end_time, status, failure_reason, flash_id))
        except sqlite3.Error as e:
            logger.warning(f"Exception in update flash table: {e}")

    def commit(self):
        if self.db_conn:
            self.db_conn.commit()

    def close(self):
        """Cleanly close the cursor and connection."""
        try:
            if self._is_closed:
                return  # Exit early if already closed
            if hasattr(self, 'cursor') and self.cursor:
                self.cursor.close()
            if hasattr(self, 'db_conn') and self.db_conn:
                self.db_conn.close()
            self._is_closed = True
            logger.debug("Database connection closed successfully.")
        except Exception as e:
            # We catch a general Exception here because sqlite3.Error
            # might be None during interpreter shutdown.
            if "closed database" in str(e).lower():
                self._is_closed = True
            else:
                logger.warning(f"Error while closing database: {e}")

    def __del__(self):
        """Object destructor to ensure connection doesn't hang."""
        if hasattr(self, 'db_conn') and self.db_conn is not None:
            try:
                self.close()
            except:
                pass  # Silent fail during deallocation is safer