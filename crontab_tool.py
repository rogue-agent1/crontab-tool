#!/usr/bin/env python3
"""crontab_tool - crontab manager with explain, validate, next-run, list, and generate."""

import argparse, sys, re, time, calendar
from datetime import datetime, timedelta

FIELD_NAMES = ["minute", "hour", "day", "month", "weekday"]
FIELD_RANGES = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
MONTH_NAMES = {v: i for i, v in enumerate(["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"], 1)}
DOW_NAMES = {v: i for i, v in enumerate(["sun","mon","tue","wed","thu","fri","sat"])}
DOW_NAMES["7"] = 0  # Sunday alias

PRESETS = {
    "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *", "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *", "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

def parse_field(field, mn, mx, names=None):
    """Parse a cron field into set of valid values."""
    values = set()
    for part in field.split(","):
        step = 1
        if "/" in part:
            part, step_str = part.split("/", 1)
            step = int(step_str)

        if part == "*":
            values.update(range(mn, mx + 1, step))
        elif "-" in part:
            lo, hi = part.split("-", 1)
            lo = _resolve(lo, names, mn)
            hi = _resolve(hi, names, mn)
            values.update(range(lo, hi + 1, step))
        else:
            values.add(_resolve(part, names, mn))
    return values

def _resolve(val, names, mn):
    val = val.strip().lower()
    if names and val in names:
        return names[val]
    return int(val)

def parse_expr(expr):
    expr = expr.strip()
    if expr in PRESETS:
        expr = PRESETS[expr]
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError(f"Expected 5 fields, got {len(fields)}: {expr}")

    minutes = parse_field(fields[0], 0, 59)
    hours = parse_field(fields[1], 0, 23)
    days = parse_field(fields[2], 1, 31)
    months = parse_field(fields[3], 1, 12, MONTH_NAMES)
    weekdays = parse_field(fields[4], 0, 7, DOW_NAMES)
    # Normalize: 7 = Sunday = 0
    if 7 in weekdays:
        weekdays.discard(7)
        weekdays.add(0)

    return minutes, hours, days, months, weekdays

def next_runs(expr, count=5, start=None):
    minutes, hours, days, months, weekdays = parse_expr(expr)
    dt = start or datetime.now()
    dt = dt.replace(second=0, microsecond=0) + timedelta(minutes=1)
    results = []

    for _ in range(525600):  # Max 1 year of minutes
        if (dt.minute in minutes and dt.hour in hours and
            dt.day in days and dt.month in months and
            dt.weekday() in _convert_dow(weekdays)):
            results.append(dt)
            if len(results) >= count:
                break
        dt += timedelta(minutes=1)
    return results

def _convert_dow(weekdays):
    """Convert cron DOW (0=Sun) to Python DOW (0=Mon)."""
    mapping = {0: 6, 1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5}
    return {mapping[d] for d in weekdays if d in mapping}

def describe_field(field, name, mn, mx):
    if field == "*":
        return f"every {name}"
    if "/" in field and field.startswith("*/"):
        step = field.split("/")[1]
        return f"every {step} {name}s"
    if "," in field:
        return f"{name} {field}"
    if "-" in field:
        lo, hi = field.split("-")
        return f"{name} {lo} through {hi}"
    return f"{name} {field}"

def cmd_explain(args):
    expr = args.expression
    if expr in PRESETS:
        print(f"\n  {expr} → {PRESETS[expr]}")
        expr = PRESETS[expr]

    fields = expr.split()
    if len(fields) != 5:
        print(f"  ❌ Invalid: expected 5 fields, got {len(fields)}")
        return

    names = ["minute", "hour", "day of month", "month", "day of week"]
    print(f"\n  Cron: {expr}\n")
    for i, (f, n) in enumerate(zip(fields, names)):
        desc = describe_field(f, n, *FIELD_RANGES[i])
        print(f"    {n:<15} {f:<10} → {desc}")

    # Human summary
    parts = []
    if fields[0] != "*":
        if fields[0] == "0":
            parts.append("at the start of the hour")
        else:
            parts.append(f"at minute {fields[0]}")
    if fields[1] != "*":
        parts.append(f"at hour {fields[1]}")
    if fields[2] != "*":
        parts.append(f"on day {fields[2]}")
    if fields[3] != "*":
        parts.append(f"in month {fields[3]}")
    if fields[4] != "*":
        dow_map = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"]
        try:
            vals = parse_field(fields[4], 0, 7, DOW_NAMES)
            if 7 in vals:
                vals.discard(7); vals.add(0)
            day_names = [dow_map[d] for d in sorted(vals)]
            parts.append(f"on {', '.join(day_names)}")
        except:
            parts.append(f"on weekday {fields[4]}")

    print(f"\n  Summary: Runs {', '.join(parts) if parts else 'every minute'}")

    # Next runs
    try:
        runs = next_runs(expr, 5)
        print(f"\n  Next 5 runs:")
        for r in runs:
            print(f"    {r.strftime('%Y-%m-%d %H:%M (%A)')}")
    except Exception as e:
        print(f"\n  Could not compute next runs: {e}")
    print()

def cmd_validate(args):
    expr = args.expression
    try:
        parse_expr(expr)
        print(f"  ✅ Valid cron expression: {expr}")
        runs = next_runs(expr, 1)
        if runs:
            print(f"  Next run: {runs[0].strftime('%Y-%m-%d %H:%M')}")
    except Exception as e:
        print(f"  ❌ Invalid: {e}")

def cmd_next(args):
    expr = args.expression
    count = args.count
    try:
        runs = next_runs(expr, count)
        print(f"\n  Next {count} runs for: {expr}\n")
        for r in runs:
            delta = r - datetime.now()
            hours = delta.total_seconds() / 3600
            print(f"    {r.strftime('%Y-%m-%d %H:%M (%a)')}  (in {hours:.1f}h)")
        print()
    except Exception as e:
        print(f"  ❌ Error: {e}")

def cmd_list(args):
    """List current user's crontab."""
    import subprocess
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    if r.returncode != 0:
        print("  No crontab for current user")
        return
    lines = r.stdout.strip().splitlines()
    jobs = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 5)
        if len(parts) >= 6:
            expr = " ".join(parts[:5])
            cmd = parts[5]
            jobs.append((expr, cmd))

    if not jobs:
        print("  No cron jobs found")
        return

    print(f"\n  Crontab ({len(jobs)} jobs)\n")
    for expr, cmd in jobs:
        try:
            runs = next_runs(expr, 1)
            nxt = runs[0].strftime("%m-%d %H:%M") if runs else "?"
        except:
            nxt = "?"
        cmd_display = cmd[:50] + "..." if len(cmd) > 50 else cmd
        print(f"  {expr:<20} → {cmd_display}")
        print(f"  {'':>20}   next: {nxt}")
    print()

def cmd_generate(args):
    """Generate cron expression from human description."""
    presets = {
        "every minute": "* * * * *",
        "every 5 minutes": "*/5 * * * *",
        "every 15 minutes": "*/15 * * * *",
        "every 30 minutes": "*/30 * * * *",
        "every hour": "0 * * * *",
        "every 2 hours": "0 */2 * * *",
        "every 6 hours": "0 */6 * * *",
        "daily at midnight": "0 0 * * *",
        "daily at noon": "0 12 * * *",
        "daily at 9am": "0 9 * * *",
        "weekdays at 9am": "0 9 * * 1-5",
        "weekends at 10am": "0 10 * * 0,6",
        "weekly on monday": "0 0 * * 1",
        "monthly": "0 0 1 * *",
        "quarterly": "0 0 1 1,4,7,10 *",
        "yearly": "0 0 1 1 *",
    }
    desc = args.description.lower().strip()
    if desc in presets:
        expr = presets[desc]
        print(f"  {desc} → {expr}")
    else:
        print(f"\n  Common presets:")
        for k, v in presets.items():
            print(f"    {k:<25} → {v}")
    print()

def main():
    p = argparse.ArgumentParser(description="Crontab tool")
    sp = p.add_subparsers(dest="cmd")

    e = sp.add_parser("explain", help="Explain cron expression")
    e.add_argument("expression")
    e.set_defaults(func=cmd_explain)

    v = sp.add_parser("validate", help="Validate expression")
    v.add_argument("expression")
    v.set_defaults(func=cmd_validate)

    n = sp.add_parser("next", help="Show next N runs")
    n.add_argument("expression")
    n.add_argument("-n", "--count", type=int, default=10)
    n.set_defaults(func=cmd_next)

    l = sp.add_parser("list", help="List crontab entries")
    l.set_defaults(func=cmd_list)

    g = sp.add_parser("generate", help="Generate from description")
    g.add_argument("description")
    g.set_defaults(func=cmd_generate)

    args = p.parse_args()
    if not args.cmd:
        p.print_help()
        sys.exit(1)
    args.func(args)

if __name__ == "__main__":
    main()
