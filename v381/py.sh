#!/bin/zsh
# py.sh SCRIPT ARGS: isolated Python (-I: nothing is loaded from the current folder), with numpy and this project's library
S=$S
exec /usr/bin/python3 -I -c '
import runpy, sys
sys.path[:0] = sys.argv[1].split(":"); sys.argv[:] = sys.argv[2:]; runpy.run_path(sys.argv[0], run_name="__main__")' "$S/t/draft:$S/big/mega/python:$(/usr/bin/python3 -c 'import numpy, os; print(os.path.dirname(os.path.dirname(numpy.__file__)))')" "$@"
