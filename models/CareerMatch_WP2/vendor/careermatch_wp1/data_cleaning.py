"""Preserve source values and remove only byte-equivalent table rows."""
from .data_validation import KEYS, validate_tables


def clean_datasets(tables):
    clean, log, quarantine = {}, [], {}
    for name, df in tables.items():
        exact = df.duplicated(keep="first")
        clean[name] = df.loc[~exact].copy().reset_index(drop=True)
        keys = KEYS[name]
        conflict = clean[name].duplicated(keys, keep=False) if all(k in df for k in keys) else clean[name].index < 0
        quarantine[name] = clean[name].loc[conflict].copy()
        # Conflicts stay in the audit table. Strict validation prevents handoff.
        for operation, mask, action, reason in (("exact_duplicate", exact, "excluded", "All source columns equal; first occurrence retained"),):
            log.append({"dataset": name, "operation": operation, "affected_records_json": __import__('json').dumps(df.loc[mask, keys].astype(str).to_dict('records')),
                        "affected_count": int(mask.sum()), "original_rows": len(df), "final_rows": len(clean[name]), "action": action, "reason": reason})
        log.append({"dataset": name, "operation": "conflicting_keys", "affected_records_json": __import__('json').dumps(quarantine[name][keys].astype(str).to_dict('records')),
                    "affected_count": len(quarantine[name]), "original_rows": len(df), "final_rows": len(clean[name]), "action": "flagged", "reason": "Retained for audit; pipeline rejects ambiguous keys"})
    return clean, log, quarantine
