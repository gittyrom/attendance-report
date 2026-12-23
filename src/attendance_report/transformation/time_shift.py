"""Pick new entry / exit times for one row. Pure function: no domain models, no report types.

Both strategies (A and B) use it; they differ only in the step size and in what they
recompute afterwards.
"""
import datetime as dt
import random
from typing import List, Tuple

from ..config.rules import LAST_MINUTE_OF_DAY, REGULAR_DAY_MINUTES


def _to_minutes(value: dt.time) -> int:
    return value.hour * 60 + value.minute


def _to_time(minutes: int) -> dt.time:
    return dt.time(minutes // 60, minutes % 60)


def _offsets(step: int, max_shift: int) -> List[int]:
    """-max..+max in multiples of `step`. Built from k * step so 0 is always included."""
    k = max_shift // step
    return [i * step for i in range(-k, k + 1)]


def pick_shifted_times(
    entry: dt.time,
    exit_: dt.time,
    break_minutes: int,
    rng: random.Random,
    step: int,
    max_shift: int,
) -> Tuple[dt.time, dt.time]:
    """Return (new_entry, new_exit).

    Entry and exit move independently by a multiple of `step`, at most `max_shift` minutes.
    Only combinations that keep the row logical are candidates:
      * both times stay inside the same day (not before 00:00, not after 23:59),
      * exit is after entry and the worked time (after the break) is positive,
      * no new overtime: the worked time does not go above max(original, 8 hours).
    The original times are always in the list of valid options, so it is never empty; but
    they are chosen only when nothing else is logical (the result must differ from the source).
    Choosing from the full list (instead of retrying until something fits) keeps the
    result a pure function of the seed.
    """
    entry_min = _to_minutes(entry)
    exit_min = _to_minutes(exit_)
    original_worked = exit_min - entry_min - break_minutes
    max_worked = max(original_worked, REGULAR_DAY_MINUTES)

    offsets = _offsets(step, max_shift)
    candidates = []
    for entry_offset in offsets:
        for exit_offset in offsets:
            new_entry = entry_min + entry_offset
            new_exit = exit_min + exit_offset
            worked = new_exit - new_entry - break_minutes
            if (
                new_entry >= 0
                and new_exit <= LAST_MINUTE_OF_DAY
                and new_exit > new_entry
                and 0 < worked <= max_worked
            ):
                candidates.append((new_entry, new_exit))

    if not candidates:
        # Only possible if the ORIGINAL row is already illogical (the service rejects those).
        raise ValueError("no logical shift exists for {} - {}".format(entry, exit_))

    # A variation must differ from the source: drop the original pair when anything else
    # is logical. It stays only when it is the single option (e.g. --max-shift 0).
    changed = [pair for pair in candidates if pair != (entry_min, exit_min)]
    chosen_entry, chosen_exit = rng.choice(changed or candidates)
    return _to_time(chosen_entry), _to_time(chosen_exit)