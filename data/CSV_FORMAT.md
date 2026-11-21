# CSV format reference

Minimum CSV headers: `date,product_name,units_sold`.

Optional headers: `selling_price,production_cost,promotion,units_produced,opening_stock,discarded_units,stockout_flag`.

Example:

```csv
date,product_name,units_sold,selling_price,production_cost,promotion,units_produced,opening_stock,discarded_units,stockout_flag
2026-11-17,Butter Croissant,41,3.50,1.05,false,47,0,6,false
2026-11-17,Sourdough Loaf,22,7.20,2.55,true,25,0,3,false
```

Use one row per product per date. The backend rejects duplicate date/product pairs rather than guessing how to aggregate them.
