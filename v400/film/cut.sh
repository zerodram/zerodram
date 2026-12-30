#!/bin/bash
# cut.sh NAME "CAPTION" [FIRST SECONDS TO SKIP]: the pictures of a take as demo.mp4 and demo.webp, with a line of text below
export S=/private/tmp/claude-501/s/054643510231/scratchpad; O=$S/t/film/$1; cd "$O" || exit 1; N="nice -n 10 taskpolicy -c utility"
size=$(magick identify -format '%w %h' 00000.jpg); W=${size% *}; H=${size#* }
magick -size ${W}x84 xc:'#262523' -font /System/Library/Fonts/SFNS.ttf -pointsize 34 -fill '#efece4' -gravity center -annotate +0+0 "$2" strip.png
rm -rf png; mkdir png
$N ffmpeg -loglevel error -y -f concat -safe 0 -i list.txt -i strip.png -ss ${3:-0} -filter_complex "[0:v]pad=iw:ih+84:0:0:color=0x262523[a];[a][1:v]overlay=0:$H,fps=10,scale=1160:-2:flags=lanczos[v]" -map '[v]' png/%04d.png
$N ffmpeg -loglevel error -y -f concat -safe 0 -i list.txt -i strip.png -ss ${3:-0} -filter_complex "[0:v]pad=iw:ih+84:0:0:color=0x262523[a];[a][1:v]overlay=0:$H,fps=24,scale=1600:-2:flags=lanczos[v]" -map '[v]' -c:v libx264 -pix_fmt yuv420p -crf 19 -preset slow -movflags +faststart demo.mp4
$N img2webp -loop 0 -kmax 100 -lossy -q ${Q:-72} -m 4 -d 100 png/*.png -o demo.webp > /dev/null
ls -la demo.* | awk '{print $5, $NF}'; ls png | wc -l; ffprobe -v error -show_entries format=duration -of csv=p=0 demo.mp4
