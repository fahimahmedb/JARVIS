"""R09 DEV-only minimal correction: distinguish NULL task IDs from no row."""
def validate_all_provenance_join(db, parse_detail, Refusal):
    """Validate every task with one ordered LEFT JOIN and O(1) Python state."""
    sql = """SELECT t.id AS task_id, e.seq AS event_seq, e.detail AS detail
             FROM tasks AS t
             LEFT JOIN events AS e
               ON e.task_id=t.id AND e.kind='SUBMITTED'
             ORDER BY t.id"""
    unset = object()
    current = unset
    count = 0
    raw = None

    def finish(event_count, detail):
        if event_count != 1:
            raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
        parse_detail(detail)

    for row in db.execute(sql):
        task_id = row["task_id"]
        if current is not unset and task_id != current:
            finish(count, raw)
            count = 0
            raw = None
        current = task_id
        if row["event_seq"] is not None:
            count += 1
            raw = row["detail"]
    if current is not unset:
        finish(count, raw)
