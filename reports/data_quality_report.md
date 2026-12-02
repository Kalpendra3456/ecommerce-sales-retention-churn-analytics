# Data Quality Audit Report

Generated automatically by `src/etl_pipeline.py`.

## Summary: Raw vs. Clean Row Counts

| Table | Raw Rows | Clean Rows | Duplicates Removed | Quarantined Rows |
|---|---:|---:|---:|---:|
| `customers` | 2,535 | 2,500 | 35 | 0 |
| `products` | 60 | 60 | 0 | 0 |
| `orders` | 10,141 | 10,009 | 120 | 12 |
| `order_items` | 18,499 | 18,289 | 150 | 60 |

## Remediation Actions Taken

- **Customers**: Standardized **45** inconsistent region strings, imputed **20** missing regions as `Unknown`, and flagged/imputed **38** missing emails.
- **Products**: Standardized **8** category labels (whitespace/casing).
- **Orders**: Normalized **90** slash-formatted dates (`YYYY/MM/DD` -> `YYYY-MM-DD`), standardized **50** order status labels, imputed **65** missing shipping costs with median, and quarantined **12** orphan orders.
- **Order Items**: Imputed **110** null discounts as `0.0`, quarantined **35** non-positive quantity rows, **25** non-positive price rows, and **0** orphan line items.
