Create a cost-vs-budget report based on `<SQLite file path>` (a snapshot of `<SQL Server view/query>`), as a Python backend plus a single HTML page.

**Table**
- One order-item (or invoice-item) line per row, grouped in collapsible levels: year > vessel > account > order > item. Each group row has an expand/collapse arrow, a row count and totals (ordered, invoiced, cost), with a distinct shade and indent per level.
- Columns: Order / Item, Date, Supplier, a reference column, quantities and amounts. There are no Vessel or Account columns; group rows carry those names.
- Show Date, Supplier and the reference only on the lowest-level rows (items), not on group rows.
- The reference column follows the cost basis: "Invoice" (invoice ref) for Invoices, "Order" (order ref) for Orders.
- Rows for account `<no-item account, e.g. 600000007>` have no items, so show them flat under their account with no expand/collapse.
- On load, expand the year level only; the other levels start collapsed. Years are sorted newest first.
- Pin the table header and the Total row, and make the Total row a distinct colour. The table scrolls inside its own box (about 40% of the window height), so the graph is visible without scrolling the page.
- One "Toggle" button expands or collapses all levels, and its label switches between "Expand all" and "Collapse all".
- Show both totals (ordered and invoiced).

**Filters**
- Year, defaulting to the current year if it has data.
- Vessel.
- Account.
- Cost basis: Invoices (the default) or Orders.
- The cost basis decides which rows are shown. Hide the quantity and amount columns of the other basis, and always hide a separate "Cost" column.

**Graph**
- A basic bar chart below the table of budget against cost per vessel / account / year, using the selected cost basis. The budget repeats on every row of a group, so count it once.
- Mark cost over budget in red.
- Hovering a bar group shows a tooltip with the amounts: budget, cost, and the difference.

**Backend (`server.py`, standard library plus `pyodbc`)**
- Serves the page and `/api/rows`.
- Tries SQL Server first (`<server>`, `<database>`, `<user>`/`<password>` read from a `.env` file; never commit `.env`).
- Falls back to the read-only SQLite file if that fails, including when `pyodbc` is missing, and does not crash.
- Sends an `X-Data-Source` response header.
- Prints the real data source and the failure reason at startup.
- Exits cleanly on Ctrl-C.
- Uses a `.venv` with `requirements.txt` and a `.gitignore` for `.env` and `.venv`.
- Does not re-launch itself into the venv.

Verify with the API and a script syntax check, and keep the explanations short.
