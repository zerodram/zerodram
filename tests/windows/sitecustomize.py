"""Python reads this by itself when this folder is on its path, as tests/share.py puts it on Windows. So the tests can stay as they are: programs are asked
to end instead of being killed, and the system takes away what somebody still has open when a folder goes. The engine ends at once if it uses memory that it
has not asked for, see src/windows/posix.cpp."""
import os
import signal
import subprocess
import tempfile


class Folder(tempfile.TemporaryDirectory):
    def __init__(self, *names, **more):
        super().__init__(*names, **{'ignore_cleanup_errors': True, **more})


class Program(subprocess.Popen):
    def __init__(self, *words, creationflags=0, **more):
        super().__init__(*words, creationflags=creationflags | subprocess.CREATE_NEW_PROCESS_GROUP, **more)

    def terminate(self):
        self.send_signal(signal.CTRL_BREAK_EVENT)  # what Ctrl+C does cannot be sent to only one program

    def send_signal(self, number):
        if number == signal.SIGKILL:
            self.kill()
        else:
            super().send_signal(signal.CTRL_BREAK_EVENT)


os.environ['ZERODRAM_STRICT'] = '1'
signal.SIGKILL = 9
tempfile.TemporaryDirectory, subprocess.Popen = Folder, Program
