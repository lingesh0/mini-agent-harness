`sales.csv` in the workspace has columns date, region, product, units, unit_price.

1. Write a small Python script `region_totals.py` (standard library only) that reads
   `sales.csv` and computes, per region: number of rows, total units, and total revenue
   (units * unit_price, rounded to 2 decimals).
2. Run it and check the output.
3. Save the results to `report.md` as a markdown table (Region | Rows | Units | Revenue),
   sorted by revenue descending, with a grand-total row at the bottom.
