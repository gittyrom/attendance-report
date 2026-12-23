from enum import Enum


class ReportType(str, Enum):
    """The two report types. The names are agreed once, here, and used everywhere.

    TYPE_A: the SIMPLE employee card ("כרטיס עובד"): date, weekday, entry, exit, total, notes;
            summary on top (days, hours, hourly rate, total to pay).   Samples: n_r_5_n, n_r_10_n.
    TYPE_B: the DETAILED company report ("דו"ח נוכחות"): workplace, break and the
            100% / 125% / 150% / shabbat columns; totals row and a side box below.
            Samples: a_r_9, a_r_25.
    """

    TYPE_A = "TYPE_A"
    TYPE_B = "TYPE_B"
