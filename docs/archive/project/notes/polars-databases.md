# Polars and databases (research note, 2026-11-28)

For the later databases milestone (D228's reopen). The sources are cited below. Anything not confirmed by a source is marked unchecked.

- **Polars doesn't connect to databases itself.** Its database guide: Polars reads through external "engines" and doesn't manage connections or data transfer. The guide shows Python only. **A Rust API for databases in Polars: not documented (unchecked).**
- **ConnectorX** (written in Rust) is Polars' default database engine in Python.
  - **Sources:** PostgreSQL, MySQL/MariaDB, SQLite, Redshift, ClickHouse, SQL Server/Azure SQL, Oracle, BigQuery, Trino; ODBC in progress.
  - **Destinations in its README:** Python's (pandas, PyArrow, Polars through PyArrow). It has a Rust crate on docs.rs. **Whether its Rust API returns Arrow that Polars can take directly: unchecked.**
- **ADBC** (Arrow Database Connectivity, Apache) is a standard interface with drivers for BigQuery, ClickHouse, Databricks, DuckDB, Flight SQL, SQL Server, MySQL/MariaDB, PostgreSQL, Redshift, Snowflake, Spark, SQLite, Trino and more.
  - Drivers are shared libraries, loaded at run time by a driver manager. Rust has `adbc_core` and a driver-manager guide.
  - **Which drivers are native Rust, and their licences: unchecked.**
- **Polars' own guide** calls ADBC "still early days", with drivers for Postgres, SQLite and Snowflake. The ADBC site's list is longer. They differ by date.
- **What this means for Mako:** each database needs a driver, but through one interface (ADBC) or one library (ConnectorX), not one integration per database. The results arrive as Arrow, which is the grid's data model. To settle when the milestone is planned: Rust-side use, binary size, licences, and where sign-ins are kept (C4's saved passwords).

**Sources:**
- https://docs.pola.rs/user-guide/io/database
- https://raw.githubusercontent.com/sfu-db/connector-x/main/README.md
- https://arrow.apache.org/adbc/current/driver/
