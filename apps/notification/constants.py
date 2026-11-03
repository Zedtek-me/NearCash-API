READ = "READ"
UNREAD = "UNREAD"

OUTGOING_EVENT_ENUMS = (
    ("nearcash.txn.new", "New Transaction Interest!"),
    ("nearcash.txn.new.fx", "New FX Transaction"),
    ("nearcash.txn.declined", "Transaction Delined"),
    ("nearcash.txn.approved", "Transaction Approved"),
    ("nearcash.txn.cancelled", "Transaction Cancelled"),
    ("nearcash.txn.fulfilled", "Transaction Fulfilled"),
    ("nearcash.txn.op", "Transaction Opportunity"),
    ("nearcash.txn.vendor.delay", "Vendor Response Delayed"),
    ("nearcash.txn.vendor.amount.proposed", "Proposed Amount"),
    ("nearcash.txn.vendor.rate.proposed", "Proposed Rate"),
    ("nearcash.txn.vendor.amount.proposed.accepted", "Proposed Amount Accepted"),
    ("nearcash.txn.vendor.rate.proposed.accepted", "Proposed Rate Accepted"),
    ("nearcash.txn.pending.transfer.client", "Pending Client Transfer"),
    ("nearcash.txn.fx.vendor.nil", "No Nearby FX Vendors"), #for FX vendors
    ("nearcash.txn.vendor.nil", "No Vendors Available") #for local vendors
)

OUTGOING_EVENT_STATUSES = (
    ('ack', 'acknowledged'),
    ('pending_ack', 'acknowledgement pending')
)


TRANSACTION_STATUSES_EVENT_MAP = {
    "INITIATED": "nearcash.txn.new",
    "IN_PROGRESS": "nearcash.txn.approved",
    "DECLINED": "nearcash.txn.declined",
    "CANCELLED": "nearcash.txn.cancelled",
    "FULFILLED": "nearcash.txn.fulfilled"
}
