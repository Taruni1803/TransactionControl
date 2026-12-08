-- Risk addressed: incomplete approval or invoice information weakens authorization and audit evidence.
SELECT txn_id
FROM transactions
WHERE approver_id IS NULL
   OR TRIM(approver_id) = ''
   OR invoice_no IS NULL
   OR TRIM(invoice_no) = ''
ORDER BY txn_id;