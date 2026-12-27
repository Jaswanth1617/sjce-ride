"""Private college installation behind an HTTPS reverse proxy."""

from student_teacher_driver.ride import init

init()
from server import app as application
