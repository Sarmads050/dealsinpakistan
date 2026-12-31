"""Reads meta.json and prints true when it is time to collect again. The schedule asks twice an hour.

Time to collect: half of the stores with deals were last read more than 5.5 hours ago. If stores refused
us, that stays true, so we also leave 2 hours between two tries."""
import datetime as dt, json, statistics, sys


def due(meta, now):
    hours = lambda s: (now - dt.datetime.fromisoformat(s)).total_seconds() / 3600
    ages = [hours(s["checked"]) for s in meta["stores"] if s["deals"] and s["checked"]]
    return hours(meta["updated"]) >= 2 and (not ages or statistics.median(ages) > 5.5)


if __name__ == "__main__":
    try:
        print(str(due(json.load(sys.stdin), dt.datetime.now(dt.timezone.utc))).lower())
    except (ValueError, KeyError):
        print("true")
