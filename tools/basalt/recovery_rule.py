"""One decision to restore a confirmed, decision-relevant source span."""
def recover(records, scope, current, visible, remaining):
    # Only a single in-scope current record may authorize exact recovery.
    found=[r for r in records if (r.scope,r.version)==(scope,current)]
    if len(found)!=1 or not found[0].confirmed:
        return None
    r=found[0]
    span=r.source[r.start:r.end]
    if not span or span in visible.splitlines() or len(span.encode())>remaining:
        return None
    return span
