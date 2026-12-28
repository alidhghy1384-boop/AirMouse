"""چند ژست نمونه ذخیره می‌کند و آخرین ردیف‌ها را چاپ می‌کند."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import GestureLog

log = GestureLog()
log.add("mode", "MOVE")
log.add("event", "left_click")
log.add("scroll", "120")

print("فایل:", log.path)
print(f"{'id':<4} {'زمان':<20} {'نوع':<8} مقدار")
for row in reversed(log.recent(5)):
    print(f"{row['id']:<4} {row['ts']:<20} {row['kind']:<8} {row['value']}")
log.close()
