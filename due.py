"""Prints true when the published prices are older than 5.5 hours. The schedule asks this twice an hour,
so an update GitHub skips is made up at the next chance."""
import datetime as dt, json, sys
try:
    age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(json.load(sys.stdin)["updated"])
    print("true" if age > dt.timedelta(hours=5.5) else "false")
except (ValueError, KeyError):
    print("true")
