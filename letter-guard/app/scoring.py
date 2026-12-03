def priority(c):
    """Assumption-based score: demanded fee x chance of reaching a person x evidence strength."""
    p_reach = 0.7 if c["contact_verified"] else 0.35
    return int(round(c["fee"] * p_reach * c["evidence"]))
