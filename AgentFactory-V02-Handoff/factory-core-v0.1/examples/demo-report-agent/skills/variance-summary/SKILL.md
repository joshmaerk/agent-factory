---
name: variance-summary
description: "Calculates signed plan versus actual differences for synthetic aggregate KPIs. Not for forecasting or customer-level data."
---
# Variance summary
For each supplied metric, keep its period and unit. Absolute = actual minus plan. Relative = absolute divided by plan times 100 only if plan is positive; otherwise n/a. If missing, mark n/a and never impute. Output a table with plan, actual, signed absolute and relative difference, plus a short neutral summary. Example plan 100, actual 90: -10, -10%. Do not infer causes, access external data or act on results.