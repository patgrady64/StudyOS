"""Calendar week layout, independent of stored event dates."""
from calendar import Calendar
from datetime import timedelta

def first_day(value):
    return 0 if value == "Monday" else 6

def week_start(day, first=6):
    return day - timedelta(days=(day.weekday()-first)%7)

def month_weeks(day, first=6):
    return Calendar(firstweekday=first).monthdatescalendar(day.year, day.month)

def headers(first=6):
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    return names[first:] + names[:first]
