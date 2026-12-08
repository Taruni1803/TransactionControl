-- Risk addressed: related purchases may be split to avoid the $10,000 approval limit.
WITH eligible_payments AS (
    SELECT
        txn_id,
        LOWER(TRIM(vendor)) AS vendor_key,
        date,
        amount,
        julianday(date) AS day_number
    FROM transactions
    WHERE amount BETWEEN 9000 AND 9900
), rolling_windows AS (
    SELECT
        txn_id,
        vendor_key,
        date,
        day_number,
        COUNT(*) OVER (
            PARTITION BY vendor_key
            ORDER BY day_number
            RANGE BETWEEN 3 PRECEDING AND CURRENT ROW
        ) AS payment_count,
        SUM(amount) OVER (
            PARTITION BY vendor_key
            ORDER BY day_number
            RANGE BETWEEN 3 PRECEDING AND CURRENT ROW
        ) AS window_total
    FROM eligible_payments
), suspicious_windows AS (
    SELECT DISTINCT vendor_key, day_number AS window_end
    FROM rolling_windows
    WHERE payment_count >= 3
      AND window_total > 10000
)
SELECT DISTINCT payment.txn_id
FROM eligible_payments AS payment
JOIN suspicious_windows AS suspicious
  ON payment.vendor_key = suspicious.vendor_key
 AND payment.day_number BETWEEN suspicious.window_end - 3 AND suspicious.window_end
ORDER BY payment.txn_id;