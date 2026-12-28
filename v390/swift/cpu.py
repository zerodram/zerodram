"""cpu.py SCRIPT ARGS: runs a script of large/ or of this folder without a GPU, to find its mistakes. LARGE: folder of large/ of the source"""
import os, runpy, sys
sys.path[:0] = [os.environ.get('LARGE', '/content/z/large'), os.path.dirname(os.path.abspath(sys.argv[1]))]; os.environ.setdefault('DEVICE', 'cpu')
import compress; compress.dev = 'cpu'; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')
