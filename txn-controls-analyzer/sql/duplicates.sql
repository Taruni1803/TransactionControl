-- Risk addressed: the same vendor invoice may be paid more than once.
WITH ranked_invoices AS (
    SELECT
        txn_id,
        ROW_NUMBER() OVER (
            PARTITION BY LOWER(TRIM(vendor)), UPPER(TRIM(invoice_no))
            ORDER BY date, txn_id
        ) AS payment_rank
    FROM transactions
    WHERE invoice_no IS NOT NULL
      AND TRIM(invoice_no) <> ''
)
SELECT txn_id
FROM ranked_invoices
WHERE payment_rank > 1
ORDER BY txn_id;