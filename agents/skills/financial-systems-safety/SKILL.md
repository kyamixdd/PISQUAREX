---
name: financial-systems-safety
description: Apply precision, auditability, and simulation-first controls to financial software, market analysis, and payment-related changes.
---
# Financial systems safety
Define units, currency, timestamps/timezones, source freshness, rounding rules, and risk boundaries. Use decimal-safe or integer minor-unit arithmetic; never binary floating point for money unless rigorously bounded and justified. Test fees, partial fills, duplicate events, reversals, rounding, overflow, negative/zero values, stale data, and reconciliation. Default to paper/sandbox mode; separate analytics from execution. No live orders, fund transfers, purchases, or payment capture without explicit authorization and independent controls. Report assumptions and uncertainty; never promise returns or personalize investment recommendations.
