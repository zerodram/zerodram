"""The texts of ../text at three times their size, as a camera or a sharp screen would give them"""
import re, subprocess, struct, os
for k in ('lesson', 'log', 'menu', 'letter'):
    s = open(f'../text/{k}.svg').read(); w = int(re.search(r'width="(\d+)"', s)[1]); subprocess.run(['qlmanage', '-t', '-s', str(3 * w), '-o', 'big', f'../text/{k}.svg'], capture_output=True); p = f'big/{k}.svg.png'
    h = struct.unpack('>II', open(f'../text/{k}.png', 'rb').read()[16:24])[1]; subprocess.run(['sips', '-c', str(3 * h), str(3 * w), '--cropOffset', '1', '1', p, '--out', f'big/{k}.png'], capture_output=True); os.remove(p); print(k, struct.unpack('>II', open(f'big/{k}.png', 'rb').read()[16:24]))
