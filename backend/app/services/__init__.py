"""Business logic. Services own transactions: each public operation commits exactly once
(or raises, in which case the error handler rolls back)."""
