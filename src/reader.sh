#!/bin/sh
# zerodram-reader for Linux: the text of a document or a picture, with the programs pdftotext and pdftoppm (package
# poppler-utils) and tesseract. See reader.mm for what goes in and out.
file=$(mktemp) && dir=$(mktemp -d) || exit 1
trap 'rm -rf "$file" "$dir"' EXIT
trap 'exit 1' HUP INT TERM # without this it would go on, without its files
cat >"$file"
cd / || exit 1

refuse() {
    printf '{"error": "%s"}\n' "$1"
    exit 1
}
if [ "$1" = --pixels ]; then
    command -v convert >/dev/null 2>&1 || refuse 'the program convert is not installed (package imagemagick)'
    case $(head -c 12 "$file" | od -An -tx1 | tr -d ' \n') in # it would also open formats that are programs
    89504e47*) kind=png ;;
    ffd8ff*) kind=jpeg ;;
    47494638*) kind=gif ;;
    52494646????????57454250) kind=webp ;;
    49492a00* | 4d4d002a*) kind=tiff ;;
    424d*) kind=bmp ;;
    *) refuse 'this file cannot be read' ;;
    esac
    convert "$kind:$file[0]" -auto-orient -background white -alpha remove -alpha off -colorspace sRGB -resize "$2@>" -depth 8 ppm:- 2>/dev/null ||
        refuse 'this picture cannot be read'
    exit
fi
if [ "$1" = --words ]; then # one in a line: those that the program hunspell does not know, and what it proposes. It needs a dictionary of the language, too (package hunspell-it, ...)
    case $2 in '' | *[!a-z]*) refuse 'there is no dictionary of this language' ;; esac
    for d in "$2_$(printf %s "$2" | tr a-z A-Z)" "$2_US" "$2_GB" "$2_BR" "$2"; do
        sed 's/^/^/' "$file" | hunspell -i UTF-8 -d "$d" -a >"$dir/words" 2>/dev/null || continue
        # An empty line ends what it says about a line. It may judge the parts of a word: in "dell'acqua" it does not know "dell", which is right there.
        awk 'NR == FNR {asked[NR] = $0; next} /^$/ {line++; next} /^[&#] / {
            word = asked[line + 1]; at = index(word, $2); rest = at ? substr(word, at + length($2)) : ""
            if (substr(rest, 1, 1) == "\047" || told[line]++) next
            s = $0; sub(/^[^:]*: /, "", s); n = $1 == "&" ? split(s, a, /, /) : 0
            for (i = 1; i <= n && i <= 5; i++) word = word "\t" substr(asked[line + 1], 1, at ? at - 1 : 0) a[i] rest
            print word
        }' "$file" "$dir/words"
        exit
    done
    refuse 'there is no dictionary of this language'
fi
need() { command -v "$1" >/dev/null 2>&1 || refuse "the program $1 is not installed (package $2)"; }
if [ "$1" = --page ]; then
    need pdftoppm poppler-utils
    pdftoppm -f "$2" -l "$2" -scale-to 1500 -jpeg -singlefile "$file" "$dir/page" 2>/dev/null
    [ -s "$dir/page.jpg" ] || refuse 'this PDF has no such page'
    cat "$dir/page.jpg"
    exit
fi
# PAGE PAGES SEEN < TEXT. Characters that JSON does not allow are left out.
say() {
    printf '{"page": %s, "pages": %s, "seen": %s, "text": "' "$1" "$2" "$3"
    tr -d '\000-\010\013-\037\177' | sed 's/\\/\\\\/g; s/"/\\"/g; s/	/\\t/g' | awk '{printf "%s\\n", $0}'
    printf '"}\n'
}
# The languages that are installed, without the one that only finds the direction.
look() {
    need tesseract tesseract-ocr
    tesseract "$1" - -l "$(tesseract --list-langs 2>/dev/null | sed 1d | grep -v osd | head -n 8 | paste -s -d + -)" 2>/dev/null
}

case $(head -c 4 "$file") in
%PDF)
    need pdfinfo poppler-utils
    pages=$(pdfinfo "$file" 2>/dev/null | sed -n 's/^Pages: *//p')
    [ -n "$pages" ] || refuse 'this PDF is damaged or asks for a password'
    i=1
    while [ "$i" -le "$pages" ]; do
        pdftotext -f "$i" -l "$i" -layout "$file" "$dir/text" 2>/dev/null
        seen=false
        if [ "$(tr -cd '[:alnum:]' <"$dir/text" | wc -c)" -lt 24 ]; then # a scan
            pdftoppm -f "$i" -l "$i" -r 200 -png -singlefile "$file" "$dir/page" 2>/dev/null
            look "$dir/page.png" >"$dir/text"
            seen=true
        fi
        say "$i" "$pages" $seen <"$dir/text"
        i=$((i + 1))
    done
    ;;
*)
    case $1 in
    *.png | *.jpg | *.jpeg | *.tif | *.tiff | *.webp | *.bmp | *.gif | *.PNG | *.JPG | *.JPEG | *.TIF | *.TIFF)
        look "$file" >"$dir/text" || refuse 'this picture cannot be read'
        say 1 1 true <"$dir/text"
        ;;
    *) refuse 'only text, PDF files and pictures can be read here' ;;
    esac
    ;;
esac
